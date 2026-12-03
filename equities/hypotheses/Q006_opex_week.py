import pandas as pd

from eq.cal import next_session, sessions

META = {"id": "Q-006", "kind": "experiment", "title": "Option-expiration week", "note": "Q006_opex_week.md",
        "variations": {0: {"months": tuple(range(1, 13))}, 1: {"months": (3, 6, 9, 12)}}}


def opex_week(dates):
    """True for dates in the Mon-Fri calendar week that contains the month's third Friday."""
    d = pd.DatetimeIndex(dates)
    first = d.to_period("M").to_timestamp()
    third_fri = first + pd.to_timedelta((4 - first.day_of_week) % 7 + 14, unit="D")
    monday = third_fri - pd.Timedelta(days=4)
    return (d >= monday) & (d <= third_fri)


def target(df, months):
    # Calendar is known in advance: weight at close t says whether to hold the NEXT session (t+1).
    nxt = next_session(df.index)
    hold = opex_week(nxt) & pd.DatetimeIndex(nxt).month.isin(list(months))
    return pd.Series(hold.astype(float), index=df.index)
