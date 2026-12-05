# H-001 diagnostic: where the gap to exposure-matched BTC comes from (train, descriptive)

**Decision: Save the slot.** Nothing here points to a mechanism distinct from E-001 to E-009, so hypothesis 10
stays unspent and the ledger's hypothesis count is unchanged (9 of 10). No strategy was run and no ledger row
was added. This note is descriptive and exploratory.

Reference: E-009 at commit `32cb732`, still rejected. Its note now states 289 shared trades and release
contributions of 2 positive, 4 negative and 29 zero.

## Reproduce
```bash
cd ~/Documents/trading-research/trading-bot && .venv-ft/bin/python -I scripts/h001_diagnostic.py
```
- **Outputs:** `data/diagnostics/H001_monthly_gap.csv`, `H001_pair_pnl.csv`, `H001_diagnostic.json` (inputs,
  hashes, reconciliation) and `H001_evidence.png`.
- **What it reads:** the ledgered result files of E-001R (0.15% per side) and E-001H (0.25%), which were produced by
  `scripts/bt.py --kind experiment --id E-001R|E-001H --strategy H001_DonchianTrend --split train
  --max-open-trades 18 [--fee 0.0025]` on Freqtrade 2026.10, macOS arm64, Python 3.12.16. It runs no new backtest.
- **Train guard:** every timestamp it reads (trades, wallet, BTC benchmark) must fall inside train from
  `splits.json`, or it stops. Validation and the locked test are untouched.

| Input | SHA-256 (first 16) |
|---|---|
| E-001R bundle `backtest-result-2026-12-05_07-45-50.zip` | `64a2ed0297eaf105` |
| E-001H bundle, 18 × OKX 4h candle files | in `H001_diagnostic.json` |
| BTC/USDT 1h (benchmark) | `c9c795f238637759` |

## Reconciliation
| Check | E-001R (0.15%) | E-001H (0.25%) |
|---|---|---|
| Trades / net return / wallet max DD | 302 / +20.30% / 39.03%, matches ledger | 302 / +16.55% / 39.71%, matches ledger |
| Average exposure / BTC matched | 32.85% / +21.53%, matches ledger and `exposure.py` | 32.86% / +21.54%, matches |
| Σ trade P&L = final balance − start | 2,030.10 = 2,030.10 | 1,655.05 = 1,655.05 |
| Train candles per pair | 6,576 of 6,576 (no gaps) | same data |
| Σ monthly gap = terminal gap (mark basis) | −1.1263 pp = −1.1263 pp (error 0) | −4.8171 pp = −4.8171 pp |

- **Mark basis vs realized.** The daily series uses Freqtrade's wallet marks, so its end value is +20.41%, against
  +20.30% realized. That is 10.74 USDT (0.107 pp) higher. Of that, 6.09 USDT is the exit fee on the 5 positions
  force-closed at the end. Their exit price equals the mark: the open of the 2024-11-10 00:00 candle, at the train
  boundary, as in E-001. The other 4.65 USDT (0.047 pp) sits in Freqtrade's wallet export, whose final USDT
  balance is higher than the trade list implies. I could not attribute it and treat it as immaterial. On a realized
  basis the gap is −1.23 pp at 0.15% and −4.99 pp at 0.25%.
- **Benchmark (`scripts/exposure.py`).** BTC plus cash with a constant BTC fraction equal to the run's average
  exposure, rebalanced daily on UTC daily closes of OKX 1h data, with no fees (the repo convention). It starts at the
  BTC 1h open at the backtest start (2021-11-30 04:00 UTC) and ends at the close of the 1h candle opening
  2024-11-10 00:00. That end is one hour past the train boundary and is the convention in the ledger number.
  Both equity curves start from 1.0 at the same instant and are compared on the same 1,077 UTC days.
- **Gap definition.** Daily gap contribution = Δ(H-001 equity / start) − Δ(matched BTC / start), summed by
  UTC calendar month. It sums exactly to the terminal gap.

