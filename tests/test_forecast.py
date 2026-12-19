"""The projection: calibration against known truth, honesty about its limits, and the app path."""

import io
import json
import re

import numpy as np
import pandas as pd

from whymoved.export_xlsx import build_workbook
from whymoved.forecast import MIN_MONTHS, ForecastError, forecast
from whymoved.monthly import make_monthly
from whymoved.service import ServiceError

CAUSAL = re.compile(r"\b(caused?|causing|because|due to|led to|leads to|reason|result of|"
                    r"resulted|driven by|thanks to|owing to)\b", re.I)


def _series(seed, months, **kw):
    d = make_monthly(seed, months=months, **kw)
    return d.set_index("month")["revenue"]


def _raises(fn):
    try:
        fn()
    except ServiceError as exc:
        return exc.message
    except (ForecastError, ValueError) as exc:
        return str(exc)
    raise AssertionError("expected an error")


def test_range_covers_the_real_future_about_as_often_as_it_claims():
    hits, total, beat = 0, 0, 0
    for seed in range(25):
        s = _series(seed, 54)
        f = forecast(s.iloc[:48], 6)
        fut = s.iloc[48:].to_numpy()
        hits += int(((fut >= f.table.low.to_numpy()) & (fut <= f.table.high.to_numpy())).sum())
        total += len(fut)
        beat += int(f.beats_naive)
    coverage = hits / total
    assert 0.65 <= coverage <= 0.95, coverage      # claims 80%
    assert beat >= 20                              # clean seasonal data: should beat last year


def test_point_projection_is_close_when_the_pattern_is_stable():
    s = _series(1, 54, noise=0.01)
    f = forecast(s.iloc[:48], 6)
    err = np.abs(f.table.value.to_numpy() / s.iloc[48:].to_numpy() - 1)
    assert err.max() < 0.05
    assert (f.table.low <= f.table.value).all() and (f.table.value <= f.table.high).all()


def test_range_widens_with_distance_and_with_noise():
    quiet = forecast(_series(2, 48, noise=0.01), 6).table
    loud = forecast(_series(2, 48, noise=0.08), 6).table
    w = lambda t: (t.high - t.low) / t.value  # noqa: E731
    assert w(loud).iloc[0] > w(quiet).iloc[0]
    assert w(loud).iloc[-1] > w(loud).iloc[0]


def test_a_level_shift_inside_the_history_is_reported_as_a_large_backtest_error():
    smooth = forecast(_series(4, 48), 6)
    shocked = forecast(_series(4, 48, shock_month=34, shock_multiplier=0.6), 6)
    assert shocked.backtest_mape > smooth.backtest_mape * 2


def test_refuses_what_it_cannot_support():
    assert str(MIN_MONTHS) in _raises(lambda: forecast(_series(1, 29), 6))
    s = _series(1, 40)
    s.iloc[10] = np.nan
    assert "missing" in _raises(lambda: forecast(s, 6))
    assert "1 to 12" in _raises(lambda: forecast(_series(1, 40), 13))


def test_zero_months_fall_back_to_the_additive_model_and_say_so():
    s = _series(1, 40)
    s.iloc[5] = 0.0
    f = forecast(s, 6)
    assert f.model == "additive" and any("additive" in n for n in f.notes)


from .test_analyses import _csv, _service  # noqa: E402


def test_forecast_through_the_service_is_json_safe_and_not_causal():
    svc, user, wid = _service()
    ds = svc.upload_dataset(user, wid, "m.csv", _csv(make_monthly(3, months=42)))
    res = svc.create_analysis(user, ds["id"], {"kind": "forecast", "metric": "revenue",
                                               "horizon": 6})["result"]
    json.dumps(res, allow_nan=False)
    assert res["kind"] == "forecast" and len(res["forecast"]) == 6 and len(res["history"]) == 42
    assert res["forecast"][0]["month"] == "2026-07"
    assert "not why" in res["caveat"].lower()
    assert "projection of past patterns" in res["summary"]
    assert not CAUSAL.search(res["summary"]), res["summary"]
    bt = res["backtest"]
    assert bt["points"] >= 12 and 0 <= bt["mape"] < 0.2 and len(bt["holdout"]) == 6


def test_forecast_refuses_short_series_with_a_plain_message():
    svc, user, wid = _service()
    ds = svc.upload_dataset(user, wid, "s.csv", _csv(make_monthly(3, months=26)))
    msg = _raises(lambda: svc.create_analysis(user, ds["id"], {"kind": "forecast",
                                                               "metric": "revenue"}))
    assert "30 months" in msg
    ds2 = svc.upload_dataset(user, wid, "ok.csv", _csv(make_monthly(3, months=36)))
    assert "1 to 12" in _raises(lambda: svc.create_analysis(
        user, ds2["id"], {"kind": "forecast", "metric": "revenue", "horizon": 99}))
    assert "whole number" in _raises(lambda: svc.create_analysis(
        user, ds2["id"], {"kind": "forecast", "metric": "revenue", "horizon": "abc"}))


def test_forecast_workbook_has_projection_backtest_and_history_sheets():
    from openpyxl import load_workbook
    svc, user, wid = _service()
    ds = svc.upload_dataset(user, wid, "m.csv", _csv(make_monthly(3, months=40)))
    res = svc.create_analysis(user, ds["id"], {"kind": "forecast", "metric": "revenue",
                                               "horizon": 3})["result"]
    wb = load_workbook(io.BytesIO(build_workbook(res)))
    assert wb.sheetnames[0] == "Summary"
    assert {"Projection", "Backtest", "History"} <= set(wb.sheetnames)
    ws = wb["Projection"]
    assert ws.max_row == 4 and ws["A1"].value == "month"
    assert pd.notna(ws["C2"].value) and ws["C2"].value <= ws["B2"].value <= ws["D2"].value
