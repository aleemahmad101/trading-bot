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
