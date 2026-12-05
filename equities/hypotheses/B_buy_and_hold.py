import pandas as pd

META = {"id": "B-SPY", "kind": "baseline", "title": "Buy and hold", "note": "", "variations": {0: {}}}


def target(df):
    return pd.Series(1.0, index=df.index)
