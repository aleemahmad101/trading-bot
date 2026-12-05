# Equities pipeline audit (2026-12-05)

Path traced: Yahoo data → signal → next-open execution → costs and dividends → portfolio returns →
benchmarks → trial ledger. **No material defect found, so nothing in `eq/` was changed** and no historical
result moved.

| Check | Evidence |
|---|---|
| Signal timing | `engine.returns` uses `w[d-2]` for the overnight leg and `w[d-1]` for the open→close leg. An independent loop re-implementing the timing reproduced R-0005 exactly (total +104.96%, Sharpe 0.448, max DD −14.91%, exposure 8.92%, 99 entries). Existing tests: same-close oracle cannot profit; a weight affects only the next session |
| Adjusted prices and dividends | Yahoo `auto_adjust=True` scales O, H, L and C by the same factor, so the ex-date overnight return already contains the dividend. Nothing adds dividends again (no double count). SPY's 1999-2014 total of +111% vs a price-only gain of roughly +58% is consistent with dividends included once |
| Calendar and half-days | SPY and QQQ have every NYSE session from `eq/cal.py` for 1999-03-10 → 2026-11-30: 0 missing, 0 extra, 0 duplicates, 0 NaN opens or closes, no open outside the high-low range. Half-days are ordinary sessions with real prices |
| Stale or missing quotes | No zero-range days. `^IRX` is missing on 8 bond-market holidays (e.g. Columbus/Veterans Day), forward-filled from the prior day |
| Costs | Charged once per weight change at the open (`|w[d-1] − w[d-2]|` × bps); covered by `test_costs_charged_on_each_change` |
| Ledger | R-0005 reproduced; data hash 9026deec8530 unchanged since E1 |

Lower priority (recorded, not changed; each affects every strategy and benchmark the same way):
1. The cash leg uses the same day's `^IRX` close, a discount yield divided by 252, applied to the overnight
   share `1 − w[d-2]`. Exact daily accrual would move results by basis points over years. Benefit: cosmetic.
2. A constant-weight benchmark is assumed rebalanced daily at no cost (documented engine convention). A real
   SPY/T-bill mix pays a little to rebalance, so the same-exposure benchmark is very slightly flattered.
3. Leading `^IRX` gaps are back-filled (`bfill`); there are none after 1999-03-10, so it has no effect today.
