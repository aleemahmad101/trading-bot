import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rebalance  # noqa: E402

T = {"SPY": 0.6, "SGOV": 0.4}


def test_all_cash_buys_both_spy_first_after_no_sells():
    w, drift, needed, trades = rebalance.plan(100_000, {}, T, 0.05, 50)
    assert needed and drift == 0.6
    assert trades == [("SGOV", "buy", 40_000.0), ("SPY", "buy", 60_000.0)]


def test_inside_band_no_trades():
    _, drift, needed, trades = rebalance.plan(100_000, {"SPY": 63_000, "SGOV": 37_000}, T, 0.05, 50)
    assert round(drift, 4) == 0.03 and not needed and trades == []


def test_outside_band_sells_first():
    _, _, needed, trades = rebalance.plan(100_000, {"SPY": 66_000, "SGOV": 34_000}, T, 0.05, 50)
    assert needed and trades[0] == ("SPY", "sell", 6_000.0) and trades[1] == ("SGOV", "buy", 6_000.0)


def test_force_and_min_trade():
    _, _, needed, trades = rebalance.plan(100_000, {"SPY": 60_020, "SGOV": 39_980}, T, 0.05, 50, force=True)
    assert needed and trades == []                       # differences under $50 are skipped


def test_non_target_holding_is_sold():
    _, _, needed, trades = rebalance.plan(100_000, {"SPY": 60_000, "SGOV": 30_000, "AAPL": 10_000}, T, 0.05, 50)
    assert needed and ("AAPL", "sell", 10_000.0) in trades and trades[0][1] == "sell"


def test_refuses_live_key(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("APCA_API_KEY_ID=AKLIVE123\nAPCA_API_SECRET_KEY=x\n")
    monkeypatch.setattr(rebalance, "ENV_FILES", [env])
    monkeypatch.delenv("APCA_API_KEY_ID", raising=False)
    monkeypatch.delenv("APCA_API_SECRET_KEY", raising=False)
    try:
        rebalance.keys()
        assert False, "should refuse"
    except SystemExit as e:
        assert "not a paper-trading key" in str(e)
