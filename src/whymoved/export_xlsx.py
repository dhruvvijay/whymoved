"""An Excel workbook for a finished analysis.

Sheets: Summary (headline, written summary, caveat, notes people marked public), then the numbers
behind the result. For financial statements the Growth sheet holds live Excel formulas that point
at the Figures sheet, so a reader can check them. Everything that came from an uploaded file is
written as plain text, never as a formula, so a cell such as `=HYPERLINK(...)` in someone's file
stays inert.
"""

from __future__ import annotations

import io
import math

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BOLD = Font(bold=True)
HEAD = PatternFill("solid", fgColor="DDE6F3")
WRAP = Alignment(wrap_text=True, vertical="top")
KIND_TITLES = {"statements": "financial statement ratios", "pvm": "price, volume and mix",
               "market": "market share bridge", "trends": "trend and seasonality",
               "forecast": "projection with a tested range"}


def title_for(r: dict) -> str:
    kind = r.get("kind", "changes")
    if kind == "statements":
        return f"{r.get('company') or 'Financial statements'}: {KIND_TITLES[kind]}"
    if kind in KIND_TITLES:
        return f"{r.get('metric')}: {KIND_TITLES[kind]}"
    what = "actual vs budget" if r.get("mode") == "budget" else "what changed"
    return f"{r.get('metric')}: {what}"


def subtitle_for(r: dict) -> str:
    kind = r.get("kind", "changes")
    if kind == "statements":
        return f"{r['period_a']} to {r['period_b']}, {len(r['periods'])} periods read"
    if kind == "trends":
        return f"{r.get('months')} months of data"
    if kind == "forecast":
        return f"{r.get('months')} months of history, projected {r.get('horizon')} months ahead"
    if r.get("mode") == "budget":
        return f"{r['period_b'][0]} to {r['period_b'][1]}"
    return f"{r['period_a'][0]} to {r['period_a'][1]} -> {r['period_b'][0]} to {r['period_b'][1]}"


def _clean(v):
    """A value that is safe to put in a cell: numbers stay numbers (NaN and inf become blank)."""
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return None if isinstance(v, float) and not math.isfinite(v) else v
    return str(v)


def _put(ws, row: int, col: int, value, bold: bool = False):
    value = _clean(value)
    cell = ws.cell(row=row, column=col)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # text, even if it starts with "=", "+", "-" or "@"
    if bold:
        cell.font = BOLD
        cell.fill = HEAD
    return cell


def _table(ws, top: int, header: list, rows: list[list]) -> int:
    for j, name in enumerate(header, 1):
        _put(ws, top, j, name, bold=True)
    for i, row in enumerate(rows, top + 1):
        for j, v in enumerate(row, 1):
            _put(ws, i, j, v)
    return top + len(rows) + 1


def _widths(ws, first: int = 14, rest: int = 14):
    for j in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(j)].width = first if j == 1 else rest


def _summary(wb, r: dict, notes: list[dict]):
    ws = wb.active
    ws.title = "Summary"
    _put(ws, 1, 1, title_for(r)).font = Font(bold=True, size=14)
    _put(ws, 2, 1, subtitle_for(r))
    row = 4
    for t in r.get("takeaways") or []:
        _put(ws, row, 1, f"- {t}")
        row += 1
    row += 1 if r.get("takeaways") else 0
    for para in str(r.get("summary") or "").split("\n\n"):
        _put(ws, row, 1, para).alignment = WRAP
        row += 1
    if notes:
        row += 1
        _put(ws, row, 1, "Notes written by people (not worked out by WhyMoved)", bold=True)
        row += 1
        for n in notes:
            _put(ws, row, 1, n["body"]).alignment = WRAP
            row += 1
    row += 1
    _put(ws, row, 1, r.get("caveat") or "This shows where the metric moved, not why it moved.")
    ws.column_dimensions["A"].width = 110


