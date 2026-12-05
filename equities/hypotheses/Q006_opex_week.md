# Q-006 Option-expiration week (pre-registered 2026-12-03)

Drafted by the proposer agent, revised before commit after the skeptic review (verdict WEAK: no
lookahead, but a calendar bug that favoured the rule, an overstated novelty claim, and a misquoted
sample). Last slot of round E1 (stop rule: 6 hypotheses).

**Chosen after seeing Q-003.** This second calendar rule was proposed after Q-003 (turn of month) showed
a small Sharpe gain on train and failed. The week definition has no free parameter, but a train pass
mainly earns a validation run.

**Mechanism.** Option market makers who are net long calls / short puts on large stocks and the index
hold short-stock delta hedges. As monthly options approach expiry (third Friday), those hedges are
unwound and open interest rolls off, which removes selling pressure from the underlying during the
expiration week; option-implied volatility (perceived risk) also tends to fall over that week.
Stivers & Sun (2013, *J. Banking & Finance* 37(11), 4226-4240) find that S&P 100 stocks have high
weekly returns in the week containing the third Friday, compared with other weeks and with stocks that
have less option activity, and modestly weak returns in the following (fourth-Friday) week. The other
side is the hedging flow itself: it is forced by the expiry calendar, not by a view on price.

**How this differs from earlier E1 trials.** It is a calendar rule like Q-003, but a different
mechanism (dealer hedge unwinding, not pay-day/pension inflows) and disjoint days: the third Friday
falls on day 15-21, so the week is days 11-21 and never overlaps Q-003's last session + first 3
sessions. It uses no price, trend, RSI, volatility or VIX input, so it is not a re-parameterisation of
Q-001, Q-002, Q-004 or Q-005. Its timing has nothing to do with market state.

**Honesty about prior back-testing.** This is not out-of-sample. Stivers & Sun's main sample is 1988-2010
(the option-activity tests use 1996-2008), which overlaps most of our train period. The "option-expiration week
effect" is also on public strategy sites (e.g. Quantpedia, CXO Advisory) with SPY back-tests over
periods that include 1999-2014. A train pass is therefore weak evidence; validation (2015-2020) and the
locked test carry the weight. The papers measure stock returns close to close; we trade SPY at the
open, so we miss the Monday overnight gap into the week and hold the weekend after it (see Rule).
An index-level version (long the S&P 100 in OpEx weeks, cash otherwise) is published, e.g. on
Quantpedia using the paper's 1988-2010 data, so the index result is not new; the paper's evidence is
strongest for option-active single stocks.

**Rule.** Weight is decided at close t for the next session (t+1), using only the exchange calendar
(known in advance, `eq.cal`, same as Q-003). `eq.cal` was fixed before this commit to include one-off
closures (9/11 week, 2004-06-11, 2007-01-02, 2012-10-29/30, 2018-12-05, 2025-01-09) and to stop
closing Dec 31 when Jan 1 is a Saturday; without it, the rule wrongly sat out 2001-09-17 and 2004-06-14:
- OpEx week = the Monday-Friday calendar week containing the month's third Friday (day 15-21),
  whether or not every day is a session (e.g. Good Friday).
- Weight at close t = 1 if the next session is in an OpEx week (and in the allowed months), else 0
  (cash earns T-bills). Traded at the next open.
Net effect with the engine's timing: in SPY from the open of the first session of the OpEx week to the
open of the first session after it (so the weekend after expiry is held; the Monday gap into the week
is not).

**Expectation (from reasoning, not data).** Variation 0 holds ~5 of ~21 sessions a month: exposure
about 23-24%, 12 risk-on cycles a year, about 189 cycles over train (gate 7 passes trivially and
says little). Turnover about 24x a year (one-way weight traded), like Q-003, so the 5 bps stress
costs about 24 x 3 bps = 0.07% a year more than 2 bps; small, though Q-003's Sharpe still dropped
noticeably at 5 bps. With ~24% exposure the
volatility is low, so Sharpe can rise if the week's average return is even modestly above the
other weeks'. Gate 2 (random timing, circular shifts >= 252 days) is the right test here: shifted
copies hold random 5-day blocks each month, so it asks exactly whether OpEx weeks beat other weeks.

**Main risk.** The effect is small relative to weekly noise, so, like Q-003, it may show a Sharpe
gain but fail the bootstrap (gate 3) and random-timing (gate 2) gates. A few extreme weeks in
2000-02 and 2008 can dominate a 16-year sample in either direction. The dealer-hedging story depends
on the sign of dealer positioning, which changes over time; growth of weekly options (from 2005, large
after 2011) may spread the effect across weeks and weaken it late in train and in validation.

**Variations** (fixed now; 0 is the only trial):
- 0: all 12 months.
- 1: quarterly expiry months only (Mar/Jun/Sep/Dec), when index-option, futures and single-stock
  open interest expiring together is largest. Mechanism check: the effect should be at least as
  strong. ~64 cycles over train.
Variation 1 is run only if variation 0 passes train; it must also show Sharpe diff > 0, or Q-006 is
treated as failed. No other variations.
