# E-009 result: H-015 CPI-release entry blackout on H-001 (train)

Pre-registration: [`H-015_cpi_entry_blackout.md`](H-015_cpi_entry_blackout.md), commit `e3b1ee3`. That came
before any code that joins events to returns; the study code is in `08411ab`, with a placebo-folder fix in
`8a2a865`. Machine output: `data/event_studies/E-009.json`, `E-009_placebo.csv`, `E-009_attribution.csv`,
`E-009_timeline.png`.

## Verdict: **REJECT**
Blocking new entries in [R − 4h, R + 24h) around 35 CPI releases raised H-001's train return from
+20.30% to +22.42%. It also pushed the filtered strategy just past the benchmark. But the improvement rests
on **13 blocked trades in 6 of 35 windows, and essentially on one release (2022-02-10)**. The pre-registered
clustered uncertainty check and the drop-the-largest-release check both fail. Per the stop rule, no other
window, release type or variation is tried, the study does not go to validation, and the locked test stays
closed.

## Results (train 2021-11-30 04:00 → 2024-11-10 UTC, 18 OKX spot pairs, 4h)
| | H-001 original (E-001R) | H-015 filtered (E-009) | Original @0.25% (E-001H) | Filtered @0.25% (E-009H) |
|---|---|---|---|---|
| Net return | +20.30% | **+22.42%** | +16.55% | +18.66% |
| Wallet max drawdown | 39.03% | 39.39% | 39.71% | 39.95% |
| Wallet Sharpe (daily) | 0.356 | 0.374 | 0.324 | 0.343 |
| Trades | 302 | 298 | 302 | 298 |
| Time in market / avg exposure | 84.90% / 32.85% | 84.63% / 32.61% | 84.90% / 32.86% | 84.63% / 32.62% |
| BTC hold at same exposure | +21.53% | +21.40% | +21.54% | +21.41% |
| Excess vs exposure-matched BTC | −1.23 pp | **+1.02 pp** | −4.99 pp | −2.75 pp |

- **Δ vs H-001:** +2.12 pp at 0.15% per side, +2.11 pp at 0.25%.
- **Exposure removed by the filter:** 0.24 pp of average exposure, 0.27 pp of time in market.
- **Placebo blackouts:** 300 sets, same weekday and 08:30 New York time, ±1–3 weeks, no overlap with real
  windows. Mean Δ −0.84 pp, 5th–95th percentile −4.35 to +1.91 pp. The real Δ ranks with **p = 0.043**
  (one-sided).
- **Clustered by release** (trades matched by pair and entry time; 13 blocked originals and 9 later
  replacements, all attributed to a window with none unexplained):

| Release (UTC) | Blocked trades | Their P&L | Replacements | Their P&L | c_r |
|---|---|---|---|---|---|
| 2022-02-10 13:30 | 3 (TRX, THETA, BCH) | −265.75 | 0 | 0 | **+265.75** |
| 2022-12-13 13:30 | 2 | −47.72 | 1 | −29.57 | +18.15 |
| 2023-01-12 13:30 | 1 | +45.79 | 1 | +29.87 | −15.92 |
| 2023-03-14 12:30 | 2 | +49.71 | 2 | +28.85 | −20.86 |
| 2024-02-13 13:30 | 2 | +472.14 | 2 | +427.18 | −44.97 |
| 2024-05-15 12:30 | 3 | −155.48 | 3 | −251.66 | −96.18 |
| other 29 releases | 0 | | 0 | | 0 |

- Σc_r = +105.97 USDT (+1.06 pp). Bootstrap over releases (10,000 draws): **95% CI −337.71 to
  +760.47 USDT**, P(Σ ≤ 0) = 0.42. **Without 2022-02-10, Σc_r = −159.78 USDT.**
- The residual +1.06 pp (Δ − Σc_r) is compounding: different stake sizes on the 289 trades both runs share (298 filtered trades minus 9 replacements).
  Half the headline improvement is therefore a sizing side effect of the trades that changed, not the
  outcome of those trades.

## Gate
| # | Criterion | Result |
|---|---|---|
| 1 | Δ > 0 and placebo p ≤ 0.05 | ✅ +2.12 pp, p = 0.043 |
| 2 | Clustered 95% CI of Σc_r above 0 | ❌ −337.71 … +760.47 USDT |
| 3 | Survives dropping the largest release | ❌ −159.78 USDT without 2022-02-10 |
| 4 | Higher cost: Δ > 0 and filtered profitable | ✅ +2.11 pp, +18.66% |
| 5 | ≥150 trades, profitable, Sharpe > 0.367, return > exposure-matched BTC | ✅ 298 trades, +22.42%, 0.374, +22.42% vs +21.40% |

Gate 5 passes, but by thin margins (Sharpe +0.007, +1.02 pp over BTC). At 0.25% per side the filtered
strategy is 2.75 pp *below* exposure-matched BTC.

## How to read this
- The placebo test is passed, but it asks only whether *this set of 35 dates* happened to remove worse trades
  than random comparable dates did. With effects in just 6 windows, that comes down to which few dates catch
  a breakout. One date contributed more than the whole net effect. That is the pattern the clustered and
  leave-one-out checks were pre-registered to catch.
- The mechanism is not supported in a direction-consistent way: release contributions are 2 positive, 4 negative and 29 zero.
  H-001's 20-day breakouts rarely trigger in a CPI window (13 of 302 entries, 4.3%, similar to the 3.8% of
  time the windows cover). So CPI timing is not where H-001's losses come from.
- The train split was exploratory (H-001 was chosen after seeing train), which is one more reason the
  marginal benchmark pass carries little weight.

## Checks run
| Command | Outcome |
|---|---|
| `.venv-ft/bin/python -I scripts/bt.py --kind experiment --id E-001R … --strategy H001_DonchianTrend --split train --max-open-trades 18` | reproduced E-001 exactly (302 trades, +20.30%, DD 39.03%, Sharpe 0.356, exposure 32.85%, BTC-matched +21.53%) |
| `.venv-ft/bin/python -m pytest -q tests` | 16 passed (calendar chain, DST, window edges, exclusions, placebo matching, entry-only masking) |
| `freqtrade lookahead-analysis -s H015_CPIBlackout --timerange 20211110-20241110 …` | no bias (30 signals) |
| `.venv-ft/bin/python -I scripts/cpi_study.py prepare` | 35 usable windows, 1 excluded (2021-11-10, warm-up), 300 placebo sets |
| `TRADING_VAULT=../trading-research-vault .venv-ft/bin/python -I scripts/cpi_study.py run --workers 4` | E-009, E-009H, E-001H via `bt.py`, 300 placebo backtests, analysis, ledger row E-009S |

**Data coverage.**
- **CPI calendar:** 36 BLS CPI releases in train, with times verified from each release's embargo line. Every
  date was announced in the previous release and kept, so there were no schedule changes.
- **Candles:** OKX 4h for all 18 pairs, 6,576 of 6,576 candles in train (no gaps). BTC 1h for the
  benchmark.
- **Excluded release:** 1 (falls in the 121-candle warm-up).
- **Runtime:** macOS arm64, Python 3.12.16, Freqtrade 2026.10 in `.venv-ft`.

**Trial count.** This is hypothesis 9 of the 10-hypothesis train cap. Spent: 1 study (3 ledgered backtests
plus 300 placebos in one ledger row). No variations. Validation 0, locked test 0.
