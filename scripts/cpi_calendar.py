"""CPI release calendar for H-015 (research/H-015_cpi_entry_blackout.md).

Pure functions only: no prices, no returns. Used by the strategy, the study and the tests.

Window rule: a new entry is blocked when its decision time t (close of the signal candle = open of the fill
candle) satisfies R - 4h <= t < R + 24h for a release time R in UTC.
"""
import csv
import datetime as dt
import json
import random
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
CAL = ROOT / "data" / "events" / "cpi_releases.csv"
NY = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
PRE = dt.timedelta(hours=4)
POST = dt.timedelta(hours=24)
CANDLE = dt.timedelta(hours=4)
TRADABLE_START = dt.datetime(2021, 11, 30, 4, tzinfo=UTC)   # first candle after the 121-candle warm-up
TRAIN_END = dt.datetime(2024, 11, 10, tzinfo=UTC)
PLACEBO_WEEKS = (-3, -2, -1, 1, 2, 3)
PLACEBO_SEED = 20261204
N_PLACEBO = 300


def release_utc(date_et: dt.date, hhmm: str = "08:30") -> dt.datetime:
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(date_et.year, date_et.month, date_et.day, h, m, tzinfo=NY).astimezone(UTC)


def load_calendar(path=CAL):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["date"] = dt.date.fromisoformat(r["release_date_et"])
        r["R"] = dt.datetime.fromisoformat(r["release_utc"].replace("Z", "+00:00"))
    return rows


def window(R):
    return (R - PRE, R + POST)


def in_window(t, R):
    a, b = window(R)
    return a <= t < b


def blocked(t, windows):
    return any(a <= t < b for a, b in windows)


def decision_times(R):
    """Decision times on the 4h grid (00,04,...,20 UTC) that fall inside the window of R."""
    a, b = window(R)
    t = a.replace(minute=0, second=0, microsecond=0)
    t -= dt.timedelta(hours=t.hour % 4)
    out = []
    while t < b:
        if t >= a:
            out.append(t)
        t += CANDLE
    return out


def overlaps(w1, w2):
    return w1[0] < w2[1] and w2[0] < w1[1]


def usable(R, have_candles=lambda a, b: True):
    """(ok, reason). Candles must exist from R-8h to R+24h (signal candle before the first decision)."""
    a, b = window(R)
    if a - CANDLE < TRADABLE_START or b > TRAIN_END:
        return False, "outside tradable train range (warm-up or after train end)"
    if not have_candles(R - 2 * CANDLE, R + POST):
        return False, "missing 4h candles"
    return True, ""


def real_windows(have_candles=lambda a, b: True, cal=None):
    cal = cal if cal is not None else load_calendar()
    used, excluded = [], []
    for r in cal:
        if not (dt.datetime(2021, 11, 10, tzinfo=UTC) <= r["R"] < TRAIN_END):
            continue                                               # not a train release at all
        if not r["time_verified"].startswith("yes"):
            excluded.append((r["release_date_et"], "time not verified")); continue
        ok, why = usable(r["R"], have_candles)
        (used if ok else excluded).append(r["R"] if ok else (r["release_date_et"], why))
    return used, excluded


def placebo_sets(real, n=N_PLACEBO, seed=PLACEBO_SEED, have_candles=lambda a, b: True):
    """n placebo window sets, one placebo per real release: same weekday and 08:30 New York time, +-1..3 weeks."""
    rng = random.Random(seed)
    real_w = [window(R) for R in real]
    sets = []
    for _ in range(n):
        chosen = []
        for R in real:
            d0 = R.astimezone(NY).date()
            cands = []
            for k in PLACEBO_WEEKS:
                P = release_utc(d0 + dt.timedelta(weeks=k))
                w = window(P)
                if not usable(P, have_candles)[0]:
                    continue
                if any(overlaps(w, x) for x in real_w) or any(overlaps(w, window(Q)) for Q in chosen):
                    continue
                cands.append(P)
            if not cands:
                raise RuntimeError(f"no placebo candidate for release {R}")
            chosen.append(rng.choice(cands))
        sets.append(sorted(chosen))
    return sets


def to_json(Rs, path):
    Path(path).write_text(json.dumps([R.strftime("%Y-%m-%dT%H:%M:%SZ") for R in Rs], indent=0))


def from_json(path):
    return [dt.datetime.fromisoformat(s.replace("Z", "+00:00")) for s in json.loads(Path(path).read_text())]
