# Next stock hypotheses: shortlist and one unrun draft (2026-12-05)

> **Update:** hypothesis 1 was pre-registered as E3-01 and scored once (R-0009): **FAIL** on the concentration gate. See [`CONCLUSION_E3.md`](CONCLUSION_E3.md).

Written after E2 (Q-004 failed out of sample). Nothing here has been run, and **this file is not a
pre-registration**. A test needs its own committed note and rule, and the user's approval, first.

## What has failed so far (and why it matters for the next idea)
- **SPY daily timing (E1, E2):**
  - trend, volatility targeting, turn of month, RSI(2) pullback, variance risk premium, opex week.
  - The lower drawdowns mostly came from holding less SPY, which a fixed SPY/T-bill mix does for free.
  - The one near miss (Q-004) failed its pre-registered gates on new data (E2). It did beat its
    exposure-matched SPY/T-bill mix on raw return (+20.0% vs +14.7%), but lost to SPY on Sharpe (0.349 vs
    0.692), sat at the 72nd percentile of random timing, and failed 5 of 6 gates. It stays closed.
- **Intraday SPY/QQQ setups (I1):** real but below a round-trip cost.
- **Crypto:**
  - Trend (H-001) tracked exposure-matched BTC, with alt-coin beta.
  - Cross-sectional momentum (H-002) failed.
  - A CPI blackout (H-015) rested on one release.

**Recommendation: pause single-ETF SPY timing signals.** Seven rules on two windows found nothing that
passes its gates. Q-004 beat the same-exposure SPY/T-bill mix on raw return in E2, but not SPY's Sharpe or
random timing. Another SPY indicator is unlikely to change that. If one
more stock experiment is run, it should change *what is being timed* (several asset classes) and be judged
against the static allocation actually held, not against SPY.

## Shortlist (ranked by feasibility and quality of evidence)

### 1. Multi-asset trend overlay on a static diversified portfolio
- **Mechanism:**
  - Slow-moving capital and investor under-reaction make 6-12 month trends persist across asset classes
    (time-series momentum).
  - Equities, Treasuries and gold rarely crash together, so trend exits in one sleeve are often funded by
    another that is rising.
  - The claimed benefit is breadth: four sleeves that are only loosely correlated. Timing one market well is
    not required.
- **Falsifiable prediction:** a 4-asset portfolio (SPY, EFA, IEF, GLD at 25% each) that moves each sleeve to
  T-bills when its month-end close is below its 10-month average has a **higher Sharpe** and a **max drawdown
  at least one third smaller** than the same portfolio held static. Its return is above the 90th percentile
  of random timing of its own signals, at 5 bps per side.
- **Data:** Yahoo dividend-adjusted daily prices for EFA, IEF and GLD (new, hash-manifested), plus SPY and ^IRX
  already here. The ETFs are point-in-time prices. The universe is fixed in advance, but it was chosen knowing
  these funds exist and that gold rallied in the 2000s: disclose this.
- **Cost hurdle:** monthly decisions, about 3-5 sleeve switches a year. At 5 bps per side that is around
  0.05% a year, small next to the published effect (several % of drawdown reduction). At 10 bps it is still
  negligible, so the risk is no edge rather than costs.
- **How it differs from the failures:**
  - Q-001 and crypto H-001 timed **one** market against its own buy-and-hold.
  - This tests diversification plus trend against a static **multi-asset** mix, monthly not daily.
  - Overlap: it is still the trend family, and Q-001's only sign of value was a smaller drawdown.
- **Evidence:** strong externally. Trend across asset classes has been documented over a century and in
  dozens of markets (Moskowitz, Ooi and Pedersen 2012; Hurst, Ooi and Pedersen 2017), and the 10-month rule
  had out-of-sample years after Faber (2007). Weak in-house, since single-market trend failed twice here.

### 2. Pre-FOMC announcement drift
- **Mechanism:** equities earn a premium in the hours before scheduled Federal Reserve announcements, as
  investors are paid for carrying event risk that resolves at 2 p.m. (Lucca and Moench 2015).
- **Falsifiable prediction:** holding SPY from the open of the session before a scheduled announcement to the
  open of the session after it earns more than T-bills by more than 10 bps per event on average. It beats
  random sets of matched weekday sessions at the 90th percentile.
- **Data:** scheduled FOMC dates from the Federal Reserve's historical calendars, unscheduled meetings excluded
  (point-in-time: dates are announced a year ahead), plus SPY daily OHLC.
- **Cost hurdle:** 8 round trips a year at 2 bps per side is about 0.3% a year. A drift near the published
  ~0.3-0.5% per event would clear it easily; under 0.05% per event would not.
- **How it differs:** a scheduled-event risk premium, long only into the event. That is unlike the CPI study,
  which blocked a trend strategy's entries in crypto.
- **Evidence:** strong in the original sample (1994-2011), but later work finds the drift much weaker after
  publication. Only about 8 events a year means about 48 per six-year window, so the test has low power.
  Ranked second for that reason.

## Draft next experiment (E3-01), unrun
For hypothesis 1 only. To be turned into a committed pre-registration if, and only if, the user approves.

| | draft value |
|---|---|
| Universe | SPY, EFA, IEF, GLD at 25% each (fixed weights, nothing optimised) |
| Signal | At each month's last session close: a sleeve is held if its close > the average of its last 10 month-end closes, else that 25% sits in T-bills |
| Execution | Next session's open; 5 bps per side; stress 10 bps; cash earns ^IRX |
| Primary metric | Sharpe difference vs the static 25×4 portfolio (rebalanced monthly, same costs) |
| Gates (all) | Sharpe difference > 0; max drawdown ≤ ⅔ of static; return > 90th pct of random timing (each sleeve's signal shifted by one random offset ≥ 12 months); holds at 10 bps; ≥ 30 sleeve switches in the window |
| Also reported | Static 4-asset mix at the same average exposure; SPY 60 / T-bills 40 (the paper allocation); bootstrap interval; results by year and by sleeve |
| First judgment | **2005-09-01 → 2014-12-31** (corrected from 2005-01-01: GLD launched 2004-11-18 and needs 10 month-ends; see [`E3_PREREG.md`](E3_PREREG.md)). EFA, IEF and GLD have never been read here; SPY's 1999-2014 path has (7 trials) |
| Then | 2015-01-01 → 2020-12-31 only after a pass (SPY's path there is known from E2: disclose) |
| Locked | 2021-01-01 → 2026-11-30, untouched, once only, after a validation pass and a written decision |
| Stop rule | One rule, no variations. A fail ends the multi-asset trend line here |
