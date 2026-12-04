import gzip

import numpy as np
import pandas as pd

from iq import data, setups, study


def day_bars(day, rows, drop=()):
    """5-minute bars from (open, high, low, close) rows starting 09:30; `drop` removes slots."""
    idx = pd.date_range(f"{day} 09:30", periods=len(rows), freq="5min")
    b = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)
    b["volume"] = 1.0
    b = b.drop(index=idx[list(drop)])
    return setups.add_slots(b)


FLAT = (100, 100.05, 99.95, 100)


def test_bars5_aggregates_minutes_and_slots():
    idx = pd.date_range("2020-01-02 09:30", periods=10, freq="1min")
    m1 = pd.DataFrame({"open": np.arange(10.0), "high": np.arange(10.0) + 1, "low": np.arange(10.0) - 1,
                       "close": np.arange(10.0) + 0.5, "volume": 1.0}, index=idx)
    b = setups.bars5(m1)
    assert list(b["open"]) == [0, 5] and list(b["high"]) == [5, 10] and list(b["low"]) == [-1, 4]
    assert list(b["close"]) == [4.5, 9.5] and list(b["slot"]) == [0, 1]


def test_slot_is_clock_time_when_a_bar_is_missing():
    b = day_bars("2020-01-02", [FLAT] * 10, drop=[2])
    assert b.loc["2020-01-02 10:00", "slot"] == 6


def test_bullish_fvg_retest_and_dedupe():
    rows = [FLAT, FLAT, (100, 100.10, 99.95, 100.08), (100.1, 100.4, 100.2, 100.35),
            (100.35, 100.5, 100.3, 100.45), (100.45, 100.5, 100.15, 100.2)] + [FLAT] * 10
    b = day_bars("2020-01-02", rows)
    g = setups.fvgs(b)
    first = g[(g["dir"] == 1) & (g["formed"] == 3)]
    assert first["bottom"].iat[0] == 100.05 and first["top"].iat[0] == 100.2     # high[1], low[3]
    assert len(g[(g["dir"] == 1) & (g["formed"] == 4)]) == 1                     # high[2] 100.10 < low[4] 100.30
    assert list(setups.fvg_retest_events(b).query("dir == 1")["slot"]) == [5, 5]   # both gaps, same bar
    e = setups.all_events(b).query("setup == 'FVG' and dir == 1")
    assert list(e["slot"]) == [5]                                                  # counted once
    assert e["time"].iat[0] == pd.Timestamp("2020-01-02 10:00")                    # known at bar close


def test_tiny_gap_ignored():
    rows = [FLAT, (100, 100.05, 99.95, 100.04), (100.05, 100.1, 100.06, 100.08)] + [FLAT] * 5
    assert setups.fvgs(day_bars("2020-01-02", rows)).empty


def test_ifvg_after_close_through_gap():
    rows = [FLAT, FLAT, (100, 100.10, 99.95, 100.08), (100.1, 100.4, 100.2, 100.35),
            (100.35, 100.36, 99.9, 99.95),         # touches and closes below the gap: invalidated
            (99.95, 100.0, 99.8, 99.85),
            (99.85, 100.12, 99.84, 100.05)] + [FLAT] * 10   # back up into the zone: IFVG short
    b = day_bars("2020-01-02", rows)
    assert setups.fvg_retest_events(b).query("dir == 1").empty
    e = setups.ifvg_events(b)
    assert len(e[(e["dir"] == -1) & (e["slot"] == 6)]) == 1


def test_ifvg_retest_that_closes_through_is_not_an_event():
    rows = [FLAT, FLAT, (100, 100.10, 99.95, 100.08), (100.1, 100.4, 100.2, 100.35),
            (100.35, 100.36, 99.9, 99.95), (99.95, 100.0, 99.8, 99.85),
            (99.85, 100.6, 99.84, 100.55)] + [FLAT] * 10    # back into the zone and closes above its top
    e = setups.ifvg_events(day_bars("2020-01-02", rows))
    assert e.empty or e[(e["dir"] == -1) & (e["slot"] == 6)].empty


def test_sweep_of_prior_day_low():
    d1 = day_bars("2020-01-02", [FLAT] * 78)                       # prior low 99.95
    rows = [(100, 100.02, 99.97, 100)] * 6 + [(100, 100.02, 99.90, 99.99)] + [FLAT] * 70
    e = setups.sweep_events(pd.concat([d1, day_bars("2020-01-03", rows)]))
    e = e[e["day"] == pd.Timestamp("2020-01-03")]
    assert (e["dir"] == 1).any() and e["slot"].min() == 6


