"""Timing tests for H-015: calendar integrity, DST conversion, window membership, strategy masking.

Run: .venv-ft/bin/python -m pytest -q tests
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "user_data" / "strategies" / "hypotheses"))
import cpi_calendar as cc  # noqa: E402

UTC = dt.timezone.utc


def T(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC)


# ---------- calendar integrity ----------
def test_calendar_chain_announced_equals_actual():
    cal = cc.load_calendar()
    assert len(cal) == 38
    for prev, cur in zip(cal, cal[1:]):
        assert prev["next_release_announced"] == cur["release_date_et"], "schedule change or bad row"
        assert cur["announced_in_release"] == prev["release_date_et"]
        lead = cur["date"] - prev["date"]
        assert lead >= dt.timedelta(days=21)          # the date was public at least 3 weeks before


def test_calendar_utc_matches_new_york_rule_and_weekday():
    for r in cc.load_calendar():
        assert r["release_time_et"] == "08:30" and r["time_verified"].startswith("yes")
        assert r["R"] == cc.release_utc(r["date"])
        assert r["date"].weekday() < 5                 # a business day
        assert r["source_url"].endswith(r["date"].strftime("cpi_%m%d%Y.htm"))


@pytest.mark.parametrize("date,utc", [
    ("2021-11-10", "2021-11-10T13:30"),   # EST (after 2021-11-07 fall back)
    ("2022-03-10", "2022-03-10T13:30"),   # EST, 3 days before 2022-03-13 spring forward
    ("2022-04-12", "2022-04-12T12:30"),   # EDT
    ("2023-03-14", "2023-03-14T12:30"),   # EDT, 2 days after 2023-03-12 spring forward
    ("2023-11-14", "2023-11-14T13:30"),   # EST, 9 days after 2023-11-05 fall back
    ("2024-03-12", "2024-03-12T12:30"),   # EDT, 2 days after 2024-03-10 spring forward
])
def test_dst_conversion(date, utc):
    assert cc.release_utc(dt.date.fromisoformat(date)) == T(utc)


# ---------- window membership ----------
@pytest.mark.parametrize("R", [T("2022-04-12T12:30"), T("2022-03-10T13:30")])
def test_window_blocks_seven_decisions_both_dst_states(R):
    ds = cc.decision_times(R)
    assert len(ds) == 7
    assert ds[0] == R.replace(hour=12, minute=0) and ds[-1] == ds[0] + dt.timedelta(hours=24)
    assert all(cc.in_window(t, R) for t in ds)
    assert not cc.in_window(ds[0] - dt.timedelta(hours=4), R)   # 08:00Z same day: before R-4h
    assert not cc.in_window(ds[-1] + dt.timedelta(hours=4), R)  # 16:00Z next day: after R+24h


def test_window_edges_half_open():
    R = T("2022-04-12T12:30")
    assert cc.in_window(R - dt.timedelta(hours=4), R)
    assert not cc.in_window(R - dt.timedelta(hours=4, seconds=1), R)
    assert not cc.in_window(R + dt.timedelta(hours=24), R)


def test_real_windows_counts_and_exclusions():
    used, excluded = cc.real_windows()
    assert len(used) == 35
    assert excluded == [("2021-11-10", "outside tradable train range (warm-up or after train end)")]
    assert all(cc.TRADABLE_START <= cc.window(R)[0] - cc.CANDLE and cc.window(R)[1] <= cc.TRAIN_END for R in used)


def test_missing_candles_excludes_window():
    used, excluded = cc.real_windows(have_candles=lambda a, b: not (a <= T("2023-06-13T12:30") <= b))
    assert len(used) == 34 and ("2023-06-13", "missing 4h candles") in excluded


def test_placebos_same_weekday_and_local_time_no_overlap():
    used, _ = cc.real_windows()
    sets = cc.placebo_sets(used, n=20)
    assert sets == cc.placebo_sets(used, n=20)                         # reproducible with the seed
    real_w = [cc.window(R) for R in used]
    for s in sets:
        assert len(s) == len(used)
        for P in s:
            loc = P.astimezone(cc.NY)
            assert (loc.hour, loc.minute) == (8, 30)
            assert not any(cc.overlaps(cc.window(P), w) for w in real_w)
            assert cc.usable(P)[0]
        ws = sorted(cc.window(P) for P in s)
        assert all(not cc.overlaps(a, b) for a, b in zip(ws, ws[1:]))
    for s in sets:                                                      # weekday matches its own release
        assert sorted(P.astimezone(cc.NY).weekday() for P in s) == sorted(R.astimezone(cc.NY).weekday() for R in used)


# ---------- strategy masking ----------
def test_strategy_mask_uses_decision_time_not_candle_open():
    pytest.importorskip("freqtrade")
    import H015_CPIBlackout as h
    R = pd.Timestamp("2022-04-12T12:30Z")
    opens = pd.Series(pd.date_range("2022-04-12T00:00Z", periods=12, freq="4h"))
    m = h.blocked_mask(opens, [R])
    blocked_opens = list(opens[m])
    # decision = open + 4h must be in [08:30Z, 12:30Z next day): opens 08:00Z .. 08:00Z next day
    assert blocked_opens[0] == pd.Timestamp("2022-04-12T08:00Z")
    assert blocked_opens[-1] == pd.Timestamp("2022-04-13T08:00Z")
    assert len(blocked_opens) == 7


def test_strategy_only_drops_entries_never_exits(tmp_path, monkeypatch):
    pytest.importorskip("freqtrade")
    import H015_CPIBlackout as h
    f = tmp_path / "w.json"
    f.write_text('["2022-04-12T12:30:00Z"]')
    monkeypatch.setenv("H015_WINDOWS", str(f))
    df = pd.DataFrame({"date": pd.date_range("2022-04-11T00:00Z", periods=18, freq="4h")})
    df["close"], df["high"], df["low"], df["open"], df["volume"] = 1.0, 1.0, 1.0, 1.0, 1.0
    s = h.H015_CPIBlackout.__new__(h.H015_CPIBlackout)
    base = h._base.H001_DonchianTrend.__new__(h._base.H001_DonchianTrend)
    df["upper"], df["lower"] = 0.5, 2.0              # every candle signals entry AND exit
    a = base.populate_exit_trend(base.populate_entry_trend(df.copy(), {}), {})
    b = s.populate_exit_trend(s.populate_entry_trend(df.copy(), {}), {})
    assert (a["exit_long"] == b["exit_long"]).all()
    dropped = a["enter_long"].fillna(0) - b["enter_long"].fillna(0)
    assert int(dropped.sum()) == 7
