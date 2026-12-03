import pandas as pd

META = {"id": "Q-001", "kind": "experiment", "title": "200-day trend filter", "note": "Q001_trend200.md",
        "variations": {0: {"n": 200}, 1: {"n": 150}, 2: {"n": 250}}}


def target(df, n):
    sma = df["close"].rolling(n).mean()
    return (df["close"] > sma).astype(float).where(sma.notna(), 0.0)
