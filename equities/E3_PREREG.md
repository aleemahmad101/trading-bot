# Round E3 pre-registration: multi-asset trend overlay (E3-01)

**Status: pre-registration, approved by the user on 2026-12-05, not yet run.** The commit that adds this file
also freezes the engine (`eq/multi.py`), the 2014-capped data fetch (`eq/data_e3.py`) and the runner (`eq/e3.py`,
plots `eq/e3_plots.py`), all tested on synthetic data only. At this commit no EFA, IEF or GLD price in the
evaluation window has been read.

**Order of work.** First, this commit. Second, `python -m eq.data_e3 fetch` downloads 2004-01-01 → 2014-12-31,
and `data/manifest_e3.json` is committed with nothing else. Third, `python -m eq.e3` runs once. The runner refuses
if this file, the E3 code or the manifest is uncommitted or changed, if any loaded row is after 2014-12-31, or if
E3-01 already has a ledger row.

**Round E3:** one hypothesis (E3-01), variation 0 only, one scored run. No variations, other lookbacks, weights
or universes, whatever the result.

## Question
Does moving each sleeve of a 4-ETF portfolio to T-bills when it is below its 10-month average beat holding
the same 4 sleeves at fixed weights, after costs?

- **Mechanism:** time-series momentum across loosely correlated asset classes (Moskowitz, Ooi and Pedersen
  2012; Faber 2007).
- **Selection note:** chosen after E1 and E2 failed, from published work, not from this repo's data.

