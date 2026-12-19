"""The Excel export: sheets for every kind, live growth formulas, and inert text from files."""

import io
import json

from openpyxl import load_workbook

from tests.test_analyses import screener_workbook
from tests.test_service import code_of, make_service, signup, tiny_csv
from whymoved.export_xlsx import build_workbook


def _book(data: bytes):
    return load_workbook(io.BytesIO(data))


def test_every_kind_exports_a_workbook_with_a_summary_and_the_caveat():
    svc = make_service()
    user, _t, wid = signup(svc)
    ds = svc.create_demo(user, wid)
    for kind, params in (("changes", {"metric": "conversion"}), ("pvm", {}), ("market", {})):
        a = svc.create_analysis(user, ds["id"], {"kind": kind, **params})
        name, data = svc.export_xlsx(user, a["id"])
        wb = _book(data)
        assert name.endswith(".xlsx") and wb.sheetnames[0] == "Summary" and len(wb.sheetnames) >= 3
        text = " ".join(str(c.value) for row in wb["Summary"].iter_rows() for c in row if c.value)
        assert "not why" in text, kind
    data, _truth = screener_workbook()
    st = svc.upload_dataset(user, wid, "co.xlsx", data)
    a = svc.create_analysis(user, st["id"], {"kind": "statements"})
    wb = _book(svc.export_xlsx(user, a["id"])[1])
    assert wb.sheetnames == ["Summary", "Figures", "Ratios", "Growth", "Watchlist"]


def test_growth_sheet_uses_live_formulas_that_point_at_the_right_cells():
    svc = make_service()
    user, _t, wid = signup(svc)
    data, _truth = screener_workbook()
    st = svc.upload_dataset(user, wid, "co.xlsx", data)
    r = svc.create_analysis(user, st["id"], {"kind": "statements"})["result"]
    wb = _book(build_workbook(r))
    fig, gro = wb["Figures"], wb["Growth"]
    assert gro["B3"].value is None  # the first period has nothing to compare with
    for i in range(len(r["lines"])):
        assert fig.cell(row=i + 2, column=1).value == gro.cell(row=i + 3, column=1).value
        f = gro.cell(row=i + 3, column=3).value
        assert f.startswith("=") and f"Figures!C{i + 2}" in f and f"Figures!B{i + 2}" in f
    assert fig["B2"].value == r["lines"][0]["values"][0]


def test_text_from_a_file_never_becomes_a_formula_and_bad_numbers_become_blank():
    result = {"kind": "changes", "metric": "=1+1", "mode": "previous", "period_a": ["a", "b"],
              "period_b": ["c", "d"], "summary": "+cmd|' /C calc'!A0", "caveat": "not why",
              "findings": [{"rank": 1, "label": '=HYPERLINK("http://x","y")',
                            "explained": float("nan"), "share_of_change": float("inf"),
                            "ci_low": 1.0, "ci_high": 2.0}],
              "waterfall": []}
    wb = _book(build_workbook(result, [{"body": "@SUM(A1)"}]))
    seg = wb["Segments"]
    assert seg["B2"].data_type == "s" and seg["B2"].value.startswith("=HYPERLINK")
    assert seg["C2"].value is None and seg["D2"].value is None and seg["E2"].value == 1.0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value[:1] in "=+@" and ws.title != "Growth":
                    assert c.data_type == "s", (ws.title, c.coordinate, c.value)


def test_only_public_notes_are_exported_and_access_is_checked():
    svc = make_service()
    user, _t, wid = signup(svc)
    other, _t2, _w2 = signup(svc, "b@example.com")
    ds = svc.upload_dataset(user, wid, "t.csv", tiny_csv())
    a = svc.create_analysis(user, ds["id"], {"metric": "revenue"})
    svc.add_note(user, a["id"], "private words", public=False)
    svc.add_note(user, a["id"], "public words", public=True)
    wb = _book(svc.export_xlsx(user, a["id"])[1])
    text = json.dumps([c.value for row in wb["Summary"].iter_rows() for c in row])
    assert "public words" in text and "private words" not in text
    assert code_of(svc.export_xlsx, other, a["id"]) == (404, "not_found")
