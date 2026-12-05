import numpy as np
import pandas as pd
import pytest

from eq import engine


def frame(n=300, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2000-01-03", periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    open_ = close * np.exp(rng.normal(0, 0.003, n))
    return pd.DataFrame({"open": open_, "close": close, "cash": 0.0001}, index=idx)


def test_buy_and_hold_matches_price_minus_one_cost():
    df = frame()
    bt = engine.returns(df, pd.Series(1.0, index=df.index), cost_bps=2)
    got = (1 + bt["r"]).prod()
    want = df["close"].iloc[-1] / df["open"].iloc[1] * (1 - 2e-4) * (1 + df["cash"].iloc[1]) ** 2   # cash on days 0 and 1 (overnight before entry)
    assert got == pytest.approx(want, rel=1e-9)


def test_weight_first_affects_next_session_only():
    df = frame()
    w = pd.Series(0.0, index=df.index)
    w.iloc[100] = 1.0                        # decided at close of day 100
    bt = engine.returns(df, w, cost_bps=0)
    assert bt["w"].iloc[100] == 0 and bt["w"].iloc[101] == 1 and bt["w"].iloc[102] == 0
    intra = df["close"].iloc[101] / df["open"].iloc[101] - 1
    assert bt["r"].iloc[101] == pytest.approx((1 + df["cash"].iloc[101]) * (1 + intra) - 1)


def test_oracle_on_same_day_close_cannot_profit():
    """A rule that 'knows' today's close-to-close move but trades tomorrow gets no edge from it."""
    df = frame(3000, seed=1)
    today = df["close"].pct_change()
    w = (today > 0).astype(float)
    future = (df["close"].shift(-1) / df["open"].shift(-1) - 1 > 0).astype(float)
    peek = engine.metrics(engine.returns(df, future, 0))["sharpe"]
    fair = engine.metrics(engine.returns(df, w, 0))["sharpe"]
    assert peek > 2 and abs(fair) < 1.5


def test_costs_charged_on_each_change():
    df = frame()
    w = pd.Series(np.tile([1.0, 0.0], len(df) // 2), index=df.index)
    a = (1 + engine.returns(df, w, 0)["r"]).prod()
    b = (1 + engine.returns(df, w, 10)["r"]).prod()
    trades = engine.returns(df, w, 10)["traded"].sum()
    assert b == pytest.approx(a * (1 - 1e-3) ** trades, rel=1e-6)


def test_lookahead_check_catches_centred_window():
    df = frame(600)
    honest = lambda d: (d["close"] > d["close"].rolling(20).mean()).astype(float)
    cheat = lambda d: (d["close"] > d["close"].rolling(21, center=True).mean()).astype(float)
    assert engine.lookahead_check(honest, df, df.index[300]) == []
    assert engine.lookahead_check(cheat, df, df.index[300]) != []


def test_bootstrap_p_detects_clear_edge_and_no_edge():
    rng = np.random.default_rng(3)
    n = 3000
    cash = pd.Series(0.0, index=range(n))
    b = pd.Series(rng.normal(0.0003, 0.01, n))
    same = engine.boot_p(b, b + rng.normal(0, 1e-6, n), cash)
    better = engine.boot_p(b * 0.5 + 0.0004, b, cash)
    assert 0.2 < same < 0.8 and better < 0.01


def test_random_timing_keeps_exposure_and_ranks_oracle_high():
    df = frame(2000, seed=5)
    start = df.index[500]
    nxt = (df["close"].shift(-1) / df["open"].shift(-1) - 1 > 0).astype(float)   # peeks: should beat random
    null = engine.random_timing(df, nxt, 0, start, n=200)
    real = (1 + engine.returns(df, nxt, 0)["r"].loc[start:]).prod() - 1
    assert real > np.percentile(null, 99)
    flat = pd.Series(0.3, index=df.index)
    nf = engine.random_timing(df, flat, 0, start, n=20)
    assert np.allclose(nf, nf[0])


def test_risk_cycles():
    w = pd.Series([0, 1, 1, 0, 0.6, 0.7, 0.4, 0.9, 0.2])
    assert engine.risk_cycles(w) == 3
