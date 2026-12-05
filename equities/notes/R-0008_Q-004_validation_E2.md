# R-0008: Q-004 frozen evaluation on 2015-2020 (round E2)

Pre-registration: [`E2_PREREG.md`](../E2_PREREG.md). Commit `ae20d01`, data `9026deec8530`. Result file `data/E2_result.json`.

## Verdict: **FAIL**

| 2015-01-02 → 2020-12-31 | Q-004 | SPY | SPY/T-bill at same exposure | at train exposure 8.92% |
|---|---|---|---|---|
| total return | +20.0% | +104.5% | +14.7% | +13.0% |
| CAGR | +3.1% | +12.7% | +2.3% | +2.1% |
| Sharpe | 0.349 | 0.692 | 0.689 | 0.688 |
| max drawdown | -8.7% | -33.7% | -4.1% | -3.3% |
| exposure | 0.110 | 1.000 | 0.110 | 0.089 |

- Trades 48, risk-on cycles 48, turnover 16.0x/yr, win rate 69%
- Sharpe diff vs SPY -0.343; bootstrap p 0.804; 95% interval -1.172 … +0.415
- Random timing (1,000 shifts): median 11.4%, 90th pct 29.8%; Q-004 at the 72% percentile
- 5 bps: Q-004 16.6% (Sharpe 0.278) vs SPY Sharpe 0.692; random 90th pct 26.1%
- 10 bps (reported): Q-004 11.1%, Sharpe 0.158
- QQQ: Sharpe 0.245 vs 0.972 (-0.727); return 17.5% vs 220.3%
- Deflated Sharpe 0.723 over 7 experiment trials
- Concentration: best 5 trades = 95% of summed trade log-return; Sharpe diff without the best trade -0.443

| block | Q-004 Sharpe | SPY Sharpe | Q-004 return | SPY return |
|---|---|---|---|---|
| 2015-2016 | 0.746 | 0.499 | +7.9% | +13.4% |
| 2017-2018 | -0.206 | 0.535 | -0.5% | +16.1% |
| 2019-2020 | 0.593 | 0.951 | +11.8% | +55.3% |

| year | Q-004 | SPY | exposure | entries |
|---|---|---|---|---|
| 2015 | +4.5% | +1.2% | 0.127 | 11 |
| 2016 | +3.3% | +12.0% | 0.099 | 6 |
| 2017 | +4.8% | +21.7% | 0.056 | 7 |
| 2018 | -5.0% | -4.6% | 0.163 | 9 |
| 2019 | +4.5% | +31.2% | 0.103 | 7 |
| 2020 | +7.0% | +18.3% | 0.111 | 8 |

## Gates

- FAIL  1 Sharpe diff vs SPY > 0 (2 bps)
- FAIL  2 return > 90th pct random timing (2 bps)
- PASS  3 return > SPY/T-bill mix at same exposure
- FAIL  4 at 5 bps: Sharpe diff > 0 and return > 90th pct random timing
- FAIL  5 QQQ Sharpe diff > 0
- FAIL  6 Sharpe diff > 0 in >= 2 of 3 two-year blocks