def test_breakout_is_not_a_sweep():
    d1 = day_bars("2020-01-02", [FLAT] * 78)
    rows = [(100, 100.02, 99.97, 100)] * 6 + [(100, 100.0, 99.80, 99.85), (99.85, 100.0, 99.8, 99.99)] + [FLAT] * 70
    e = setups.sweep_events(pd.concat([d1, day_bars("2020-01-03", rows)]))
    assert e[(e["day"] == pd.Timestamp("2020-01-03")) & (e["dir"] == 1) & (e["slot"] < 12)].empty


def test_gap_down_reclaim_is_not_a_sweep():
    d1 = day_bars("2020-01-02", [FLAT] * 78)                       # prior low 99.95
    rows = [(99.7, 100.0, 99.6, 99.98)] + [(99.98, 100.02, 99.96, 100)] * 77   # opens below PDL, closes above
    e = setups.sweep_events(pd.concat([d1, day_bars("2020-01-03", rows)]))
    assert e[(e["day"] == pd.Timestamp("2020-01-03")) & (e["slot"] == 0)].empty


def test_no_events_after_cutoff():
    rows = [FLAT] * 70 + [(100, 100.10, 99.95, 100.08), (100.1, 100.4, 100.2, 100.35),
                          (100.35, 100.5, 100.3, 100.45), (100.45, 100.5, 100.15, 100.2), FLAT, FLAT]
    assert setups.fvg_retest_events(day_bars("2020-01-02", rows)).empty   # retest bar starts 15:35


def test_forward_uses_clock_time_and_nan_for_missing():
    rows = [(100, 100, 100, 100 + k * 0.1) for k in range(20)]
    b = day_bars("2020-01-02", rows, drop=[8])
    ev = pd.DataFrame({"day": [pd.Timestamp("2020-01-02")] * 2, "slot": [0, 2], "dir": [1, -1],
                       "entry": [100.0, 100.2]})
    r = setups.forward(b, ev, 6)
    assert np.isclose(r.iat[0], (100.6 / 100 - 1) * 1e4) and np.isnan(r.iat[1])   # slot 8 missing


def random_days(n, seed=3):
    rng = np.random.default_rng(seed)
    frames = []
    for day in pd.bdate_range("2020-01-02", periods=n):
        c = 100 + np.cumsum(rng.normal(0, 0.08, 78))
        o = np.r_[c[0], c[:-1]]
        hi = np.maximum(o, c) + rng.uniform(0, 0.06, 78)
        lo = np.minimum(o, c) - rng.uniform(0, 0.06, 78)
        frames.append(day_bars(day.date(), list(zip(o, hi, lo, c))))
    return pd.concat(frames)


def test_no_lookahead_truncation():
    b = random_days(15)
    full = setups.all_events(b)
    assert len(full) > 20
    for cut in b.index[[300, 600, 900]]:
        part = setups.all_events(b.loc[:cut])
        assert part.equals(full[full["start"] <= cut].reset_index(drop=True))


def test_holm_and_boot():
    assert np.allclose(study.holm(np.array([0.01, 0.04, 0.03])), [0.03, 0.06, 0.06])
    day = np.repeat(np.arange(200), 3)
    pos = np.tile([-1, 1, 0.5], 200) + 0.0
    assert study.boot_p(pos, day) < 0.01
    assert study.boot_p(pos, day, hurdle=0.5) > 0.3            # mean is ~0.17: not above a 0.5 hurdle
    assert study.boot_p(np.tile([-1, 1, 0.0], 200), day) > 0.3
    assert study.boot_p(np.array([]), np.array([])) == 1.0


def _write(path, df):
    with gzip.open(path, "wb") as f:
        f.write(df.to_csv(index=False).encode())


def test_load_dedupes_overlap_and_cuts_early_close(tmp_path, monkeypatch):
    def frame(start, n):
        ts = pd.date_range(start, periods=n, freq="1min", tz="UTC")
        return pd.DataFrame({"ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "open": 1.0, "high": 1.0, "low": 1.0,
                             "close": 1.0, "volume": 1, "trades": 1, "vwap": 1.0})
    a = frame("2018-11-23 14:30", 480)          # 09:30-17:29 ET on an early-close day
    b_ = frame("2018-11-23 16:00", 60)          # overlaps the first file
    monkeypatch.setattr(data, "RAW", tmp_path)
    monkeypatch.setitem(data.SPLITS, "data_start", "2016-01-04")
    _write(tmp_path / "SPY_2018.csv.gz", a)
    _write(tmp_path / "SPY_2019.csv.gz", b_)
    d = data.load("SPY", rth=True)
    assert d.index.is_monotonic_increasing and not d.index.duplicated().any()
    assert d.index.max() == pd.Timestamp("2018-11-23 12:59") and len(d) == 210
