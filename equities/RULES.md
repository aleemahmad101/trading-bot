# Equities research rules (round E1)

Frozen 2026-12-02, before any equity backtest ran. Carries over the crypto project's discipline.
Changing a rule needs a commit that says so *before* the run it affects.

## Question
Can a simple, long-only, daily rule on SPY (checked on QQQ) beat holding SPY on a
risk-adjusted basis after costs? Realistic target: similar return with smaller drawdowns,
not beating the index outright.

## Data
- Daily OHLC from Yahoo (`yfinance`, dividend-adjusted), SPY and QQQ, 1999-03-10 → 2026-11-30.
- Uninvested cash earns the 13-week T-bill rate (`^IRX`). Same for every benchmark.
- `data/manifest.json` records a SHA-256 for each file. Every run checks it and logs it.

## Splits (`splits.json`)
| split | dates | use |
|---|---|---|
| train | 1999-03-10 → 2014-12-31 | every first test |
| validation | 2015-01-01 → 2020-12-31 | only after passing train |
| test | 2021-01-01 → 2026-11-30 | **locked**: once per strategy, only after passing validation |

A strategy only ever sees data up to the end of the split being tested.

## Execution model (no lookahead)
- The rule computes a target weight `w` (0 to 1) from data up to and including day *t*'s close.
- The trade happens at the **open of day t+1**. Nothing trades at a close it has just seen.
- Cost: **2 bps per side** on the weight traded (zero commission + spread/slippage).
  Stress test at **5 bps**.
- No leverage, no shorting.
- Every run re-computes the rule on 5 truncated copies of the data. If any past weight
  changes, the rule is peeking at the future and the run is refused.

## Pre-registration
- Each hypothesis is a note (`hypotheses/QNNN_*.md`) plus code (`hypotheses/QNNN_*.py`),
  both committed before the first run. The runner refuses a dirty tree.
- The note states the mechanism (why it should work), the exact rule, and at most 5
  variations, all fixed in advance. No optimising, no new variations after seeing results.
- Variation 0 is run first. Others only if the note says why in advance.

## Pass gates
**Train (SPY), all must hold:**
1. Sharpe beats SPY buy-and-hold by ≥ 0.10.
2. Total return ≥ SPY held at the same average exposure (rest in T-bills).
3. Block-bootstrap p-value (20-day blocks, one-sided, Sharpe difference > 0) < 0.10.
4. Sharpe difference > 0 in at least 3 of 5 equal sub-periods.
5. Gates 1 and 2 still hold at 5 bps costs.
6. Same rule on QQQ: Sharpe difference > 0.
7. At least 10 entries.

**Validation (SPY):** Sharpe difference > 0, return ≥ exposure-matched, and gate 6 on QQQ.

**Test (once):** report as is. A failure ends the strategy. No re-runs.

Every run also reports the **deflated Sharpe ratio**, which corrects for how many trials
have been run in total (from the ledger).

## Logging
Every run, including failures and refused runs, goes in `data/trial_ledger.csv` with a note
in `notes/`. Nothing is deleted.

## Stop rule
Round E1 is at most 6 hypotheses. If none passes validation, write a conclusion and stop,
just as the crypto round did.

## Live
No real money. A strategy that passes the locked test goes to **Alpaca paper trading for
at least 3 months**, compared week by week with what the backtest predicts.
