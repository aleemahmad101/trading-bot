# Conclusion, round E3: the trend overlay rests on 2008, and fails its concentration gate

Written 2026-12-05.
- Pre-registration: [`E3_PREREG.md`](E3_PREREG.md), commit `f0d6848`, approved by the user before any
  window data was downloaded.
- Data manifest: `2837b09` (hash `6aa165998b9d`).
- Run: R-0009, once. Note: [`notes/R-0009_E3-01_train_E3.md`](notes/R-0009_E3-01_train_E3.md). Plots:
  [`reports/e3/`](reports/e3/).

**Verdict: FAIL** (4 of 5 gates pass; gate 5, concentration, fails). The evidence minimum was met: 112
months, 51 sleeve switches (≥ 30 needed), full coverage for all four ETFs and `^IRX`, and the lookahead check
passed. So this is a fair test, not insufficient evidence.

| 2005-09-01 → 2014-12-31, 5 bps | Overlay | Fixed 25×4 | Exposure-matched (ex-post, 74%) | SPY 60/40 |
|---|---|---|---|---|
| Net return | +103.4% | +102.5% | +75.4% | +65.4% |
| Sharpe | 0.802 | 0.571 | 0.569 | 0.397 |
| Max drawdown | −11.1% | −30.0% | −22.8% | −36.9% |
| Volatility | 8.3% | 12.3% | 9.0% | 12.2% |

| Gate | Result |
|---|---|
| 1 Sharpe > fixed (primary) | ✅ +0.232 (bootstrap p 0.18; 95% interval −0.25 … +0.76) |
| 2 Max drawdown ≤ ⅔ of fixed | ✅ 11.1% vs 30.0% (0.37×) |
| 3 Return > 90th pct of random timing | ✅ 103.4% vs 88.4% (96th percentile) |
| 4 At 10 bps, gates 1 and 3 hold | ✅ Sharpe 0.793 vs 0.569; 101.9% vs 86.9% |
| 5 Gate 1 holds without the best year | ❌ without 2008 the Sharpe difference is **−0.093** |

## What it says
- **The whole advantage is one year.**
  - In 2008 the overlay made +4.3% while the fixed portfolio lost 15.8%.
  - In the other nine calendar years (2005 is Sep-Dec only) it trailed in eight; 2013 was the exception.
    Notable gaps: 2010 (+4.8% vs +16.2%) and 2012 (+1.3% vs +11.6%),
    as whipsaw exits missed rebounds.
  - It ended level with the fixed portfolio on return (+103.4% vs +102.5%), with much less risk on the way.
    That risk reduction happened once.
- **The drawdown cut is real in this sample but comes from a single event.** The 2008-09 exits took the
  overlay to 25-50% invested. That is the published mechanism working, but one crisis cannot show it repeats.
  The pre-registration named this risk and set gate 5 for it.
- **Timing, not just holding less, mattered in 2008.**
  - The overlay beat 96% of random re-timings of its own signals.
  - It beat the fixed mix held at the same 74% exposure (Sharpe 0.80 vs 0.57; drawdown −11% vs −23%).
  - But the bootstrap interval for the Sharpe gain still spans zero (p 0.18).
- **The equity sleeves did the work.** SPY and EFA timing each added Sharpe (+0.14, +0.16 marginal). Timing IEF
  and GLD cost return (−6.1%, −4.0% marginal), so trend exits on bonds and gold mostly whipsawed.
- **Costs were not the issue.** Turnover averaged one switch every two months, and the cumulative cost drag
  was about 0.7% at 5 bps and 1.5% at 10 bps over 9.3 years.

## Status
- **E3-01 is closed.** Per the pre-registration and the round-of-one stop rule, no other lookback, weights,
  universe, or "equities-only" version is tried. The equities-only observation above is post hoc and is not
  a new hypothesis.
- **Not read:** validation (2015-2020) for these ETFs, and the locked test (2021-2026). Not opened.
- **Ledger:** R-0009 added (rules E3). Earlier rows are unchanged.

## Taken together
- **Tally:** stock research so far is E1 (6 daily SPY rules), E2 (a re-test of Q-004), I1 (3 intraday setups)
  and E3 (1 overlay). That is ten distinct ideas, with zero survivors.
- **E3 came closest:** it is the first to pass the performance, timing and cost gates, but its evidence is one
  crisis.
- **The practical reading is unchanged:** a fixed allocation sized to the drawdown you can live with is what
  holds up. A trend overlay may cut crash losses, but this test cannot tell a repeatable edge from one good
  year.