## Frozen rule (proposed)
| Item | Convention |
|---|---|
| Sleeves | SPY, EFA, IEF, GLD, 25% of equity each at every rebalance |
| Month-end | The last session of each calendar month in the data, which matches the NYSE session calendar (`eq/cal.py`) |
| Average | Simple mean of the last 10 month-end closes, **including** the current month-end. Prices are Yahoo dividend-adjusted (`auto_adjust=True`). A month with only a partial history still counts (GLD's first month-end is 2004-11-30) |
| Signal | Close **>** average → sleeve in the ETF. Close **≤** average (equality included) → sleeve in T-bills. Fewer than 10 month-ends → T-bills |
| Fill | Decided at the month-end close, traded at the **open of the next session** (the engine's next-open rule). No same-close fills |
| Rebalancing | At every monthly fill, all four sleeves reset to 25% of total equity, held in the ETF or in T-bills. Between fills the share counts are fixed and the weights drift. No intra-month trades. Exact convention (`eq/multi.py`): equity at the open E = Σ shares × open + T-bills; cost = bps × Σ\|25%·E − current sleeve value\| over the ETF sleeves; each sleeve is then set to its weight × (E − cost) |
| Dividends | Included through adjusted prices, reinvested in the sleeve on the ex-date. No separate cash dividends and no taxes |
| T-bills | The T-bill balance earns the same day's 13-week T-bill yield (`^IRX` close / 100 / 252) at each session's close, including fill days. Missing `^IRX` days are forward-filled. The portfolio starts at 1.0, all in T-bills, at the close before the first fill. Daily return = equity close / previous equity close − 1 |
| Costs | **5 bps per side** on the ETF notional traded at each fill: switches plus drift corrections. Moving cash into or out of T-bills costs nothing extra. Stress: **10 bps** |
| Leverage, shorts | None. Weights in [0, 0.25] per sleeve; the remainder is T-bills |

## Evaluation window and data
| | Dates | Status |
|---|---|---|
| Warm-up (signals only, not scored) | 2004-11-18 → 2005-08-31 | GLD's first session is 2004-11-18. 10 month-ends (Nov 2004 … Aug 2005) give the first decision at the 2005-08-31 close |
| **First judgment (the one scored run)** | **2005-09-01 → 2014-12-31** | 112 monthly holding periods. The 2014-12-31 decision (filled in January 2015) is not scored |
| Validation, only after a pass and a new written decision | 2015-01-01 → 2020-12-31 | Scored Q-004 in E2. SPY's path there is known |
| Locked test | 2021-01-01 → 2026-11-30 | Unchanged, untouched, once only, never by this draft |

**Coverage audit (2026-12-05).**
- **First sessions on Yahoo**, checked from a short download around each launch with no prices printed:
  EFA 2001-08-27, IEF 2002-07-30, GLD 2004-11-18. SPY and `^IRX` are already in `data/raw` (hash
  9026deec8530).
- **Common coverage** starts 2004-11-18 (GLD), so the scored window starts 2005-09-01, not the 2005-01-01 in
  the shortlist.
- **Prior use:** no file or commit here has read EFA, IEF or GLD (the only `GLD` match is the crypto pair
  EGLD). SPY's daily 2005-2014 data was read by all 7 E1 trials (the 1999-2014 train split).
- **Checked by the runner before scoring (otherwise INSUFFICIENT EVIDENCE):** every NYSE session present for
  all four ETFs from 2004-11-18 to 2014-12-31, no NaN opens or closes, no open outside the high-low range, and
  `^IRX` present. Sessions come from SPY's dates and are compared with `eq/cal.py`.
- **Data:** a fresh Yahoo download (`auto_adjust=True`) for all five series, including SPY, so they share one
  snapshot. It goes to `data/raw/e3/` (gitignored), with hashes in `data/manifest_e3.json`.
  - Yahoo's back-adjustment scales a fund's pre-2015 prices by one constant for each later dividend, so
    returns inside the window carry no information from after it.

## Benchmarks
1. **Fixed-weight portfolio** of the same ETFs: 25% each, the same monthly reset, fills, costs and data.
   This is the comparison for every gate.
2. **Exposure-matched ETF/T-bill mix**, an **ex-post diagnostic, not a gate**. The fixed portfolio is scaled
   to the overlay's realised average ETF exposure x̄ over the window (x̄/4 per sleeve, 1 − x̄ in T-bills),
   with the same monthly reset and costs. x̄ is known only after the run, which is why it cannot be a gate.
3. **Matched random timing.** 1,000 draws, seed 20261205.
   - Each draw circularly shifts the window's 4 × 112 month-signal matrix by one random offset k ∈ [12, 100]
     months, applied jointly to all four sleeves, then re-simulates with the same costs.
   - **Preserved:** each sleeve's share of months invested, its run lengths and number of switches (±1 at
     the wrap), which sleeves are out together (cross-sleeve pattern), and so the average exposure.
   - **Destroyed:** the alignment between each sleeve's signal and its own later returns, which is what the
     hypothesis claims matters.
4. **Reported only:** SPY 60 / T-bills 40, rebalanced monthly (the allocation run in the paper account), and
   SPY buy-and-hold.

## Primary metric
Sharpe ratio difference, overlay minus fixed-weight portfolio, at 5 bps per side. Sharpe is the daily return
in excess of the same T-bill series, annualised by √252, over 2005-09-01 → 2014-12-31.

## Minimum evidence (otherwise INSUFFICIENT EVIDENCE, nothing re-run)
- At least **30 sleeve switches** in the window (a switch is one sleeve changing state at a fill).
- 112 scored monthly periods, with no gaps.
- The coverage checks above pass, for all four ETFs and `^IRX`.
- The lookahead check passes: recomputing signals on 5 truncated copies of the data changes no earlier
  decision.
- The data fetch stops at 2014-12-31. If any loaded file has a row after it, the run refuses.

## Pass gates (all must hold; set before scoring)
1. **Sharpe:** the overlay's Sharpe is higher than the fixed portfolio's at 5 bps (primary).
2. **Drawdown:** the overlay's max drawdown is at most **⅔** of the fixed portfolio's, in magnitude, at
   5 bps.
3. **Timing:** the overlay's total return is above the **90th percentile** of random timing at 5 bps.
4. **Cost stress:** at **10 bps**, gates 1 and 3 still hold (random timing re-run at 10 bps).
5. **Concentration:** gate 1 still holds after removing the calendar year with the largest overlay-minus-
   fixed return (its sessions dropped from both series). 2008 is expected to dominate, and this gate asks
   whether anything is left without it.

**Reported, not gated:**
- Block-bootstrap p and 95% interval for the Sharpe difference (20-session blocks, 2,000 draws).
- The deflated Sharpe across all experiment trials in the ledger.
- Return, volatility, max drawdown and Calmar for every series, plus the exposure-matched diagnostic.
- By year: overlay vs fixed.
- By sleeve: its contribution to the return difference, months invested and switches.
- Turnover: average traded weight per month.

## Plots to produce (after scoring only)
1. **Aligned equity:** overlay, fixed, exposure-matched and SPY 60/40 on one log axis, from 1.0 on
   2005-09-01, with the 5th-95th percentile band of random timing.
2. **Drawdown:** overlay vs fixed, underwater curves on a shared axis, with the max drawdown of each marked.
3. **Exposure:** a stacked area of the sleeves invested (0-4 × 25%), with the average x̄ as a line.
4. **Turnover:** monthly traded ETF weight as bars, switches vs drift corrections, with the 5 and 10 bps
   cost drag as a line.

## Decision after the run
- **PASS:** a candidate for validation 2015-2020, which needs its own committed decision first. It does
  not unlock the locked test.
- **FAIL:** the multi-asset trend line ends here. No other lookback, weights or universe is tried.
- **INSUFFICIENT EVIDENCE:** report the blocker, and change nothing.

## Closed gaps and remaining caveats
1. **Engine:** built (`eq/multi.py`), with tests on synthetic data (`tests/test_multi.py`).
2. **Data cap:** built (`eq/data_e3.py`). It never requests, writes or loads a row after 2014-12-31, and
   this is tested.
3. **Hypothesis budget:** approved as a round of one, with no variations.
4. **Caveat, SPY is not fresh.** Its 2005-2014 path was used by 7 E1 trials, and E1 found that single-SPY
   trend (Q-001) cut drawdowns. The SPY sleeve is a quarter of the portfolio.
5. **Caveat, one crisis.** 2008 is likely to decide gates 2 and 5. Gate 5 tests what remains without the
   best year, but a 9.3-year window with one crisis is weak evidence either way.

## Implementation details fixed here
- **Random timing:** `numpy.random.default_rng(20261205).integers(12, 101, 1000)` gives the shifts k, applied
  with `np.roll` along the month axis of the 112 × 4 signal matrix.
- **Switches:** counted against the decision of the previous month-end. The first scored decision is compared
  with 2005-07-29's.
- **Best year (gate 5):** the calendar year with the largest overlay-minus-fixed compounded return at 5 bps.
- **Sleeve contribution (reported):** the fixed portfolio with only that sleeve timed, minus the fixed
  portfolio.
- **Ledger row:** hyp `E3-01`, split `train` (the window lies inside E1's train split), rules `E3`. It records
  the fixed portfolio in the `bh_*` columns, the exposure-matched mix in `matched_total`, and switches in
  `entries` and `risk_cycles`.
