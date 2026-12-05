"""Concurrency and lost-reply replays of rebalance.run() (simulated, not broker-observed).

1. Two invocations both pass the open-order check before either submits.
2. The broker accepts an order but the client times out before receiving its id; the run, a retry
   or a restart must reconcile the original order instead of placing a second one.
Each intended order (symbol, side, session) must be accepted at most once, and the journal must
show its final or unresolved status.
"""
import csv
import sys
from argparse import Namespace
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebalance  # noqa: E402
from fake_alpaca import FakeAlpaca, Stale  # noqa: E402

P = {"SPY": 700.0, "SGOV": 100.0}
EXEC = Namespace(execute=True, force=False, queue=False)
QUEUE = Namespace(execute=True, force=False, queue=True)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(rebalance, "JOURNAL", tmp_path / "journal.csv")
    monkeypatch.setattr(rebalance.time, "sleep", lambda s: None)
    monkeypatch.setattr(rebalance, "FILL_TIMEOUT_S", 0)


def rows():
    with rebalance.JOURNAL.open() as f:
        return list(csv.DictReader(f))


def accepted(api):
    """Orders the broker accepted, by (symbol, side)."""
    return Counter((o["symbol"], o["side"]) for o in api.orders.values())


def snapshot(api):
    return api.account(), api.positions(), api.open_orders()


def drifted():
    return {"SPY": 66_000 / 700, "SGOV": 340.0}


def test_two_queued_runs_that_both_saw_no_open_orders():
    api = FakeAlpaca(100_000, {}, P, is_open=False)
    snap = snapshot(api)                                   # run B looks before run A submits
    rebalance.run(api, QUEUE)
    rebalance.run(Stale(api, *snap), QUEUE)
    assert accepted(api) == {("SGOV", "buy"): 1, ("SPY", "buy"): 1}
    api.open_market()
    assert api.cash >= 0
    b = rows()[-1]
    assert "id=o1" in b["orders"] and "id=o2" in b["orders"]  # run B journals the orders it found


def test_two_runs_at_the_open_that_both_saw_no_open_orders():
    api = FakeAlpaca(0, drifted(), P)
    snap = snapshot(api)
    rebalance.run(api, EXEC)
    rebalance.run(Stale(api, *snap), EXEC)
    assert accepted(api) == {("SPY", "sell"): 1, ("SGOV", "buy"): 1}
    assert api.cash == pytest.approx(500)


def test_accepted_order_whose_reply_was_lost_is_reconciled_in_the_same_run():
    api = FakeAlpaca(0, drifted(), P, script=["accept_timeout", "fill"])
    rebalance.run(api, EXEC)                               # before the fix: TimeoutError escapes
    assert accepted(api) == {("SPY", "sell"): 1, ("SGOV", "buy"): 1}
    o = rows()[-1]["orders"]
    assert "sell SPY" in o and "filled reconciled id=o1" in o  # the original order, found by its client id
    assert api.submitted[1] == ("SGOV", "buy", 5_500.0)   # buy sized from the cash the sale produced


def test_restart_after_lost_reply_waits_for_the_queued_original():
    api = FakeAlpaca(100_000, {}, P, is_open=False, script=["accept_timeout"])
    rebalance.run(api, QUEUE)
    first = rows()[-1]
    assert "SGOV" in first["orders"] and "id=o1" in first["orders"]
    rebalance.run(api, QUEUE)                              # a restart: the open-order check holds it
    assert accepted(api)[("SGOV", "buy")] == 1 and rows()[-1]["status"] == "open-orders"


def test_lost_reply_and_broker_has_no_order_is_journaled_unresolved():
    api = FakeAlpaca(0, drifted(), P, script=["accept_timeout"])
    api.order_by_client_id = lambda cid: (_ for _ in ()).throw(TimeoutError("lookup timed out"))
    rebalance.run(api, EXEC)
    r = rows()[-1]
    assert r["status"] == "errors" and "unresolved" in r["orders"]


def test_retry_of_the_same_intent_later_that_session_is_refused_and_reconciled():
    api = FakeAlpaca(0, drifted(), P)
    rebalance.run(api, EXEC)
    api.prices["SPY"] = 900.0                              # drifts out of band again within the same session
    rebalance.run(api, EXEC)
    assert accepted(api) == {("SPY", "sell"): 1, ("SGOV", "buy"): 1}
    assert "exists" in rows()[-1]["orders"]
