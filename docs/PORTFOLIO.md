# WhyMoved: portfolio notes

Everything here is written so that each claim can be checked in the repository. Numbers come
from `docs/BENCHMARK.md`, the test suite and the browser checks. Re-run them before you quote
them (`python scripts/run_benchmark.py`, the test runner, `web_tests/e2e*.py`).

## One-line pitch

"A web app that shows which parts of a business account for a change in a metric, and says
'no clear driver' when that is the honest answer. It localises changes; it never claims causes."

## Resume bullets (pick 3-4)

- Built WhyMoved, a full-stack analytics app (Python, pandas, FastAPI, SQLite, plain JavaScript)
  that decomposes a metric change between two periods into segment contributions, splitting
  ratio metrics (conversion, margin) into a rate effect and a mix effect that add up exactly.
- Added a trust layer (bootstrap intervals, low-sample guard, overlap peeling, explicit "no clear
  driver" verdict) and benchmarked it against planted ground truth: right first finding in 100 of
  100 runs on four single-cause scenarios, 0 false alarms in 100 no-change runs, and a published
  sensitivity limit (a 10% drop in one segment is found about 20% of the time).
- Wrote an importer for real annual-report workbooks (Screener.in layout, several statements
  stacked on one sheet) that maps line items to roles, computes up to 18 ratios plus an exact
  DuPont split of ROE, treats banks differently, and lists every ratio it cannot compute
  instead of guessing. Tested on real HDFC Bank and Reliance Industries exports.
- Added a projection that carries seasonality and recent growth forward with an 80% range, and
  scores itself with a rolling-origin backtest against a "same month last year" baseline. On
  40 synthetic series the range held the real next six months 80% of the time; the page says
  when the plain baseline does as well. Labelled a projection of past patterns, not a prediction.
- Shipped a secured multi-user service: scrypt password hashing, hashed session and share tokens,
  workspace isolation (other workspaces' ids answer 404), login throttling, revocable read-only
  share links, a whitelist formula parser (no `eval`), and a dependency-free front end that
  renders server text with `textContent` only.
- Tested end to end: about 230 Python tests, JavaScript unit tests, and headless-Chromium
  checks that drive the real service (upload, analyse, note, share, revoke, hostile file names,
  phone-width layout), plus a smoke test for a running server.

## A two-minute demo

1. **Sample data** (10 s). Click "Try sample data". The page says what the planted problem is.
2. **Scan** (20 s). "Scan every number column" ranks columns by change; open `conversion`.
3. **Result** (40 s). Point at the waterfall: one segment accounts for the drop, with a 95%
   interval, and the text separates the segment's own rate change from a traffic-mix shift.
   Read the last line aloud: "this shows where the metric moved, not why."
4. **Notes** (15 s). Add a note ("paid search was paused that week"), tick "Show on the share
   link". Say: the tool finds where, people supply why, and the page labels which is which.
5. **Real file** (35 s). Upload an annual-report export. Show the ROE waterfall, the watchlist
   (every flag shows its numbers), and the bank-versus-company note on the comparison page.

## Questions you will be asked

**Why not just say what caused the change?** Data alone rarely shows causes. A segment that
explains most of a drop is where to look; a cause needs someone who knows the business. The
narrative text is tested against a pattern list so it never says "because" or "due to".

**How do you know it works?** Planted ground truth: the generator creates data with a known
cause, and the benchmark counts how often the engine finds it, with Wilson intervals. It also
has a no-change run (false alarms) and a random-week placebo test. The limits are published:
small real changes are missed on purpose to avoid false alarms.

**Isn't a forecast a prediction, and doesn't that break "where, not why"?** It is a projection of
past patterns and is labelled that way. It makes no claim about causes. It is also checked
against its own history: standing at each month from the 24th onward, it projects forward
using only what was known then and is scored against what happened, beside a plain "same month
last year" guess. The range comes from those errors, and the page says when the plain guess does
as well. It cannot see a price change or launch that is not already in the history.

**What is the rate versus mix split?** For a ratio such as conversion = orders / visits, a
segment can contribute because its own ratio changed (rate effect) or because its share of
traffic changed (mix effect). With weights w and segment ratio r: rate = w_B (r_B - r_A) and
mix = (w_B - w_A)(r_A - R_A), where R_A is the overall ratio. The two sum exactly to the
segment's contribution.

**What did the bootstrap do?** It resamples days with replacement to get an interval for each
segment's contribution and a z-style score; a finding needs to clear a strict threshold and
enough data before it is reported.

**What would you change with more time?** Real data runs (the public-data check script exists
but has not been run on a large public file), a Postgres version of one storage file, a job
queue for large files, and bank-specific ratios such as net interest margin.

## Honest limitations (say them before they are found)

- Sensitivity is limited by design; "no clear driver" does not prove nothing moved.
- Benchmarked on synthetic data; real data is harder.
- Statement ratios depend on how the file labels lines; the mapping can be corrected by hand.
  Cost of goods sold from Screener files is raw material cost only, so gross margin is rough.
- No email verification, password reset or 2FA; analyses run inside the request.
- The free Render tier loses its SQLite data at every spin-down (see `docs/DEPLOY.md`).
