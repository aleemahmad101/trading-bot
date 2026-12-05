# Conclusion, round I1: no tradable edge in FVG, IFVG or liquidity sweeps

Written 2026-12-03 under the stop rule in [`RULES.md`](RULES.md). Study runs: 1 (S-0001). Setups tested: 3.
Passed: 0. Validation and locked-test runs: 0.

**Verdict.** Defined exactly and traded mechanically, none of the three ICT-style setups predicted the next
30 minutes of SPY (stand-in for ES) by more than trading costs on 2016-2021. One of them, the FVG retest,
has a small edge that is very unlikely to be luck, but it is smaller than what a round trip costs. Following
the stop rule, the round ends here. Nothing goes to an I2 strategy, validation, paper trading or a prop-firm
evaluation.

## Results (train, 2016-01-04 → 2021-12-31, regular session, 5-minute bars)
Edge = the move after the setup, in the setup's direction, minus what the same time of day does on average.
Cost hurdle 2.0 bps (one ES round trip). Full table: [`notes/S-0001.md`](notes/S-0001.md).

| Setup | SPY events | SPY edge 30 min | p (edge > 0) | p (edge > cost) | QQQ edge 30 min | SPY edge 60 min* | Result |
|---|---|---|---|---|---|---|---|
| FVG retest | 3,886 | +1.53 bps | 0.001 | 0.83 | +0.62 | +0.77 | ❌ below cost |
| IFVG | 2,149 | +0.89 bps | 0.11 | 0.94 | −0.07 | +1.39 | ❌ |
| Liquidity sweep | 1,110 | +0.63 bps | 0.18 | 0.98 | −1.00 | +1.68 | ❌ |

\* 60 minutes was reported, not gated.

## What the results say
1. **FVG retests carry a real but tiny continuation.** Across about 3,900 events the move after a retest
   leans the gap's way by 1.5 bps, about 0.75 ES points at 5,000. That is smaller than one round trip
   (about 1 point of slippage and commission). At 3 bps of costs the result is −1.5 bps per trade, and at
   5 bps −3.5. The hit rate is 50.5%, half the edge comes from the 5% of days with the biggest moves, and
   on QQQ it shrinks to +0.6 bps. This is a market statistic, not a trade.
2. **IFVG and sweeps show nothing tradable.** Small positive numbers on SPY, zero or negative on QQQ, and no
   statistical support. Sweeps at 60 minutes look slightly better on SPY (+1.7 bps), but that horizon was
   not the pre-registered test and still does not clear costs.
3. **Excluding the COVID crash changed little.** On SPY every setup kept a positive edge of similar size
   without 2020-02-20 → 2020-04-30 (FVG +1.28, IFVG +0.57, sweep +0.70 bps), so that one wild period
   neither produced nor hid an edge.
4. **The time-of-day baseline was close to zero** (≤ 0.04 bps), so the edges above are not just the setups
   happening at good times of day.

## Process and trial count
- One study run, three setups, no variations, a primary horizon fixed in advance. Rules and definitions
  were committed (3505db3) before any data was downloaded, after a skeptic review whose fixes went in first.
- The data-quality check (94e533c) read every split, as the rules allow, but computed only bar counts and
  closing prices. The only run on prices before the study was a dry run on random synthetic data.
- **2022-2026 is still unused.** It remains clean for any genuinely new, pre-registered idea.

## What this does NOT show
- That discretionary ICT traders have no edge. This tests the rules as written, not judgment: higher-timeframe
  bias, "killzones", news avoidance, or skipping ugly setups were not part of the definitions.
- Other readings of the setups: different bar sizes (1 or 15 minutes), other gap-size filters, entries at
  the gap edge instead of the bar close, overnight or Asia/London levels (SPY has no real overnight session).
- Real ES/NQ futures data, although SPY/QQQ track them closely in the regular session.
- Strategies with stops and targets. These change the shape of the outcomes but rarely create an average edge
  where the fixed-horizon move has none; with 1.5 bps before costs there is little to reshape.

**Do not now tune these definitions on 2016-2021 until something passes.** That is exactly the over-fitting
this project exists to avoid. A new version, if ever tried, needs a new reason, a new pre-registration, and a
first judgment on data it has never seen (2022-2023).

## Taken together with the earlier rounds
Three rounds, 14 pre-registered ideas, zero survivors: 5 crypto hypotheses, 6 daily SPY rules, and these
3 intraday setups. In each round the best-looking result was either explained by holding less of the asset
or was smaller than costs. The pipeline did its job: every idea was stopped before real money, an evaluation
fee or paper-trading time was spent on it.

## Where this leaves the project
- **No strategy goes forward to paper trading or a funded account.** Paying for a prop-firm evaluation to
  trade these setups would be paying to take a slightly negative expected return after costs.
- **Practical takeaway, unchanged from E1:** for a little profit with drawdowns you can live with, a fixed
  SPY/T-bill (or bond) allocation, rebalanced a few times a year, is what held up. The Alpaca paper account
  can be used to practise running that, and to build the order and logging plumbing.
- **The pipeline is reusable:** hash-checked 1-minute data, exact setup code with no-lookahead tests, a
  time-of-day baseline, day-block bootstrap, Holm correction, cost-aware gates and a ledger.

**Round I1 is closed.**
