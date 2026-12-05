"""Integration replays of rebalance.run() against a fake paper API (simulated, not paper-observed).

Each test reproduces a defect found in the audit of 2026-12-05 (see paper/AUDIT.md) or checks a
full rebalance-then-rerun cycle.
"""
import csv
import sys
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebalance  # noqa: E402
from fake_alpaca import FakeAlpaca  # noqa: E402

P = {"SPY": 700.0, "SGOV": 100.0}
EXEC = Namespace(execute=True, force=False, queue=False)
QUEUE = Namespace(execute=True, force=False, queue=True)
FORCE = Namespace(execute=True, force=True, queue=False)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rebalance, "JOURNAL", tmp_path / "journal.csv")
    monkeypatch.setattr(rebalance.time, "sleep", lambda s: None)
    monkeypatch.setattr(rebalance, "FILL_TIMEOUT_S", 0)          # an order still open is reported at once


def rows():
    with rebalance.JOURNAL.open() as f:
        return list(csv.DictReader(f))


def drifted():
    """SPY 66% / SGOV 34%, no cash: outside the 5-point band."""
    return {"SPY": 66_000 / 700, "SGOV": 340.0}


def test_second_queued_run_places_no_duplicate_orders():
    api = FakeAlpaca(100_000, {}, P, is_open=False)
    assert rebalance.run(api, QUEUE) == "queued"
    assert len(api.submitted) == 2
    assert rebalance.run(api, QUEUE) == "open-orders"          # before the fix: 2 more buys queued
    assert len(api.submitted) == 2
    api.open_market()
    assert api.cash >= 0                                        # before the fix: cash -99,000 (margin)
    assert rows()[-1]["status"] == "open-orders" and "id=o1" in rows()[-1]["orders"]


def test_rejected_sell_is_journaled_not_crashed():
    api = FakeAlpaca(0, drifted(), P, script=["reject_submit"])
    assert rebalance.run(api, EXEC) == "errors"
    r = rows()[-1]
    assert r["status"] == "errors" and "sell SPY error" in r["orders"] and "skip buy SGOV" in r["orders"]
    assert api.cash == 0                                        # no buy without the sale's cash


def test_filled_sell_kept_in_journal_when_buy_is_rejected():
    api = FakeAlpaca(0, drifted(), P, script=["fill", "reject_submit"])
    assert rebalance.run(api, EXEC) == "errors"
    o = rows()[-1]["orders"]
    assert "sell SPY" in o and "filled id=o1" in o and "buy SGOV error" in o


def test_partial_sell_sizes_buy_from_actual_cash_and_rerun_waits():
    api = FakeAlpaca(0, drifted(), P, script=["partial", "fill"])
    assert rebalance.run(api, EXEC) == "partial"
    assert api.submitted[1] == ("SGOV", "buy", 2_500.0)         # $3,000 received - $500 buffer
    assert rebalance.run(api, FORCE) == "open-orders"           # the half-filled sell is still open
    assert len(api.submitted) == 2


def test_rejected_after_acceptance_marks_errors_and_skips_buy():
    api = FakeAlpaca(0, drifted(), P, script=["rejected"])
    assert rebalance.run(api, EXEC) == "errors"
    assert len(api.submitted) == 1 and "skip buy SGOV" in rows()[-1]["orders"]


def test_client_order_id_blocks_resubmission_of_same_order():
    cid = rebalance.client_id("SPY", "sell", "20261207")
    assert cid == "rb-20261207-SPY-sell"
    assert rebalance.session_of({"is_open": False, "next_open": "2026-12-07T09:30:00-05:00",
                                 "timestamp": "2026-12-05T16:00:00-05:00"}) == "20261207"
    api = FakeAlpaca(0, drifted(), P)
    api.order("SPY", "sell", notional=6000.0, client_order_id=cid)
    with pytest.raises(RuntimeError, match="422"):
        api.order("SPY", "sell", notional=6000.0, client_order_id=cid)


def test_full_rebalance_then_rerun_is_idempotent():
    api = FakeAlpaca(0, drifted(), P)
    assert rebalance.run(api, EXEC) == "executed"
    eq = api.equity()
    assert api.qty["SPY"] * 700 == pytest.approx(60_000) and api.qty["SGOV"] * 100 == pytest.approx(39_500)
    assert api.cash == pytest.approx(500)                       # the 0.5% cash buffer
    assert eq == pytest.approx(100_000)
    assert rebalance.run(api, EXEC) == "no-trade" and len(api.submitted) == 2