def _statements(wb, r: dict):
    periods = r["periods"]
    fig = wb.create_sheet("Figures")
    _put(fig, 1, 1, "Line item", bold=True)
    for j, p in enumerate(periods, 2):
        _put(fig, 1, j, p, bold=True)
    for i, line in enumerate(r["lines"], 2):
        _put(fig, i, 1, line["label"])
        for j, v in enumerate(line["values"], 2):
            _put(fig, i, j, v)
    _widths(fig, 34)
    rat = wb.create_sheet("Ratios")
    _table(rat, 1, ["Ratio", "Unit", *periods, "Formula"],
           [[x["label"], x["unit"], *x["values"], x.get("formula", "")] for x in r["ratios"]])
    _widths(rat, 30)
    gro = wb.create_sheet("Growth")
    _put(gro, 1, 1, "Growth over the previous period (live formulas on the Figures sheet)",
         bold=True)
    _put(gro, 2, 1, "Line item", bold=True)
    for j, p in enumerate(periods, 2):
        _put(gro, 2, j, p, bold=True)
    for i, line in enumerate(r["lines"], 3):
        _put(gro, i, 1, line["label"])
        src = i - 1  # same line on Figures (its rows start at 2, these start at 3)
        for j in range(3, len(periods) + 2):
            cur = f"Figures!{get_column_letter(j)}{src}"
            prev = f"Figures!{get_column_letter(j - 1)}{src}"
            c = gro.cell(row=i, column=j)
            c.value = f'=IF(OR({prev}="",{prev}=0,{cur}=""),"",{cur}/ABS({prev})-1)'
            c.number_format = "0.0%"
    _widths(gro, 34)
    wl = r.get("watchlist")
    if wl:
        ws = wb.create_sheet("Watchlist")
        _table(ws, 1, ["Check", "Level", "Detail"],
               [[f["title"], f["level"], f["detail"]] for f in wl["flags"]])
        base = len(wl["flags"]) + 3
        _put(ws, base, 1, "Checks that found nothing", bold=True)
        for k, name in enumerate(wl["clear"], base + 1):
            _put(ws, k, 1, name)
        skip = base + len(wl["clear"]) + 2
        _put(ws, skip, 1, "Checks skipped (a needed line was missing)", bold=True)
        for k, name in enumerate(wl["skipped"], skip + 1):
            _put(ws, k, 1, name)
        ws.column_dimensions["A"].width = 44
        ws.column_dimensions["C"].width = 90


def _changes(wb, r: dict):
    ws = wb.create_sheet("Segments")
    _table(ws, 1, ["Rank", "Segment", "Moved by", "Share of change", "Interval low",
                   "Interval high", "Rate effect", "Mix effect"],
           [[f["rank"], f["label"], f["explained"], f["share_of_change"], f["ci_low"],
             f["ci_high"], f.get("rate_effect"), f.get("mix_effect")]
            for f in r.get("findings", [])])
    _widths(ws, 8, 18)
    ws.column_dimensions["B"].width = 44
    wf = wb.create_sheet("Waterfall")
    _table(wf, 1, ["Step", "Value", "Kind"],
           [[w["label"], w["value"], w["kind"]] for w in r.get("waterfall", [])])
    wf.column_dimensions["A"].width = 44


def _segments(wb, r: dict):
    segs = r.get("segments") or []
    keys = list(segs[0]) if segs else []
    ws = wb.create_sheet("Segments")
    _table(ws, 1, keys, [[s.get(k) for k in keys] for s in segs])
    _widths(ws, 44, 16)
    wf = wb.create_sheet("Waterfall")
    _table(wf, 1, ["Step", "Value", "Kind"],
           [[w["label"], w["value"], w["kind"]] for w in r.get("waterfall", [])])
    wf.column_dimensions["A"].width = 44


def _trends(wb, r: dict):
    keys = ["month", "value", "mom", "yoy", "ma3", "ma12"]
    ws = wb.create_sheet("Months")
    _table(ws, 1, keys, [[m.get(k) for k in keys] for m in r.get("series", [])])
    _widths(ws, 12, 14)


def _forecast(wb, r: dict):
    ws = wb.create_sheet("Projection")
    keys = ["month", "value", "low", "high"]
    _table(ws, 1, keys, [[m.get(k) for k in keys] for m in r.get("forecast", [])])
    _widths(ws, 12, 14)
    bt = r.get("backtest", {})
    ws2 = wb.create_sheet("Backtest")
    _table(ws2, 1, ["month", "actual", "projected from earlier data"],
           [[m.get("month"), m.get("actual"), m.get("predicted")] for m in bt.get("holdout", [])])
    row = len(bt.get("holdout", [])) + 3
    for label, key in (("Average error of the method", "mape"),
                       ("Average error of 'same month last year'", "naive_mape")):
        _put(ws2, row, 1, label, True)
        _put(ws2, row, 2, bt.get(key))
        row += 1
    _widths(ws2, 40, 18)
    ws3 = wb.create_sheet("History")
    _table(ws3, 1, ["month", "value"],
           [[m.get("month"), m.get("value")] for m in r.get("history", [])])
    _widths(ws3, 12, 14)


def build_workbook(result: dict, notes: list[dict] | None = None) -> bytes:
    """`notes` are the notes a person marked public; pass nothing to leave notes out."""
    wb = Workbook()
    _summary(wb, result, notes or [])
    kind = result.get("kind", "changes")
    if kind == "statements":
        _statements(wb, result)
    elif kind in ("pvm", "market"):
        _segments(wb, result)
    elif kind == "trends":
        _trends(wb, result)
    elif kind == "forecast":
        _forecast(wb, result)
    else:
        _changes(wb, result)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
