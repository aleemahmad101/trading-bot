import pandas as pd

from eq.cal import next_session, sessions

META = {"id": "Q-003", "kind": "experiment", "title": "Turn of the month", "note": "Q003_turn_of_month.md",
        "variations": {0: {"first": 3}, 1: {"first": 4}}}


def target(df, first):
    cal = sessions(df.index[0] - pd.Timedelta(days=40), df.index[-1] + pd.Timedelta(days=45))
    s = pd.Series(cal, index=cal)
    month = s.dt.to_period("M")
    rank = s.groupby(month).cumcount() + 1          # 1 = first session of month
    last = month != month.shift(-1)                  # last session of month
    tom = (rank <= first) | last
    nxt = next_session(df.index)
    return pd.Series(tom.reindex(nxt).fillna(False).to_numpy().astype(float), index=df.index)
