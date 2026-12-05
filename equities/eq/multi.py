"""Multi-asset monthly engine for round E3 (share-based, exact).

Conventions (frozen in E3_PREREG.md):
- Decisions at the close of each month's last session; weights take effect at the **open of the next
  session** (the fill). Between fills the share counts are fixed and weights drift.
- At each fill: equity at the open = sum(shares * open) + T-bills. Cost = bps/1e4 * sum |target value -
  current value| over the ETF sleeves (moving cash into or out of T-bills costs nothing extra). Targets are
  then set on equity after cost: each sleeve gets w * (equity - cost), the rest is T-bills.
- T-bills accrue `cash[t]` (the daily T-bill return) at every session's close, including the fill day.
- Daily return r[t] = equity_close[t] / equity_close[t-1] - 1, starting from 1.0 in T-bills at the close
  before the first fill.
"""
import numpy as np
import pandas as pd


def month_ends(index):
    """The last session of each calendar month present in `index`."""
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby([index.year, index.month]).max().to_numpy())


def trend_signals(closes, lookback=10):
    """1 where a month-end close is strictly above the mean of the last `lookback` month-end closes
    (current one included), else 0. Fewer than `lookback` month-ends -> 0. Index: month-end sessions."""
    me = closes.loc[month_ends(closes.index)]
    sma = me.rolling(lookback, min_periods=lookback).mean()
    return (me > sma).astype(float).where(sma.notna(), 0.0)


def simulate(opens, closes, cash, fills, weights, bps):
    """Run one portfolio.

    opens, closes: DataFrames (sessions x sleeves). cash: Series of daily T-bill returns. fills: the fill
    sessions in order (the first is the start). weights: array (len(fills) x sleeves) of target weights.
    Returns a DataFrame indexed by session from the first fill: r, equity, exposure, traded, cash.
    """
    days = closes.index[closes.index >= fills[0]]
    O = opens.loc[days].to_numpy(float)
    C = closes.loc[days].to_numpy(float)
    cr = cash.reindex(days).to_numpy(float)
    W = np.asarray(weights, float)
    pos = days.get_indexer(pd.DatetimeIndex(fills))
    if (pos < 0).any():
        raise ValueError("a fill date is not a session")
    bounds = list(pos) + [len(days)]
    sh = np.zeros(C.shape[1])
    tb = 1.0
    eq = np.empty(len(days))
    expo = np.empty(len(days))
    traded = np.zeros(len(days))
    for j in range(len(pos)):
        a, b = bounds[j], bounds[j + 1]
        cur = sh * O[a]
        e_open = cur.sum() + tb
        trade = np.abs(W[j] * e_open - cur).sum()
        cost = bps / 1e4 * trade
        e_net = e_open - cost
        val = W[j] * e_net
        sh = val / O[a]
        tb = e_net - val.sum()
        traded[a] = trade / e_open
        growth = np.cumprod(1 + cr[a:b])
        held = C[a:b] @ sh
        tbs = tb * growth
        eq[a:b] = held + tbs
        expo[a:b] = held / eq[a:b]
        tb = tbs[-1]
    prev = np.concatenate([[1.0], eq[:-1]])
    return pd.DataFrame({"r": eq / prev - 1, "equity": eq, "exposure": expo, "traded": traded, "cash": cr},
                        index=days)


def sharpe(r, cash):
    ex = r - cash
    sd = ex.std()
    return float(ex.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0


def max_drawdown(equity):
    e = np.concatenate([[1.0], np.asarray(equity, float)])
    return float((e / np.maximum.accumulate(e) - 1).min())


def summary(bt):
    eq = bt["equity"]
    n = len(bt)
    return {"total": float(eq.iloc[-1] - 1), "cagr": float(eq.iloc[-1] ** (252 / n) - 1),
            "vol": float(bt["r"].std() * np.sqrt(252)), "sharpe": sharpe(bt["r"], bt["cash"]),
            "maxdd": max_drawdown(eq), "exposure": float(bt["exposure"].mean()),
            "turnover_month": float(bt["traded"][bt["traded"] > 0].mean()) if (bt["traded"] > 0).any() else 0.0}
