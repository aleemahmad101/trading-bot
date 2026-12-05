"""Benchmark simulation and gap attribution in paper/compare.py (synthetic data)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compare  # noqa: E402

T = {"SPY": 0.6, "SGOV": 0.4}
BARS = {"d1": {"SPY": (100.0, 99.0), "SGOV": (50.0, 50.0)},
        "d2": {"SPY": (99.0, 110.0), "SGOV": (50.0, 50.01)}}


def test_benchmark_holds_exact_weights_from_first_open():
    p = compare.simulate(100_000, T, 0.05, BARS, {}, "d1")
    assert p["d1"]["shares"] == {"SPY": 600.0, "SGOV": 800.0}
    assert p["d2"]["equity"] == pytest.approx(600 * 110 + 800 * 50.01)


def test_band_breach_rebalances_at_next_open():
    bars = {**BARS, "d2": {"SPY": (99.0, 150.0), "SGOV": (50.0, 50.0)},
            "d3": {"SPY": (150.0, 150.0), "SGOV": (50.0, 50.0)}}
    p = compare.simulate(100_000, T, 0.05, bars, {}, "d1")
    assert p["d2"]["rebalance_next_open"] and p["d3"]["weights"]["SPY"] == pytest.approx(0.6)


def test_attribution_sums_to_gap_and_isolates_each_cause():
    # paper buys SGOV at open, SPY 1% above open, and keeps $500 back
    fills = [{"day": "d1", "symbol": "SGOV", "side": "buy", "qty": 800.0, "price": 50.0},
             {"day": "d1", "symbol": "SPY", "side": "buy", "qty": 59_500 / 101.0, "price": 101.0}]
    flows = [{"day": "d1", "type": "JNLC", "amount": 100_000.0}]
    paper = compare.paper_path(fills, flows, BARS, "d1")
    bench = compare.simulate(100_000, T, 0.05, BARS, {}, "d1")
    a = compare.attribute(fills, bench, paper, BARS, T, 100_000, "d1")
    assert a["execution"] + a["cash_and_sizing"] + a["rebalance_timing_and_other"] == pytest.approx(a["gap"])
    assert a["execution"] == pytest.approx((59_500 / 101 - 59_500 / 100) * 110)
    assert a["cash_and_sizing"] == pytest.approx(-500 / 100 * 110 + 500)
    assert a["rebalance_timing_and_other"] == pytest.approx(0, abs=1e-9) and a["single_entry_exact"]
