import numpy as np
import pandas as pd

META = {"id": "Q-005", "kind": "experiment", "title": "Variance risk premium sign",
        "note": "Q005_variance_risk_premium.md",
        "variations": {0: {"win": 21}, 1: {"win": 10}, 2: {"win": 63}}}


def target(df, win):
    rv = np.log(df["spy_close"]).diff().rolling(win).std() * np.sqrt(252)
    iv = df["vix"] / 100.0
    vrp = iv ** 2 - rv ** 2
    w = (vrp > 0).astype(float)
    return w.where(vrp.notna(), 0.0)  # signal is always S&P (SPY RV vs VIX), whatever is traded
