import numpy as np
import pandas as pd

META = {"id": "Q-004", "kind": "experiment", "title": "Short pullback inside an uptrend", "note": "Q004_pullback_in_uptrend.md",
        "variations": {0: {"rsi_in": 10, "exit_sma": 5}}}


def rsi(close, n):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def target(df, rsi_in, exit_sma):
    c = df["close"]
    trend = c > c.rolling(200).mean()
    r2 = rsi(c, 2)
    ex = c > c.rolling(exit_sma).mean()
    w = np.zeros(len(c))
    hold = False
    for i in range(len(c)):
        if hold and ex.iloc[i]:
            hold = False
        elif not hold and trend.iloc[i] and r2.iloc[i] < rsi_in:
            hold = True
        w[i] = 1.0 if hold else 0.0
    return pd.Series(w, index=df.index)
