# Round E2 pre-registration: Q-004 unchanged, judged once on 2015-2020

Written 2026-12-05, **before any Q-004 weight or return was computed on 2015-2020**. The commit that adds
this file is the pre-registration; `eq/e2.py` refuses to run unless this file and its own code are committed
and unchanged. One run only.

## Why this test
Round E1 is closed (`CONCLUSION_E1.md`). Q-004 came closest: Sharpe +0.21 over SPY on 1999-2014, but
bootstrap p 0.20, and it never faced random timing. Its selection for E2 was **informed by E1** (it is the
best of six), so a pass here is weaker evidence than for an idea fixed before any data was seen. E1 itself
names this test as the honest option.

## Eligibility of the window
- `data/trial_ledger.csv` has no validation or test row of any kind: R-0001..R-0007 are all train.
- 2015-2020 daily SPY/QQQ data has never been used to score Q-004 or any E1 rule. `CONCLUSION_E1.md`
  records that 2015-2026 was unread.
- **Disclosed overlaps:**
  - Round I1 (intraday) used SPY/QQQ 5-minute bars on 2016-2021 as its train split, for unrelated FVG and
    sweep setups. Q-004's signal was never computed there.
  - The broad market history of 2015-2020 (2018 Q4, the COVID crash) is general knowledge.
  - Nothing about Q-004 was changed for this test.
- The locked period (2021-01-01 → 2026-11-30) is untouched. `eq/e2.py` loads data only up to 2020-12-31
  and asserts that.

## Frozen rule
- **Rule:** `hypotheses/Q004_pullback_in_uptrend.py`, variation 0 (`rsi_in` 10, `exit_sma` 5), unchanged
  since its pre-registration (00bff78). R-0005 ran it at 4b537df.
  - Enter when SPY's close is above its 200-day average and the 2-period RSI is below 10.
  - Exit when the close is above the 5-day average.
  - Weight 0 or 1. Decided at the close and traded at the next session's open. No leverage or shorting.
- **History:** signals are computed on data from 1999-03-10 (the indicators warm up on train history).
  Only 2015-01-01 → 2020-12-31 is scored.
- **Engine:** `eq/engine.py` as of this commit. Since R-0005 it has only gained `random_timing` and
  `risk_cycles` (47f700b, insertions only); `returns` and `metrics` are the code that produced R-0005. Cash earns the 13-week
  T-bill (`^IRX`). Prices are Yahoo dividend-adjusted OHLC (manifest data hash `9026deec8530`).

## Window, costs, benchmarks
| | frozen value |
|---|---|
| Evaluation window | 2015-01-01 → 2020-12-31 (sessions 2015-01-02 … 2020-12-31) |
| Costs | 2 bps per side on weight traded; stress 5 bps (gated); 10 bps reported only |
| Benchmark 1 | SPY buy-and-hold, same costs |
| Benchmark 2 | fixed SPY/T-bill mix at Q-004's realised average exposure in the window (constant weight; drift rebalancing not charged, engine convention) |
| Benchmark 2b | fixed SPY/T-bill mix at Q-004's train exposure, 8.92% (reported, not gated) |
| Benchmark 3 | matched random timing: 1,000 circular shifts of Q-004's own weights inside the window, offset ≥ 252 sessions, seed 20261202 (`engine.random_timing`) |
| Check market | QQQ: the same rule on QQQ's own prices, traded in QQQ, against QQQ buy-and-hold |

## Primary metric
Sharpe ratio difference vs SPY buy-and-hold at 2 bps. Sharpe is the daily return in excess of T-bills,
annualised by √252.

## Minimum evidence
At least **20 risk-on cycles** (entries) in the window. Train averaged 6.2 a year, so about 37 are expected.
The data must also pass: the manifest hash check, every NYSE session present in the window, and the
lookahead check (5 truncations). If any fails, the result is **INSUFFICIENT EVIDENCE**, with the blocker,
and nothing is re-run with changes.

## Pass gates (all must hold)
1. Sharpe difference vs SPY > 0 at 2 bps (primary).
2. Total return > 90th percentile of matched random timing at 2 bps.
3. Total return > Benchmark 2 (SPY/T-bill at the same realised exposure) at 2 bps.
4. At 5 bps: Sharpe difference > 0 **and** total return > 90th percentile of random timing at 5 bps.
5. QQQ Sharpe difference > 0.
6. Sharpe difference > 0 in at least 2 of 3 two-year blocks (2015-16, 2017-18, 2019-20).

These are stricter than E1's validation gates. Those were Sharpe difference > 0, return > the **median** of
random timing, and QQQ > 0.

**Reported, not gated:**
- Uncertainty: block-bootstrap p (20-day blocks, one-sided, Sharpe difference ≤ 0) and a block-bootstrap
  95% interval for the Sharpe difference.
- The deflated Sharpe ratio over all experiment trials in the ledger.
- Max drawdown, exposure, trade count, turnover.
- Return by calendar year (strategy vs SPY).
- Share of total P&L from the best 5 trades, and the Sharpe difference without the single best trade.
- 10 bps costs.

## Decision after the run
- **PASS:** Q-004 becomes a candidate for a forward paper test. It does **not** unlock the locked test: any
  locked-test run needs its own written decision, committed before it.
- **FAIL:** Q-004 is closed. No variation, threshold change or other window is tried.
- **INSUFFICIENT EVIDENCE:** report the exact blocker. Nothing is changed and re-run.

Whatever the outcome, the run is logged as one row in `data/trial_ledger.csv` (rules `E2`) with a note
in `notes/`. Q-004 is not tuned after the result is seen.
