# Q-005 Variance risk premium sign (pre-registered 2026-12-02)

Drafted by the proposer agent, revised before commit after the skeptic review (verdict WEAK:
no lookahead, but overlap with Q-002, a heavily back-tested public signal, and a QQQ check that
was tilted towards passing). The user chose to run it anyway with these fixes.

**Mechanism.** Investors pay up for crash insurance, so option-implied variance (VIX squared) is
normally above the variance that follows. The gap is the variance risk premium (VRP). Published
work finds that the *size* of the VRP predicts equity returns over the next 1-3 months, using
linear regressions (Bollerslev, Tauchen & Zhou 2009, RFS, with trailing realised variance from
5-minute data, sampled monthly; Drechsler & Yaron 2011, RFS, and Bekaert & Hoerova 2014,
J. Econometrics, with *forecasts* of future variance; Bekaert & Hoerova argue the trailing measure
is a poor proxy). Bollerslev, Marrone, Xu & Zhou 2014 (JFQA) add international panel evidence.

**What is our own extrapolation, not the papers'.** None of these papers tests a daily on/off switch
on the *sign* of the VRP, and none claims the negative state has poor returns. The story that, when
realised variance exceeds implied, insurance sellers cut risk and the market is disorderly is ours.

**Same as a public signal.** Because both are non-negative, `IV^2 - RV^2 > 0` is exactly
`VIX/100 > 21-day historical vol`. That rule is widely published in retail volatility trading and
has been back-tested heavily on this exact 1999-2014 data, like Q-004. A train pass is weak evidence;
validation and the locked test carry the weight.

**Overlap with Q-002.** VIX mean-reverts faster than a 21-day trailing window, so VRP < 0 mostly means
"a big realised-volatility shock in the last month". That is close to the timing of Q-002's volatility
filter, which failed train with a Sharpe gain of only +0.027 (R-0003). Q-005 is binary and keeps full
exposure in high-but-normal volatility, which is the only real difference.

**Rule.** At each close t, always computed from S&P data whatever ticker is traded:
- RV_t = standard deviation of the last 21 daily close-to-close log returns of **SPY**, times sqrt(252).
- IV_t = VIX close on day t / 100.
- Weight = 1 if IV_t^2 - RV_t^2 > 0, else 0 (cash earns T-bills). Weight 0 while RV or VIX is missing.
Traded at the next open. The QQQ check (gate 6) applies the same SPY-based signal to QQQ, so the check
asks "does the S&P signal also time the Nasdaq", not a different QQQ-vs-VIX signal.

**Expectation.** High exposure (roughly 85-90%), out mainly in the weeks after volatility shocks
(2008-09, 2010, 2011). Whether it is out for much of 2000-02 is unclear: VIX mostly stayed above SPY's
realised vol then. With so few days different from buy-and-hold, gate 1 (+0.10 Sharpe) and gate 3
(bootstrap p < 0.10) are hard to pass. Gate 7 (>= 10 entries) will pass easily and says little.

**Main risk.** The out days come right after shocks, which is where the sharpest rebounds happen
(Oct-Nov 2008, March 2009). The switch can flip back and forth near zero, adding costs.

**Variations** (fixed now; 0 is the only trial):
- 0: RV window 21 days, threshold 0.
- 1: RV window 10 days (robustness).
- 2: RV window 63 days (robustness).
Variations 1 and 2 are run only if variation 0 passes train; both must show Sharpe diff > 0, or Q-005
is treated as failed.
