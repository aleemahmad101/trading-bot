"""Daily backtest engine. Target weight decided at close t, traded at open t+1.

Day d return, starting equity E:
  overnight (close d-1 -> open d): asset share w[d-2], cash share 1-w[d-2] earns the T-bill rate
  at open d: rebalance to w[d-1], paying cost_bps on |w[d-1] - w[d-2]|
  intraday  (open d -> close d):   asset share w[d-1]
Fractional weights are treated as held at a constant fraction (drift rebalancing is not charged).
"""
import numpy as np
import pandas as pd


def returns(df, w, cost_bps):
    w = w.reindex(df.index).fillna(0.0).clip(0.0, 1.0)
    over = (df["open"] / df["close"].shift(1) - 1).fillna(0.0)
    intra = df["close"] / df["open"] - 1
    w_over = w.shift(2).fillna(0.0)
    w_intra = w.shift(1).fillna(0.0)
    traded = (w_intra - w_over).abs()
    r = (1 + w_over * over + (1 - w_over) * df["cash"]) * (1 - traded * cost_bps / 1e4) * (1 + w_intra * intra) - 1
    return pd.DataFrame({"r": r, "w": w_intra, "traded": traded, "cash": df["cash"]})


def metrics(bt):
    r, cash = bt["r"], bt["cash"]
    n = len(r)
    eq = (1 + r).cumprod()
    ex = r - cash
    sd = ex.std()
    held = bt["w"] > 0
    return {
        "days": n,
        "total": eq.iloc[-1] - 1,
        "cagr": eq.iloc[-1] ** (252 / n) - 1,
        "vol": r.std() * np.sqrt(252),
        "sharpe": ex.mean() / sd * np.sqrt(252) if sd > 0 else 0.0,
        "maxdd": (eq / eq.cummax() - 1).min(),
        "exposure": bt["w"].mean(),
        "entries": int((held & ~held.shift(1, fill_value=False)).sum()),
        "turnover_yr": bt["traded"].sum() * 252 / n,
    }


def sharpe(r, cash):
    ex = r - cash
    sd = ex.std()
    return ex.mean() / sd * np.sqrt(252) if sd > 0 else 0.0


def boot_p(r_s, r_b, cash, block=20, n=2000, seed=20261202):
    """One-sided p-value that Sharpe(strategy) - Sharpe(benchmark) <= 0 (circular block bootstrap)."""
    rng = np.random.default_rng(seed)
    a, b, c = r_s.to_numpy(), r_b.to_numpy(), cash.to_numpy()
    T = len(a)
    k = int(np.ceil(T / block))
    starts = rng.integers(0, T, size=(n, k))
    idx = ((starts[:, :, None] + np.arange(block)) % T).reshape(n, -1)[:, :T]
    ea, eb = a[idx] - c[idx], b[idx] - c[idx]
    diff = ea.mean(1) / ea.std(1, ddof=1) - eb.mean(1) / eb.std(1, ddof=1)
    return float((diff <= 0).mean())


def deflated_sharpe(r, cash, n_trials, trial_sharpes_daily=None):
    """Bailey & Lopez de Prado deflated Sharpe ratio: P(true Sharpe > best-of-N-by-luck)."""
    from scipy.stats import norm

    ex = (r - cash).to_numpy()
    T = len(ex)
    sr = ex.mean() / ex.std(ddof=1)
    skew = pd.Series(ex).skew()
    kurt = pd.Series(ex).kurt() + 3
    if n_trials <= 1:
        sr0 = 0.0
    else:
        var = np.var(trial_sharpes_daily, ddof=1) if trial_sharpes_daily is not None and len(trial_sharpes_daily) > 1 else 1.0 / T
        g = 0.5772156649
        sr0 = np.sqrt(var) * ((1 - g) * norm.ppf(1 - 1 / n_trials) + g * norm.ppf(1 - 1 / (n_trials * np.e)))
    z = (sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr ** 2)
    return float(norm.cdf(z))


def lookahead_check(target_fn, df, eval_start, cuts=5):
    """Re-run the rule on truncated data; earlier weights must not change. Returns list of bad cut dates."""
    full = target_fn(df).reindex(df.index).fillna(0.0)
    idx = df.index[df.index >= pd.Timestamp(eval_start)]
    bad = []
    for q in np.linspace(0.15, 0.95, cuts):
        cut = idx[int(q * (len(idx) - 1))]
        part = target_fn(df.loc[:cut]).reindex(df.loc[:cut].index).fillna(0.0)
        if not np.allclose(part.to_numpy(), full.loc[:cut].to_numpy(), atol=1e-9):
            bad.append(str(cut.date()))
    return bad


def random_timing(df, w, cost_bps, start, n=1000, min_offset=252, seed=20261202):
    """Total returns of `n` random-timing copies of the strategy over the window from `start`.

    Each copy circularly shifts the strategy's own weights inside the window by a random offset
    (at least `min_offset` days), keeping exposure, turnover and holding-period lengths identical:
    only the timing changes. Returns a numpy array of total returns.
    """
    w = w.reindex(df.index).fillna(0.0)
    start = pd.Timestamp(start)
    pre, win = w[w.index < start], w[w.index >= start]
    T = len(win)
    rng = np.random.default_rng(seed)
    offs = rng.integers(min_offset, T - min_offset, size=n)
    out = np.empty(n)
    for i, k in enumerate(offs):
        shifted = pd.concat([pre, pd.Series(np.roll(win.to_numpy(), k), index=win.index)])
        out[i] = (1 + returns(df, shifted, cost_bps)["r"].loc[start:]).prod() - 1
    return out


def risk_cycles(w, level=0.5):
    """Times the weight rises above `level` from at or below it (= entries for 0/1 rules)."""
    above = w > level
    return int((above & ~above.shift(1, fill_value=False)).sum())
