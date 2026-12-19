"""Guest mode: a temporary account for trying the app, deleted after a day."""

import sqlite3
import time

from tests.test_service import code_of, make_service, signup, tiny_csv
from whymoved.service import Service, ServiceSettings
from whymoved.service.core import GUEST_DOMAIN


def guest_service(**overrides) -> Service:
    import tempfile
    folder = tempfile.mkdtemp()
    return Service(ServiceSettings(db_path=f"{folder}/t.db", data_dir=f"{folder}/up",
                                   guest_enabled=True, **overrides))


def test_guest_mode_is_off_by_default():
    svc = make_service()
    assert svc.config()["guest"] is False
    assert code_of(svc.create_guest) == (404, "not_found")


def test_a_guest_can_use_the_app_and_is_marked_as_a_guest():
    svc = guest_service()
    g = svc.create_guest()
    user = svc.authenticate(g["token"])
    assert user["email"].endswith("@" + GUEST_DOMAIN) and g["guest"] is True
    wid = g["workspaces"][0]["id"]
    ds = svc.create_demo(user, wid)
    a = svc.create_analysis(user, ds["id"], {"metric": "conversion"})
    assert a["result"]["verdict"] in ("clear_driver", "partial_driver")
    assert svc.me(user)["guest"] is True
    note = svc.add_note(user, a["id"], "A note from a guest.")
    assert note["author"] == "guest"  # the random guest address is not shown
    assert svc.config() == {"guest": True, "guest_hours": 24}


def test_guest_token_expires_with_the_guest_account_and_the_password_is_unusable():
    svc = guest_service(guest_hours=2)
    g = svc.create_guest()
    with sqlite3.connect(svc.s.db_path) as c:
        (exp,) = c.execute("SELECT expires_at FROM tokens").fetchone()
    assert 1.9 * 3600 < exp - time.time() <= 2 * 3600 + 5
    assert code_of(svc.login, g["user"]["email"], "anything-at-all-1")[0] == 401


def test_nobody_can_register_a_guest_address_and_guests_cannot_add_people():
    svc = guest_service()
    assert code_of(svc.register, f"x@{GUEST_DOMAIN}", "correct horse battery")[0] == 422
    g = svc.create_guest()
    user = svc.authenticate(g["token"])
    real, _t, _w = signup(svc, "real@example.com")
    assert code_of(svc.add_member, user, g["workspaces"][0]["id"], "real@example.com")[0] == 403


def test_guest_limits_on_files():
    svc = guest_service(guest_max_datasets=2, guest_max_bytes=2000)
    g = svc.create_guest()
    user, wid = svc.authenticate(g["token"]), g["workspaces"][0]["id"]
    assert code_of(svc.upload_dataset, user, wid, "big.csv", tiny_csv())[1] == "guest_limit"
    small = b"date,region,revenue\n2026-01-05,N,1\n2026-01-06,N,2\n"
    svc.upload_dataset(user, wid, "a.csv", small)
    svc.upload_dataset(user, wid, "b.csv", small)
    assert code_of(svc.upload_dataset, user, wid, "c.csv", small)[1] == "guest_limit"
    real, _t, rwid = signup(svc, "real@example.com")
    svc.upload_dataset(real, rwid, "big.csv", tiny_csv())  # real accounts are not capped like this


def test_guest_creation_is_rate_limited():
    svc = guest_service(guests_per_hour=3)
    for _ in range(3):
        svc.create_guest()
    assert code_of(svc.create_guest) == (429, "busy")


def test_old_guests_are_deleted_with_their_files_and_real_accounts_are_untouched():
    svc = guest_service(guest_hours=24)
    old = svc.create_guest()
    old_user, old_wid = svc.authenticate(old["token"]), old["workspaces"][0]["id"]
    svc.create_demo(old_user, old_wid)
    stored = list((svc.data_dir / old_wid).iterdir())
    real, _t, rwid = signup(svc, "real@example.com")
    keep = svc.create_demo(real, rwid)
    fresh = svc.create_guest()
    with sqlite3.connect(svc.s.db_path) as c:  # make the first guest 25 hours old
        c.execute("UPDATE users SET created_at=? WHERE id=?",
                  (time.time() - 25 * 3600, old_user["id"]))
    assert svc.purge_guests() == 1
    assert stored and not (svc.data_dir / old_wid).exists()
    assert svc.store.workspaces_of(old_user["id"]) == []
    assert svc.store.user_by_id(old_user["id"]) is None
    assert code_of(svc.authenticate, old["token"])[1] == "not_authenticated"
    assert svc.get_dataset(real, keep["id"])["id"] == keep["id"]
    assert svc.authenticate(fresh["token"])["id"] == fresh["user"]["id"]
