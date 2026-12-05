# Intraday research rules (round I1)

Frozen when committed, before any intraday data is downloaded or looked at. Revised before commit after
the skeptic review (verdict WEAK): loader overlap, early closes, sweep and IFVG definitions, clock-time
slots, a test against cost, a 2.0 bps hurdle, a crash-robustness gate, and smoke tests limited to counts. Same discipline as rounds
crypto and E1. Changing a rule needs a commit that says so *before* the run it affects.

## Question
Do the setups popular in ICT-style trading (fair value gaps, inversion fair value gaps, liquidity sweeps),
defined exactly, predict the next 30 minutes of S&P 500 / Nasdaq 100 futures better than the same time of
day at random, by more than trading costs?

This round is a **measurement study, not a strategy test**. A setup that passes earns a pre-registered
strategy in round I2 (entries, stops, targets, prop-firm limits). A setup that fails is not turned into a
strategy.

## Data
- 1-minute bars of **SPY** (stand-in for ES) and **QQQ** (stand-in for NQ) from Alpaca: consolidated tape
  (`feed=sip`), split- and dividend-adjusted, 2016-01-04 → 2026-11-30. Free with an Alpaca paper account.
- **Stand-in, not futures.** SPY/QQQ track ES/NQ closely in the regular session (09:30-16:00 ET) but have
  no meaningful overnight session. This round therefore uses **regular-session bars only**, and no
  setup uses overnight or Asia/London levels. A result would have to be confirmed on real ES/NQ data
  before any money (including a prop-firm evaluation fee) is spent.
- `data/manifest.json` records a SHA-256 for each yearly file. Every run checks it and logs it. Alpaca
  re-adjusts history after each dividend, so a later re-fetch will not match: the stored files are canonical.
- Regular session = bars starting 09:30-15:59, or 09:30-12:59 on the NYSE 13:00 early-close days listed in
  `iq/data.py` (later bars on those days are thin after-hours prints).
- **Data-quality checks** (bar counts, gaps, a price-scale check against the daily SPY/QQQ data in
  `../equities`) may look at every split. They must not compute anything about the setups.

## Splits (`splits.json`)
| split | dates | use |
|---|---|---|
| train | 2016-01-04 → 2021-12-31 | the I1 study |
| validation | 2022-01-01 → 2023-12-31 | only for an I2 strategy built from a setup that passed I1 |
| test | 2024-01-01 → 2026-11-30 | **locked**: once per strategy, only after passing validation |

`iq.study` loads data only up to the end of train; it has no option to do otherwise.

## Setups (exact definitions in `iq/setups.py`, which is part of this pre-registration)
All on 5-minute regular-session bars built from 1-minute bars. An event is known at the close of the
bar that completes it, and the response is measured from that close by clock time (5-minute slots
from 09:30; a missing bar is a gap in time, not a shift).
- **FVG (retest).** Three-bar gap: bullish when `low[i] > high[i-2]`, bearish mirror. Gap at least
  0.05% of price. Event = the first later bar the same day that trades into the gap, unless that bar
  closes beyond the far side (then the gap is invalidated and can become an IFVG). Direction = the gap's.
- **IFVG.** A gap that a bar closes beyond becomes a zone of the opposite direction. Event = the first
  later bar the same day that trades back into it, unless that bar closes beyond the zone's far side.
  Direction = opposite to the gap.
- **Liquidity sweep.** Levels: prior session high/low, and the opening range (09:30-09:59) high/low from
  10:00. A prior-session level is dropped for the day if the session opens beyond it. Event = the first
  bar that trades through a level, provided it opened on the level's original side and closes back
  there (a low swept → long, a high swept → short). That first bar ends the level for the day either way.
- Last event bar starts 14:55 (known 15:00), so the response fits in the session. Nothing spans two sessions.
- One event per bar, setup and direction: a bar that retests two gaps or sweeps two levels counts once.

These are one reasonable reading of each idea, fixed now. Traders define them in many ways; testing
many versions until one works is exactly what this round avoids. **No variations in I1.**

## Measurement and gates (`iq/study.py`)
- Response = signed return from the event bar's close to the close 6 bars (30 min) later. 60 min is
  reported, not gated.
- **Edge** = response minus the average 30-minute return from the same 5-minute time-of-day slot over
  train, signed in the event's direction (time of day and market drift are removed).
- p-value: one-sided bootstrap, resampling **whole days** (5,000 draws), of mean edge > the cost hurdle
  (the test is against cost, not against zero; p against zero is reported too).
- Cost hurdle **2.0 bps**: one ES round trip at 2016-2021 prices (about 2 ticks plus commission).
  Stress at 3 and 5 bps is reported (micro contracts' commissions, worse fills in fast markets).
- A setup **passes** when all hold, on SPY at 30 minutes:
  1. Holm-adjusted p (edge > 2.0 bps) < 0.05 across the 3 setups.
  2. Mean edge > 2.0 bps.
  3. Same setup on QQQ: mean edge > 0.
  4. Mean edge > 0 without the COVID crash (2020-02-20 → 2020-04-30).
- Also reported: day-weighted mean edge, and the share of the total edge from the top 5% of days.
- Before a passing setup becomes an I2 strategy, a report-only control checks it is not just generic
  short-term reversal or momentum: the same clock slots, signed against the prior 30-minute return.

## Runs and logging
- The study is meant to run **once**. Every run goes in `data/study_ledger.csv` and `notes/`. Nothing is
  deleted. Smoke tests (`--allow-dirty`) only count events in January 2016 and compute no statistics.
- Changing a definition, threshold or gate after a run is a new round, not a re-run.
- No charts or statistics of the setups on any split before the study runs.

## Stop rule
If no setup passes, write a conclusion and stop, as rounds crypto and E1 did.

## Live
No real money, and no prop-firm evaluation, before a strategy has passed the locked test **on real
ES/NQ data** and at least 3 months of paper trading.
