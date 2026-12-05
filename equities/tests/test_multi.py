"""E3 multi-asset engine on synthetic data."""
import numpy as np
import pandas as pd
import pytest

from eq import cal, multi

DAYS = cal.sessions("2005-01-03", "2005-06-30")


def frame(values):
    return pd.DataFrame(values, index=DAYS[: len(next(iter(values.values())))])


def test_month_ends_are_last_sessions():
    me = multi.month_ends(DAYS)
    assert [str(d.date()) for d in me[:3]] == ["2005-01-31", "2005-02-28", "2005-03-31"]


def test_single_asset_no_cost_tracks_price_from_first_open():
    n = 40
    c = 100 * np.cumprod(np.full(n, 1.01))
    o = c / 1.005
    bt = multi.simulate(frame({"A": o}), frame({"A": c}), pd.Series(0.0, index=DAYS), [DAYS[0]], [[1.0]], 0)
    assert bt["equity"].to_numpy() == pytest.approx(c / o[0])
    assert bt["exposure"].to_numpy() == pytest.approx(1.0)


def test_all_tbills_accrue_cash_only():
    n = 30
    px = frame({"A": np.full(n, 50.0)})
    cash = pd.Series(0.0002, index=DAYS)
    bt = multi.simulate(px, px, cash, [DAYS[0]], [[0.0]], 5)
    assert bt["equity"].iloc[-1] == pytest.approx(1.0002 ** n)
    assert bt["traded"].sum() == 0


def test_cost_charged_on_entry_and_on_drift_correction():
    n = 30
    a = np.full(n, 10.0); a[10:] = 20.0                   # A doubles before the second fill
    b = np.full(n, 10.0)
    px = frame({"A": a, "B": b})
    fills = [DAYS[0], DAYS[20]]
    bt = multi.simulate(px, px, pd.Series(0.0, index=DAYS), fills, [[0.5, 0.5], [0.5, 0.5]], 10)
    e0 = 1 - 1e-3 * 1.0                                   # 10 bps on the whole entry
    assert bt["equity"].iloc[0] == pytest.approx(e0)
    e_open = e0 / 2 * 2 + e0 / 2                          # A doubled, B flat
    trade = abs(0.5 * e_open - e0) + abs(0.5 * e_open - e0 / 2)
    assert bt["equity"].iloc[20] == pytest.approx(e_open - 1e-3 * trade)
    assert bt["traded"].iloc[20] == pytest.approx(trade / e_open)


def test_weights_take_effect_at_fill_open_not_before():
    n = 30
    c = np.full(n, 100.0); c[19] = 50.0                   # crash at the close before the fill
    o = c.copy(); o[20] = 50.0; c[20:] = 50.0
    bt = multi.simulate(frame({"A": o}), frame({"A": c}), pd.Series(0.0, index=DAYS),
                        [DAYS[0], DAYS[20]], [[0.0], [1.0]], 0)
    assert bt["equity"].iloc[19] == pytest.approx(1.0)    # out of the market through the crash
    assert bt["equity"].iloc[-1] == pytest.approx(1.0)    # bought at the open after it


def test_trend_signal_strict_and_needs_ten_month_ends():
    idx = cal.sessions("2004-01-02", "2005-12-30")
    me = multi.month_ends(idx)
    close = pd.Series(100.0, index=idx)
    close.loc[me[11]] = 200.0                             # month 12 jumps; months 1-11 flat
    sig = multi.trend_signals(close.to_frame("A"))["A"]
    assert sig.iloc[:9].sum() == 0                        # fewer than 10 month-ends
    assert sig.iloc[9] == 0                               # equal to its average -> T-bills
    assert sig.iloc[11] == 1                              # strictly above


def test_trend_signal_has_no_lookahead():
    idx = cal.sessions("2004-01-02", "2007-12-31")
    rng = np.random.default_rng(3)
    close = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx))))}, index=idx)
    full = multi.trend_signals(close)
    for cut in ["2005-06-30", "2006-03-31", "2007-02-28"]:
        part = multi.trend_signals(close.loc[:cut])
        assert (part == full.loc[part.index]).all().all()
