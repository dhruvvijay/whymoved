"""A projection of a monthly series, with a range, and a record of how well the method did before.

What it is
    Take the seasonal pattern and the recent growth rate of the series and carry them forward a
    few months. The result is a PROJECTION OF PAST PATTERNS. It is not a prediction of the
    business: a price change, a new product, a lost customer or a one-off event is invisible to
    it unless it is already in the history.

How it works
    1. Learn the seasonal index (see trends.seasonal_split) from the history.
    2. Remove the seasonal pattern and fit a straight line (a constant percentage growth for
       the multiplicative model) to the last 24 months.
    3. Extend the line and put the seasonal pattern back.

How the range is sized, and how the method is judged
    A rolling-origin backtest: pretend we were standing at each month from the 24th onward, make
    the projection using only what was known then, and compare with what really happened. The
    spread of those errors sizes the 80% range (errors are scaled by the square root of how far
    ahead the month is). The same backtest scores the method against a plain "same month last
    year" guess, and the page says so when the plain guess does as well or better.
    The range is estimated from the same backtest, so it is somewhat optimistic; with only a
    few years of data it is rough.

Limits
    Needs 30 months without gaps (24 to learn from and 6 to test on). It refuses with less.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from whymoved.trends import TrendError, seasonal_split

MIN_MONTHS = 30
LEARN_MONTHS = 24     # the shortest history the seasonal index needs
FIT_WINDOW = 24       # months used for the growth line
LEVEL = 0.8           # the range covers about 80% of backtest errors


class ForecastError(ValueError):
    """The series cannot support a projection."""


@dataclass
class Forecast:
    model: str
    horizon: int
    table: pd.DataFrame            # month, value, low, high
    backtest_mape: float
    naive_mape: float
    beats_naive: bool
    origins: int
    points: int
    holdout: pd.DataFrame          # month, actual, predicted  (last origin only)
    by_step: list[dict]            # step, mape
    interval_level: float = LEVEL
    notes: list[str] = field(default_factory=list)


def _project(train: pd.Series, horizon: int, model: str) -> np.ndarray:
    """Project `horizon` months after the end of `train`."""
    split = seasonal_split(train, model)
    idx = split.seasonal_index
    seas = idx.reindex(train.index.month).to_numpy()
    mult = model == "multiplicative"
    adj = train.to_numpy() / seas if mult else train.to_numpy() - seas
    recent = adj[-FIT_WINDOW:]
    t = np.arange(len(recent))
    y = np.log(recent) if mult else recent
    slope, intercept = np.polyfit(t, y, 1)
    future_t = len(recent) + np.arange(horizon)
    base = intercept + slope * future_t
    future_months = pd.date_range(train.index[-1] + pd.offsets.MonthBegin(1), periods=horizon,
                                  freq="MS").month
    fseas = idx.reindex(future_months).to_numpy()
    return np.exp(base) * fseas if mult else base + fseas


def _naive(series: pd.Series, origin: int, step: int) -> float:
    """Same month last year, using only values before `origin`."""
    pos = origin + step - 1 - 12
    return float(series.iloc[pos]) if pos < origin else float("nan")


def forecast(series: pd.Series, horizon: int = 6, model: str = "multiplicative") -> Forecast:
    if not 1 <= horizon <= 12:
        raise ForecastError("the projection can look 1 to 12 months ahead")
    s = series.astype(float)
    if s.isna().any():
        raise ForecastError("the series has missing months; fill or trim them first")
    n = len(s)
    if n < MIN_MONTHS:
        raise ForecastError(f"a projection needs at least {MIN_MONTHS} months in a row (24 to "
                            f"learn the pattern and 6 to test it); this series has {n}")
    notes: list[str] = []
    if model == "multiplicative" and (s <= 0).any():
        model = "additive"
        notes.append("Some months are zero or negative, so the additive model was used.")
    mult = model == "multiplicative"

    # rolling-origin backtest
    errs: list[tuple[int, float]] = []          # (step, error on the model's scale)
    ape_model: dict[int, list[float]] = {}
    ape_naive: dict[int, list[float]] = {}
    holdout_rows: list[dict] = []
    origins = 0
    for o in range(LEARN_MONTHS, n):
        steps = min(horizon, n - o)
        try:
            pred = _project(s.iloc[:o], steps, model)
        except (TrendError, ValueError, np.linalg.LinAlgError):
            continue
        origins += 1
        for k in range(1, steps + 1):
            actual = float(s.iloc[o + k - 1])
            p = float(pred[k - 1])
            if mult and (p <= 0 or actual <= 0):
                continue
            errs.append((k, float(np.log(actual / p)) if mult else actual - p))
            if actual != 0:
                ape_model.setdefault(k, []).append(abs(actual - p) / abs(actual))
                nv = _naive(s, o, k)
                if np.isfinite(nv):
                    ape_naive.setdefault(k, []).append(abs(actual - nv) / abs(actual))
        if o == max(LEARN_MONTHS, n - horizon):
            holdout_rows = [{"month": s.index[o + k], "actual": float(s.iloc[o + k]),
                             "predicted": float(pred[k])} for k in range(steps)]
    if len(errs) < 12:
        raise ForecastError("too few backtest points to size a range; add more months")

    norm = np.array([e / np.sqrt(k) for k, e in errs])
    q_lo, q_hi = np.quantile(norm, [(1 - LEVEL) / 2, 1 - (1 - LEVEL) / 2])
    q_lo, q_hi = min(q_lo, 0.0), max(q_hi, 0.0)

    point = _project(s, horizon, model)
    months = pd.date_range(s.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    steps_arr = np.arange(1, horizon + 1)
    if mult:
        lo = point * np.exp(q_lo * np.sqrt(steps_arr))
        hi = point * np.exp(q_hi * np.sqrt(steps_arr))
    else:
        lo = point + q_lo * np.sqrt(steps_arr)
        hi = point + q_hi * np.sqrt(steps_arr)
    table = pd.DataFrame({"month": months, "value": point, "low": lo, "high": hi})

    all_model = [x for v in ape_model.values() for x in v]
    # score the plain guess only on points where it exists, and the method on the same points
    paired_m, paired_n = [], []
    for k in ape_model:
        m_k, n_k = ape_model[k], ape_naive.get(k, [])
        if len(m_k) == len(n_k):
            paired_m += m_k
            paired_n += n_k
    mape = float(np.mean(all_model))
    naive_mape = float(np.mean(paired_n)) if paired_n else float("nan")
    model_on_pairs = float(np.mean(paired_m)) if paired_m else mape
    beats = bool(np.isfinite(naive_mape) and model_on_pairs < naive_mape)
    by_step = [{"step": k, "mape": float(np.mean(v)), "n": len(v)}
               for k, v in sorted(ape_model.items())]

    if not beats:
        notes.append("A plain 'same month last year' guess did as well as or better than this "
                     "method in the backtest, so treat the projection with extra caution.")
    if mape > 0.15:
        notes.append(f"The method was off by about {mape * 100:.0f}% on average in the backtest, "
                     "which is large; the range is wide for that reason alone.")
    if n < 36:
        notes.append("Under three years of history: the seasonal pattern and the range both "
                     "rest on few points and are rough.")
    notes.append("The projection extends past patterns. It cannot see a price change, a launch, "
                 "a lost customer or any one-off event that is not already in the history.")
    return Forecast(model, horizon, table, mape, naive_mape, beats, origins, len(errs),
                    pd.DataFrame(holdout_rows), by_step, notes=notes)
