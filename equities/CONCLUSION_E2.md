# Conclusion, round E2: Q-004 fails out of sample, and is closed

Written 2026-12-05. Pre-registration: [`E2_PREREG.md`](E2_PREREG.md) (commit `ae20d01`). Run: R-0008, once.
Note: [`notes/R-0008_Q-004_validation_E2.md`](notes/R-0008_Q-004_validation_E2.md). Full output: `data/E2_result.json`.

**Verdict: FAIL** (5 of 6 gates). The evidence minimum was met (48 risk-on cycles ≥ 20; data hash, sessions
and the lookahead check passed), so this is a fair test, not insufficient evidence.

| 2015-01-02 → 2020-12-31, 2 bps | Q-004 | SPY | SPY/T-bill at same exposure (11.0%) |
|---|---|---|---|
| Net return | +20.0% | +104.5% | +14.7% |
| Sharpe | 0.349 | 0.692 | 0.689 |
| Max drawdown | −8.7% | −33.7% | −4.1% |
| Exposure / trades | 11.0% / 48 | 100% | 11.0% |

| Gate | Result |
|---|---|
| 1 Sharpe diff vs SPY > 0 | ❌ −0.343 (bootstrap p 0.80; 95% interval −1.17 … +0.41) |
| 2 return > 90th pct of random timing | ❌ 20.0% vs 29.8% (Q-004 at the 72nd percentile) |
| 3 return > SPY/T-bill mix at same exposure | ✅ 20.0% vs 14.7% |
| 4 holds at 5 bps | ❌ Sharpe 0.278 vs 0.692 |
| 5 QQQ Sharpe diff > 0 | ❌ −0.727 |
| 6 better in ≥ 2 of 3 two-year blocks | ❌ 1 of 3 (2015-16 only) |

## What it says
- **The train edge did not carry over.**
  - Q-004 beat SPY's Sharpe by +0.21 on 1999-2014 and lost by −0.34 on 2015-2020.
  - On a risk-adjusted basis it was worse than holding SPY with 89% in T-bills (Sharpe 0.689).
- **Its timing was ordinary.** Shifting its own trades to random dates gave a median of +11.4%, and Q-004's
  +20.0% sits at the 72nd percentile. The one gate it passed (beating the same-exposure mix) is about the
  same as being a little better than the median random timing.
- **Results are concentrated.**
  - The win rate was 69%, but the best 5 of 48 trades carry 95% of the summed trade log-return.
  - The largest losses came in the fast sell-offs (2020-02-25 entry, −4.5%) that the rule is designed to buy.
  - 2018 lost 5.0%, against −4.6% for SPY, at 16% exposure.
- **Costs matter at this turnover** (16× a year): 5 bps gives a Sharpe of 0.278, and 10 bps gives 0.158.

## Status
- **Q-004 is closed.** No variation, threshold or other window is tried. The ledger keeps R-0005 (train) and
  R-0008 (E2) unchanged.
- **The locked period 2021-2026 was not read.**
- **2015-2020 has now scored one rule (Q-004).** Any future first judgment there must disclose that the SPY
  buy-and-hold path for the window is known.
- Next ideas: [`NEXT_HYPOTHESES.md`](NEXT_HYPOTHESES.md).
