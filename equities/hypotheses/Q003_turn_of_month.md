# Q-003 Turn of the month (pre-registered 2026-12-02)

**Mechanism.** Pay-day and pension contributions get invested around month end and the start of the
month, so a large share of the equity premium has historically come from those few days
(Ariel 1987; Lakonishok & Smidt 1988; McConnell & Xu 2008). The flow story is structural, so it
could still exist. The crypto version (H-008) failed, but crypto has no pension flows.

**Rule.** Hold SPY during the last trading session of each month and the first 3 sessions of the next
month; T-bills otherwise. Decided at the prior close using the exchange calendar (known in advance),
traded at the next open. About 4 of 21 sessions held (~19% exposure).

**Risk.** About 24 round trips a year, so costs matter. Trading at the open, not the close, misses the
close-to-close part that the papers measure.

**Variations.** 0: first 3 sessions is the only trial. 1: first 4 sessions is a robustness check, run
only if 0 passes train.
