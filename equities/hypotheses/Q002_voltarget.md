# Q-002 Volatility targeting (pre-registered 2026-12-02)

**Mechanism.** Volatility is persistent but doesn't predict higher returns, so returns per unit of
risk are worse in high-volatility periods (Moreira & Muir 2017). Holding less when recent
volatility is high should raise the Sharpe ratio.

**Rule.** At each close: 20-day realised volatility of SPY daily returns, annualised. Weight =
min(1, 0.15 / vol), rounded down to the nearest 0.1 to limit turnover. Rest in T-bills. Trade at the next open.

**Risk.** Without leverage (capped at 1) the strategy can only reduce exposure, which removes half of
the published effect. Volatility spikes often come right before rebounds (March 2009, April 2020).

**Variations.** 0: target 0.15, window 20 is the only trial. 1: target 0.12 and 2: window 60 are
robustness checks, run only if variation 0 passes train; both must show Sharpe diff > 0.
