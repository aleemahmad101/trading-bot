import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eq import engine

HYP = Path(__file__).resolve().parents[1] / "hypotheses"
MODS = sorted(HYP.glob("*.py"))


def load(p):
    spec = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def frame(n=1500):
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2001-01-02", periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0,
                         "cash": 0.0001, "vix": 20.0, "spy_close": close}, index=idx)


@pytest.mark.parametrize("path", MODS, ids=[p.stem for p in MODS])
def test_registered_and_no_lookahead(path):
    m = load(path)
    meta = m.META
    assert len(meta["variations"]) <= 5 and 0 in meta["variations"]
    if meta["kind"] == "experiment":
        assert (HYP / meta["note"]).exists()
    df = frame()
    for params in meta["variations"].values():
        w = m.target(df, **params)
        assert w.between(0, 1).all()
        assert engine.lookahead_check(lambda d: m.target(d, **params), df, df.index[400]) == []


def test_turn_of_month_holds_right_sessions():
    m = load(HYP / "Q003_turn_of_month.py")
    idx = pd.DatetimeIndex(["2024-01-29", "2024-01-30", "2024-01-31", "2024-02-01", "2024-02-02",
                            "2024-02-05", "2024-02-06"])
    df = pd.DataFrame({"close": 1.0}, index=idx)
    w = m.target(df, first=3)
    # decided at close t for session t+1: hold Jan 31 (last), Feb 1, 2, 5 (first 3)
    assert list(w) == [0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0]


def _opex_weights(dates, months=tuple(range(1, 13))):
    m = load(HYP / "Q006_opex_week.py")
    df = pd.DataFrame({"close": 1.0}, index=pd.DatetimeIndex(dates))
    return dict(zip([str(d.date()) for d in df.index], m.target(df, months=months)))


def test_opex_week_normal_month():
    # Jan 2024: third Friday 19th, Monday 15th is MLK day, so the week starts Tue 16th
    w = _opex_weights(["2024-01-12", "2024-01-16", "2024-01-17", "2024-01-18", "2024-01-19", "2024-01-22"])
    assert w == {"2024-01-12": 1.0, "2024-01-16": 1.0, "2024-01-17": 1.0, "2024-01-18": 1.0,
                 "2024-01-19": 0.0, "2024-01-22": 0.0}


def test_opex_week_good_friday():
    # Apr 2014: third Friday 18th is Good Friday; hold Mon 14 - Thu 17, exit at the open of Mon 21
    w = _opex_weights(["2014-04-11", "2014-04-14", "2014-04-17", "2014-04-21"])
    assert w == {"2014-04-11": 1.0, "2014-04-14": 1.0, "2014-04-17": 0.0, "2014-04-21": 0.0}


def test_opex_week_presidents_day_monday():
    # Feb 2004: Monday 16th is a holiday, the week starts Tue 17th
    w = _opex_weights(["2004-02-13", "2004-02-17", "2004-02-20"])
    assert w == {"2004-02-13": 1.0, "2004-02-17": 1.0, "2004-02-20": 0.0}


def test_opex_week_one_off_closures():
    # After 9/11 the market reopened Mon 2001-09-17, inside the OpEx week (third Friday 21st)
    w = _opex_weights(["2001-09-10", "2001-09-17", "2001-09-21"])
    assert w["2001-09-10"] == 1.0
    # Reagan funeral closure Fri 2004-06-11: next session is Mon 14th, OpEx Monday
    w = _opex_weights(["2004-06-10", "2004-06-14"])
    assert w["2004-06-10"] == 1.0


def test_opex_week_quarterly_only():
    w = _opex_weights(["2024-01-12", "2024-03-08", "2024-03-15"], months=(3, 6, 9, 12))
    # Mar 2024: third Friday 15th, week 11-15; Jan is excluded
    assert w == {"2024-01-12": 0.0, "2024-03-08": 1.0, "2024-03-15": 0.0}