## What the decomposition shows (0.15%; 0.25% in brackets)
- **Calendar.** 20 of 37 months are negative [21]. By year: 2021 +1.9, 2022 −9.1, 2023 +30.0, 2024 −23.9 pp.
  - Worst months: 2024-01 −13.99 [−13.87], 2024-10 −12.84 [−12.82], 2024-08 −12.23 [−11.97].
  - Best months: 2024-03 +23.76, 2023-12 +23.53, 2024-02 +16.10 [2023-12 +22.99, 2024-03 +22.93, 2024-02 +15.47].
  - **Concentration check on observed contributions:** without the worst month the summed gap is
    +12.86 pp [+9.05].
  - The gap is not one bad month. It is a run of large, opposite-signed months that nearly cancel: Nov 2023 to
    Mar 2024 is +61.8 pp, and Apr to Oct 2024 is −51.4 pp.
  - The monthly gap tracks H-001's own monthly move (correlation 0.91) far more than BTC's (0.25). The gap is
    mostly the alt basket's higher beta in an alt rally and its giveback afterwards, not timing.
- **Assets (completed trades, separate from the gap decomposition).**
  - 8 of 18 pairs lose money. SOL +1,359, NEAR +882 and DOGE +671 USDT are 143.5% of net P&L. ATOM −598,
    LTC −482 and AXS −393 are the largest losers.
  - The top 5 trades are 220% of net P&L. Without them the other 297 trades lose −2,443 USDT [−2,715].
    Those five are SOL from 2023-09, SHIB and THETA from 2024-02, AVAX from 2023-10, and DOGE from 2024-09,
    the last of these force-closed at the end.
  - All top trades sit in complete candle data with no gaps.
- **Costs.** +0.10% per side costs 3.75 pp of return (302 round trips). It turns a −1.23 pp realized gap into
  −4.99 pp, and the without-worst-month figure drops from +12.86 to +9.05 pp. H-001's position relative to
  BTC is cost-fragile at about 0.38 pp per 0.01% per side.

All segment rankings are exploratory. Every inspected month and pair is kept in the exported tables. No segment
was removed, re-weighted or re-simulated.

## Why "Save the slot"
- **Trend timing:** the observed pattern (an alt-heavy trend book winning big in the late-2023 alt rally, giving
  it back in 2024, and relying on a handful of right-tail trades) is the profile E-001 already documented. Any rule
  built from it is a variation on H-001's own mechanism (time-series trend), not a new one.
- **Pair choice:** restricting to the winning coins, or excluding the losers, would be selection on observed
  train P&L. That is excluded by the task and by the vault rules.
- **Cross-sectional or regime filters:** a rule choosing alts vs BTC overlaps H-002 (cross-sectional momentum,
  failed). A regime filter keyed to the 2024 giveback would be fitted to the months shown above.
- **Event timing:** blackouts around scheduled releases were E-009 (rejected). The months above do not line up
  with a different scheduled-event mechanism.
- **Funding-based ideas** (parked H-005 and H-006) are distinct, but the funding data does not cover the locked
  test, so they cannot get an out-of-sample run. That is a poor use of the last slot.
- **What would justify a candidate:** evidence from outside this train sample, such as published out-of-sample
  work or another universe or period, for a mechanism that is not trend timing, cross-sectional momentum,
  calendar timing or event blackouts, and that has point-in-time data covering validation and test. Until then,
  the clean locked test and the last trial are worth more unspent.

## Limitations
- **Benchmark end:** the matched-BTC benchmark's final price is one hour past the train boundary (the existing
  `exposure.py` convention). Its effect on the 3-year return is negligible but non-zero.
- **Wallet export:** the 4.65 USDT residual in Freqtrade's wallet export is unexplained.
- **Download fidelity:** candles were re-downloaded from OKX on 2026-12-04. Their equality with the original 2026-11
  download is shown only indirectly, because E-001 reproduces exactly.
- **5m detail:** E-001 originally used `--timeframe-detail 5m`, and E-001R/E-001H ran without it. Every metric
  matched, as expected with no stoploss or ROI.
