"""E2 runner on synthetic prices only: no real 2015-2020 data is read here."""
import json

import numpy as np
import pandas as pd
import pytest

from eq import cal, e2, run


def synthetic(ticker, end=None, seed=7):
    idx = cal.sessions("1999-03-10", "2020-12-31")
    rng = np.random.default_rng(seed + (ticker == "QQQ"))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(idx))))
    open_ = close * np.exp(rng.normal(0, 0.003, len(idx)))
    df = pd.DataFrame({"open": open_, "high": np.maximum(open_, close), "low": np.minimum(open_, close),
                       "close": close, "volume": 1.0, "cash": 0.0001, "vix": 20.0, "spy_close": close}, index=idx)
    return df.loc[:end] if end else df


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(e2.data, "load", synthetic)
    monkeypatch.setattr(e2.data, "check", lambda: e2.DATA_HASH)
    monkeypatch.setattr(run, "git", lambda *a: "abc1234" if a[0] in ("rev-parse", "ls-files") else "")
    monkeypatch.setattr(run, "LEDGER", tmp_path / "ledger.csv")
    monkeypatch.setattr(run, "NOTES", tmp_path)
    monkeypatch.setattr(e2, "OUT", tmp_path / "E2.json")
    monkeypatch.setattr(e2.engine, "random_timing", lambda *a, **k: np.linspace(-0.1, 0.3, 50))
    return tmp_path


def test_runs_once_logs_e2_row_and_refuses_second_run(sandbox):
    e2.main()
    rows = run.ledger()
    assert len(rows) == 1 and rows[0]["rules"] == "E2" and rows[0]["split"] == "validation"
    out = json.loads(e2.OUT.read_text())
    assert out["verdict"] in ("PASS", "FAIL", "INSUFFICIENT EVIDENCE") and out["window"] == [e2.START, e2.END]
    assert sum(y["entries"] for y in out["years"]) >= out["concentration"]["trades"] - 1
    with pytest.raises(SystemExit, match="already run"):
        e2.main()


def test_refuses_uncommitted_preregistration(sandbox, monkeypatch):
    monkeypatch.setattr(run, "git", lambda *a: " M E2_PREREG.md" if a[0] == "status" else "")
    with pytest.raises(SystemExit, match="commit E2_PREREG.md"):
        e2.main()


def test_never_loads_past_window(monkeypatch):
    monkeypatch.setattr(e2.data, "load", lambda t, end=None: synthetic(t).reindex(
        synthetic(t).index.append(pd.DatetimeIndex(["2021-01-04"]))))
    with pytest.raises(AssertionError, match="past the E2 window"):
        e2.window_frame("SPY")


def test_trades_split_on_entries_and_include_exit_overnight():
    idx = pd.date_range("2020-01-01", periods=8)
    bt = pd.DataFrame({"w": [0, 1, 1, 0, 0, 1, 0, 0.0], "r": [0, .01, .01, .01, 0, .02, -.01, 0.0]}, index=idx)
    tr, _ = e2.trades(bt)
    assert [t["days"] for t in tr] == [3, 2]
    assert tr[0]["ret"] == pytest.approx(1.01 ** 3 - 1) and tr[1]["ret"] == pytest.approx(1.02 * 0.99 - 1)
