# Conclusion, round E1: no edge found

Written 2026-12-03 under the stop rule in [`RULES.md`](RULES.md). Hypotheses tested: 6. Passed train: 0.
Validation runs: 0. Locked-test runs: 0.

**Verdict.** Round E1 has used all six hypothesis slots, and none passed train. **No simple, long-only,
daily rule beat holding SPY on a risk-adjusted basis, after costs, on 1999-2014.** Following the stop
rule, the round ends here. No strategy goes to validation, the locked test, or paper trading.

## What was tested (train, 1999-03-10 → 2014-12-31, SPY, 2 bps per side)
| Trial | Hypothesis | Mechanism | Exposure | Sharpe | Sharpe diff | Boot p | Max DD | Result |
|---|---|---|---|---|---|---|---|---|
| R-0001 | B-SPY buy-and-hold | baseline | 100% | 0.238 | | | −55.2% | baseline |
| R-0002 | Q-001 Trend, SMA 200 | time-series momentum | 64% | 0.298 | +0.060 | 0.42 | −24.2% | ❌ |
| R-0003 | Q-002 Volatility target | volatility clustering | 82% | 0.265 | +0.027 | 0.42 | −42.6% | ❌ |
| R-0004 | Q-003 Turn of month | pay-day / pension flows | 19% | 0.281 | +0.043 | 0.44 | −21.8% | ❌ |
| R-0005 | Q-004 RSI(2) pullback in uptrend | short-term overreaction | 9% | 0.448 | +0.210 | 0.20 | −14.9% | ❌ (gate 3 only) |
| R-0006 | Q-005 Variance risk premium sign | insurance premium | 84% | 0.268 | +0.030 | 0.41 | −46.8% | ❌ |
| R-0007 | Q-006 Option-expiration week | dealer hedge unwinding | 23% | 0.223 | −0.016 | 0.52 | −18.4% | ❌ |

Gate 1 needs a Sharpe gain of at least +0.10; gate 3 needs a bootstrap p below 0.10. Each row has its
note in `notes/`, and every number is in `data/trial_ledger.csv`. R-0002..R-0006 ran under rules E1.0
and R-0007 under E1.1 (see the amendment in RULES.md); no trial was re-run after the amendment.

## Trial count
- 6 experiment trials, one per hypothesis, all variation 0. No extra variations were run, and nothing was optimised.
- No validation or locked-test runs. **The 2015-2026 data has never been used to judge a strategy**, so
  it is still clean for a future, newly pre-registered idea.
- Two disclosed process slips, neither of which changed a result: a smoke test of the E1.1 runner on
  Q-001 (recorded in RULES.md), and the calendar fix in 8025924 that changes Q-003's past weights
  slightly (R-0004 not re-run).

## What the results say
1. **Five of six rules had a positive Sharpe gain, and all five gains were small** (+0.03 to +0.06, bootstrap
   p around 0.4). Gains that size are what you expect from luck with this much noise: 16 years of daily data
   can't tell a +0.05 edge from zero.
2. **Most of the lower drawdowns came from holding less, not from timing.** Q-003, Q-004 and Q-006 cut the
   worst drawdown from −55% to −15..−22%, but holding SPY at the same average exposure, with the rest in
   T-bills, did even better (−5% to −14%; the "same exposure" column in each note). A fixed SPY/T-bill
   mix gets that benefit without any signal. **Q-001 (trend) is the exception:** −24% against −39% at the
   same exposure. That is the one sign of useful timing in the
   round, but its Sharpe gain (+0.06, p 0.42) was far too small to count as evidence.
3. **Q-004 was the only near miss.** It gained +0.21 Sharpe, held up at 5 bps and on QQQ (+0.21), and
   was better in 3 of 5 sub-periods. It failed on the bootstrap (p 0.20). It is in the market only 9% of
   the time, with about 99 trades in 16 years, so a few good trades carry the result. It was never tested
   against random timing, which the E1.1 rules added afterwards. It is also among the most-published
   retail rules (Connors-style RSI(2)), back-tested on this exact period many times. Treat it as
   unproven, not as a found edge.
4. **The deflated Sharpe ratio fell as trials were added** (0.88 after one trial, 0.68 after six).
   Searching more on the same data makes any eventual winner less believable.

## What this does NOT show
- That SPY can't be timed at all. Not tested: leverage, shorting, intraday data, options, futures, other
  asset classes or cross-asset signals (bonds, credit, breadth), and multi-signal models. Each of those adds
  complexity and new chances to overfit.
- That these mechanisms never work. Only that simple, pre-registered, long-only versions on one ETF did
  not clear a fair bar on this sample.
- Anything about 2015-2026. That data is unread on purpose.

## Taken together with the crypto round
Two rounds and 11 pre-registered hypotheses produced zero survivors. Both times, the strongest-looking
results came from holding less of the asset, which a fixed allocation does for free. The pipeline worked
as designed: it stopped each idea before validation, so no money was risked on an untested signal.

## Where this leaves the project
- **Practical takeaway.** For "a little profit with smaller drawdowns", the result that held up is plain
  allocation: hold SPY (or a fixed SPY/T-bill mix sized to the drawdown you can tolerate), with low costs.
  No timing rule tested here beat that.
- **Pipeline.** `eq/` is reusable: hash-checked data, next-open execution, lookahead check, random-timing and
  bootstrap gates, a ledger, and locked splits.
- **If a round E2 is ever started,** it needs a new `RULES.md` committed before any run, and a reason to expect
  something different from E1, not more of the same search. One honest option is to pre-register Q-004
  unchanged and judge it only on data it has never seen (2015-2020), accepting that its idea came from
  1999-2014. Whether to do that is a decision for the user, not part of E1.

**Round E1 is closed. No paper trading starts, because nothing passed.**
