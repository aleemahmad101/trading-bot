"""E3 runner on synthetic prices only: no real EFA/IEF/GLD data is read here."""
import json

import numpy as np
import pandas as pd
import pytest

from eq import cal, data_e3, e3, run


def synthetic(seed=11):
    idx = cal.sessions("2004-01-02", "2014-12-31")
    rng = np.random.default_rng(seed)
    cols = {}
    for i, s in enumerate(data_e3.SLEEVES):
        c = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, len(idx))))
        cols[s] = c
    closes = pd.DataFrame(cols, index=idx)
    closes.loc[:"2004-11-17", "GLD"] = np.nan
    opens = closes * np.exp(rng.normal(0, 0.002, closes.shape))
    highs, lows = np.maximum(opens, closes), np.minimum(opens, closes)
    return opens, closes, highs, lows, pd.Series(0.0001, index=idx)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(data_e3, "load", synthetic)
    monkeypatch.setattr(data_e3, "check", lambda: "synthetic")
    monkeypatch.setattr(run, "git", lambda *a: "abc1234" if a[0] in ("rev-parse", "ls-files") else "")
    monkeypatch.setattr(run, "LEDGER", tmp_path / "ledger.csv")
    monkeypatch.setattr(run, "NOTES", tmp_path)
    monkeypatch.setattr(e3, "OUT", tmp_path / "E3.json")
    monkeypatch.setattr(e3, "DAILY", tmp_path / "E3_daily.csv")
    monkeypatch.setattr(e3, "N_RANDOM", 20)
    return tmp_path


def test_schedule_matches_preregistration(sandbox):
    _, closes, *_ = synthetic()
    decisions, fills = e3.schedule(closes)
    assert len(fills) == 112 and str(decisions[0].date()) == "2005-08-31" and str(fills[0].date()) == "2005-09-01"
    assert str(decisions[-1].date()) == "2014-11-28" and str(fills[-1].date()) == "2014-12-01"


def test_gld_warmup_gives_first_signal_at_august_2005():
    _, closes, *_ = synthetic()
    from eq import multi
    sma_ok = multi.trend_signals(closes)["GLD"]
    me = closes["GLD"].loc[multi.month_ends(closes.index)]
    assert me.rolling(10, min_periods=10).mean().first_valid_index() == pd.Timestamp("2005-08-31")
    assert sma_ok.loc[:"2005-07-29"].sum() == 0


def test_runs_once_and_logs(sandbox):
    e3.main()
    rows = run.ledger()
    assert len(rows) == 1 and rows[0]["rules"] == "E3" and rows[0]["hyp"] == "E3-01"
    out = json.loads(e3.OUT.read_text())
    assert out["months"] == 112 and out["verdict"] in ("PASS", "FAIL", "INSUFFICIENT EVIDENCE")
    assert not out["blockers"] or "switches" in out["blockers"][0]
    daily = pd.read_csv(e3.DAILY, index_col=0, parse_dates=True)
    assert daily.index[0] == pd.Timestamp("2005-09-01") and daily.index[-1] == pd.Timestamp("2014-12-31")
    with pytest.raises(SystemExit, match="already been scored"):
        e3.main()


def test_refuses_uncommitted_files(sandbox, monkeypatch):
    monkeypatch.setattr(run, "git", lambda *a: " M eq/e3.py" if a[0] == "status" else "x")
    with pytest.raises(SystemExit, match="commit E3_PREREG.md"):
        e3.main()


def test_load_refuses_rows_after_2014(tmp_path, monkeypatch):
    monkeypatch.setattr(data_e3, "RAW", tmp_path)
    for n in data_e3.TICKERS:
        pd.DataFrame({"open": [1.0, 1.0], "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1},
                     index=pd.DatetimeIndex(["2014-12-31", "2015-01-02"], name="date")).to_csv(tmp_path / f"{n}.csv")
    with pytest.raises(AssertionError, match="after 2014-12-31"):
        data_e3.load()
