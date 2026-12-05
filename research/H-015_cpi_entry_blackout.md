---
type: hypothesis
id: H-015
title: CPI-Release Entry Blackout on H-001
status: pre-registered
pre_registered_at: 2026-12-05 (this file's commit is the timestamp)
baseline: H-001 Donchian Trend Across Pairs (frozen, E-001)
market_access: spot-long-only
oos_test: available
train_informed: true
trial_number: 9 of the 10-hypothesis train cap
max_variations: 0
---

# H-015: CPI-release entry blackout on H-001

**Question.** Does blocking *new* H-001 entries in one fixed window around each US CPI release improve
H-001 after costs, beyond what a same-sized blackout at random comparable times does, and does the
filtered strategy then pass the project's train bar, including the exposure-matched BTC benchmark?

**Why H-001.** Of the five portfolio backtests, it came closest to the exposure-matched BTC benchmark
(+20.30% vs +21.53%). That choice was made *after* seeing train results, so the train split is
**exploratory** for this study (`train_informed: true`). Passing train would only earn an unchanged
validation run. Nothing here is evidence of a working strategy.

## Economic mechanism (stated before any join of events to returns)
- US CPI (BLS, 08:30 ET) was the scheduled release that moved rate expectations most in 2022–2024, and
  crypto traded as a high-beta rate asset then. At the release, prices jump on a single public information
  shock, often followed by liquidation cascades and partial reversal within hours.
- H-001 is meant to catch slow diffusion of information (under-reaction, then trend-chasing). A 20-day
  breakout that first triggers in the hours around CPI is more likely to be the release jump itself, which is
  public at once and has no slow-diffusion tail. That is a false-breakout risk. An entry just *before* the
  release carries event gap risk with no expected compensation.
- **Prediction:** entries blocked by the window have below-average outcomes, so blocking them raises net
  return. **Counter-view:** if CPI jumps start real trends, blocking only delays entry and costs money. The
  study is built to tell these apart.

## Event input
- **Release type:** US Consumer Price Index news release, Bureau of Labor Statistics. One type only.
- **Source:** BLS archived news releases (`https://www.bls.gov/news.release/archives/cpi_MMDDYYYY.htm`),
  index `https://www.bls.gov/bls/news-release/cpi.htm`. Recorded in `data/events/cpi_releases.csv` with source
  URLs. Manifest: `data/events/SOURCES.md`.
- **Timestamp:** 08:30 America/New_York, read from each release's embargo line, converted to UTC with the
  IANA zone (EDT → 12:30Z, EST → 13:30Z).
- **Known in advance:** every release prints the date of the next one ("scheduled to be released on…"),
  4–5 weeks ahead, and BLS publishes the year's schedule in advance. Every window opens 4h before a release
  whose date was announced at least 4 weeks earlier, so no simulated decision uses information it would not have had.
  The tests check that each announced date equals the actual next release date, so there were no
  reschedules in this period.
- **First study uses release timing only.** No CPI values, surprises or consensus.

## Exact rule
Everything in H-001 is unchanged: 4h candles, 18 dev pairs, entry `close > max(high, previous 120)`, exit
`close < min(low, previous 60)`, fill at next candle open, no stoploss/ROI, `max_open_trades = 18`,
`stake_amount = unlimited`, the same pair order, `--fee 0.0015`.

**Added:** a new entry is not taken when its **decision time** falls in the window
**[R − 4h, R + 24h)** around a CPI release time R (UTC). Decision time = close of the signal candle =
open of the fill candle (Freqtrade `date + 4h`). Open positions are untouched, and exits follow H-001.
A blocked signal is not queued. If the breakout still holds on a later candle outside the window, H-001's
own rule enters then.

With 4h candles the window blocks exactly 7 decision times per release (12:00Z on the release day through
12:00Z the next day), in both EDT and EST. The window is fixed. No other widths or release types are tried.

## Usable windows and exclusions
- A window is usable if the release time is verified, the date was announced in advance, and all 18 pairs
  have complete 4h candles from 8h before R to 24h after R. It must also fall inside the backtest's tradable
  range (after the 121-candle warm-up: 2021-11-30 04:00Z → 2024-11-10). Unusable windows are excluded
  and counted. They are not applied.
- **Minimum:** 30 distinct usable releases, otherwise the verdict is **insufficient data**.

## Three versions on identical data (train only, 2021-11-10 → 2024-11-10)
1. **Original:** H-001 (E-001 reproduced as E-001R, identical metrics).
2. **Filtered:** H-015 with the real CPI windows.
3. **Placebo:** H-015 with placebo windows. For each usable real release R, a placebo time is drawn from
   R + 7k days, k ∈ {−3, −2, −1, +1, +2, +3}, at 08:30 New York time on that date (same weekday, same local
   clock time, DST recomputed). Candidates are rejected if their window overlaps any real window, another
   placebo window in the set, or the tradable range edge. **300 placebo sets**, seed 20261204.

Original and filtered run through `scripts/bt.py` (ledgered). Placebo runs call Freqtrade with the same
arguments from `scripts/cpi_study.py` and are summarised in one ledger row.

## Primary metric and inference
- **Primary metric:** Δ = filtered total net return − original total net return (percentage points), at
  0.15% per side.
- **Placebo test:** p = (1 + #{placebo Δ ≥ real Δ}) / (300 + 1).
- **Clustered uncertainty:** trades are matched across the two runs by (pair, entry time). Unmatched
  trades are the blocked originals and their delayed replacements on the same pair. Each is attributed to its
  release window, giving a contribution c_r (USDT) per release. Simultaneous signals across pairs share
  one release, so they form one cluster. A bootstrap over releases (10,000 draws, with replacement, windows
  with c_r = 0 included) gives a 95% CI for Σc_r. The residual Δ − Σc_r comes from compounding and sizing,
  and is reported.
- **Single-date dependence:** largest c_r and Σc_r without it.

## Costs
0.15% per side (0.10% taker + 0.05% slippage), the project standard. **Higher-cost check, fixed now:**
0.25% per side for original and filtered.

## Gate (all must hold to advance to validation; otherwise reject)
1. Δ > 0 and placebo p ≤ 0.05.
2. Lower end of the clustered 95% CI of Σc_r > 0.
3. Σc_r − max_r c_r > 0, so the result survives dropping the single largest release.
4. At 0.25% per side, Δ > 0 and the filtered strategy is still profitable.
5. The filtered strategy passes H-001's own train criteria: ≥150 trades, profitable after costs, wallet
   Sharpe > BTC hold (0.367), and total return > BTC hold at the filtered run's own average exposure.

If 1–4 pass but 5 fails, the outcome is recorded as **"filter improves H-001 but fails the benchmark" →
reject**.

## Stop criteria
- One hypothesis, one window, one release type, **zero variations**. A failed gate ends the study. No other
  windows, releases or pairs are tried on train.
- Validation runs only if the gate passes, unchanged. **The locked test stays closed in this task.**
- Bias check before trusting results: Freqtrade `lookahead-analysis` on the filtered strategy.

## Also reported (not pass/fail)
Net return, wallet max drawdown, exposure-matched BTC return, trade count, time in market, average
exposure, exposure removed by the filter, number of blocked entry signals, and a UTC timeline chart of price,
release times, original entries and blocked entries.
