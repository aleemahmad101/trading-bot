import numpy as np

META = {"id": "Q-002", "kind": "experiment", "title": "Volatility targeting", "note": "Q002_voltarget.md",
        "variations": {0: {"target": 0.15, "win": 20}, 1: {"target": 0.12, "win": 20}, 2: {"target": 0.15, "win": 60}}}


def target(df, target, win):
    vol = df["close"].pct_change().rolling(win).std() * np.sqrt(252)
    w = np.floor((target / vol).clip(upper=1.0) * 10) / 10
    return w.fillna(0.0)
