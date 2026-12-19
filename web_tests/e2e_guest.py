"""Browser test for guest mode: one click from the sign-in page to a finished analysis.
Run: PYTHONPATH=src python web_tests/e2e_guest.py
"""
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from stub_server import make_server  # noqa: E402

passed = []


def check(name, cond=True):
    assert cond, name
    passed.append(name)
    print("ok -", name)


def serve(**settings):
    srv, svc = make_server(0, **settings)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", svc


def main():
    problems = []
    off, _ = serve()
    on, svc = serve(guest_enabled=True, guests_per_hour=2)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium"
                                    if Path("/opt/pw-browsers/chromium").exists() else None)
        page = browser.new_context(viewport={"width": 1100, "height": 900}).new_page()
        # HTTP failures are expected here (favicon, the refused third guest) and asserted on directly
        page.on("console", lambda m: problems.append(m.text)
                if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
        page.on("pageerror", lambda e: problems.append(str(e)))

        page.goto(f"{off}/app/")
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
        page.wait_for_timeout(800)
        check("no guest button when guest mode is off", page.locator("#guest").count() == 0)

        page.goto(f"{on}/app/")
        expect(page.locator("#guest")).to_be_visible()
        check("guest button appears when guest mode is on")
        page.click("#guest")
        expect(page.locator(".verdict")).to_have_text("Clear driver found", timeout=60000)
        check("one click lands on a finished analysis of the sample data")
        bar = page.locator("#guestbar")
        expect(bar).to_be_visible()
        check("a banner says the account is temporary", "deleted after 24 hours" in bar.inner_text())
        check("the header says Guest", page.locator("#who").inner_text() == "Guest")
        check("no stray null/undefined text",
              not re.search(r"\b(null|undefined|NaN)\b", page.inner_text("body")))
        page.screenshot(path="/tmp/guest_analysis.png", full_page=False)

        page.click("text=Sign out")
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
        check("guest can sign out")
        page.click("#guest")
        expect(page.locator(".verdict")).to_have_text("Clear driver found", timeout=60000)
        page.click("text=Sign out")
        page.wait_for_timeout(300)
        page.click("#guest")
        expect(page.locator(".notice.error")).to_contain_text("try again later", timeout=20000)
        check("the third guest in an hour is refused with a plain message")
        guests = svc.store.users_like_before("@guest.invalid", 1e18)
        check("exactly two guest accounts were created", len(guests) == 2)
        browser.close()
    print("unexpected browser errors:", problems or "none")
    assert not problems, problems
    print(len(passed), "browser checks passed")


if __name__ == "__main__":
    main()
