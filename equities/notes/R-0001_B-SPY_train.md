# R-0001: B-SPY Buy and hold (variation 0, train)

- Run at 2026-12-02T20:55:17, commit `4b537df`, data `9026deec8530`
- Params: `{}`  Reason: round E1, as pre-registered
- Cost 2 bps/side (stress 5); trade at next open; cash earns T-bills

| | strategy (SPY) | buy-and-hold SPY | SPY at same exposure |
|---|---|---|---|
| total return | 111.2% | 111.2% | 111.2% |
| CAGR | 4.85% | 4.85% | 4.85% |
| Sharpe | 0.238 | 0.238 | 0.238 |
| max drawdown | -55.2% | -55.2% | -55.2% |
| volatility | 20.3% | 20.3% | 20.3% |
| avg exposure | 1.00 | 1.00 | 1.00 |

- Entries 1, turnover 0.1x/yr
- Sharpe diff +0.000, bootstrap p 1.000, better in 0/5 sub-periods
- At 5 bps: Sharpe 0.238 vs 0.238; QQQ Sharpe diff +0.000
- Deflated Sharpe 0.828 over 0 experiment trial(s)
