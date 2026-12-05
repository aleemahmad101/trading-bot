"""Exact, pre-registered definitions of the setups studied in round I1 (see ../RULES.md).

All detection runs on 5-minute regular-session bars built from 1-minute bars. A bar's values are known
at its close. Every event is stamped with the close time of the bar that completes it (`time` = bar
start + 5 min) and the response is measured from that bar's close forward, by clock time.

Event table columns: time (known at), start (event bar's start), day, setup, dir (+1 long / -1 short),
entry (close of the event bar), slot (5-minute slot of the event bar: 0 = 09:30).
"""
import numpy as np
import pandas as pd

BAR = pd.Timedelta("5min")
OPEN = pd.Timedelta("9h30min")
MIN_GAP = 0.0005        # FVG must be at least 0.05% of price (ES ~ 2.5 pts at 5,000): fixed, not tuned
LAST_START = "14:55"    # last event bar starts 14:55, known 15:00: a 30-60 min response fits the session
OR_END = "10:00"        # opening range = bars starting 09:30-09:55


def bars5(m1):
    """5-minute RTH bars per day from 1-minute RTH bars. Index = bar start time; `slot` = clock slot."""
    g = m1.groupby(m1.index.floor("5min"))
    b = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "volume": g["volume"].sum()})
    return add_slots(b)


def add_slots(b):
    b = b.copy()
    b["day"] = b.index.normalize()
    b["slot"] = ((b.index - b["day"] - OPEN) // BAR).astype(int)
    return b


def _ok(d):
    return d.index.time <= pd.Timestamp(LAST_START).time()


def fvgs(b):
    """All fair value gaps, per day (no gap spans two sessions); i-2, i-1, i are consecutive bars as listed.

    Bullish at bar i: low[i] > high[i-2], gap = [high[i-2], low[i]].
    Bearish at bar i: high[i] < low[i-2], gap = [high[i], low[i-2]].
    Size (top - bottom) must be >= MIN_GAP * close[i]. Formed (known) at the close of bar i.
    `formed` is the bar's position within the day.
    """
    out = []
    for day, d in b.groupby("day"):
        h, l, c = d["high"].to_numpy(), d["low"].to_numpy(), d["close"].to_numpy()
        for i in range(2, len(d)):
            if l[i] > h[i - 2] and l[i] - h[i - 2] >= MIN_GAP * c[i]:
                out.append((day, i, +1, h[i - 2], l[i]))
            elif h[i] < l[i - 2] and l[i - 2] - h[i] >= MIN_GAP * c[i]:
                out.append((day, i, -1, h[i], l[i - 2]))
    return pd.DataFrame(out, columns=["day", "formed", "dir", "bottom", "top"])


EVENT_COLS = ["time", "start", "day", "setup", "dir", "entry", "slot"]


def _frame(ev):
    return pd.DataFrame(ev, columns=EVENT_COLS)


def _event(d, j, setup, direction):
    row = d.iloc[j]
    return {"time": d.index[j] + BAR, "start": d.index[j], "day": row["day"], "setup": setup,
            "dir": direction, "entry": row["close"], "slot": int(row["slot"])}


def _closes_beyond(direction, close, bottom, top):
    """For a zone traded in `direction`, True if the close is past the far side (zone invalidated)."""
    return close < bottom if direction > 0 else close > top


def fvg_retest_events(b):
    """FVG: the first later bar in the same session that trades into the gap.

    Bullish gap: first bar j > formed with low[j] <= top. If that bar closes below bottom, the gap is
    invalidated instead (no FVG event; it may become an IFVG). Event dir = gap dir. Bearish mirrors.
    """
    ev = []
    days = dict(tuple(b.groupby("day")))
    for g in fvgs(b).itertuples():
        d = days[g.day]
        ok = _ok(d)
        for j in range(g.formed + 1, len(d)):
            touched = d["low"].iat[j] <= g.top if g.dir > 0 else d["high"].iat[j] >= g.bottom
            if touched:
                if not _closes_beyond(g.dir, d["close"].iat[j], g.bottom, g.top) and ok[j]:
                    ev.append(_event(d, j, "FVG", g.dir))
                break
    return _frame(ev)


def ifvg_events(b):
    """Inversion FVG: a gap closed through on its far side, then retested from the other side.

    Bullish gap broken at bar k (close[k] < bottom) becomes a bearish zone [bottom, top]; event at the
    first bar j > k with high[j] >= bottom, unless that bar closes above top (zone invalidated in turn).
    Event dir = -gap dir. Bearish mirrors.
    """
    ev = []
    days = dict(tuple(b.groupby("day")))
    for g in fvgs(b).itertuples():
        d = days[g.day]
        ok = _ok(d)
        k = next((j for j in range(g.formed + 1, len(d))
                  if _closes_beyond(g.dir, d["close"].iat[j], g.bottom, g.top)), None)
        if k is None:
            continue
        inv = -g.dir
        for j in range(k + 1, len(d)):
            touched = d["high"].iat[j] >= g.bottom if inv < 0 else d["low"].iat[j] <= g.top
            if touched:
                if not _closes_beyond(inv, d["close"].iat[j], g.bottom, g.top) and ok[j]:
                    ev.append(_event(d, j, "IFVG", inv))
                break
    return _frame(ev)


def sweep_events(b):
    """Liquidity sweep of a known level: a bar that opens on the level's original side, trades through
    it, and closes back on the original side.

    Levels: prior session's RTH high and low (dropped for the day if the session opens beyond them); today's
    opening-range (09:30-09:59) high and low, usable from 10:00. Low swept -> long; high swept -> short.
    The first bar that trades through a level ends it for the day: a sweep if it opened on the original
    side and closed back there, otherwise nothing (breakout, or a reclaim from the wrong side).
    """
    ev = []
    prev = None
    for day, d in b.groupby("day"):
        o, h, l, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
        levels = []
        if prev is not None:
            pdh, pdl = prev["high"].max(), prev["low"].min()
            if o[0] <= pdh:
                levels.append((pdh, -1, 0))
            if o[0] >= pdl:
                levels.append((pdl, +1, 0))
        n_or = int((d.index.time < pd.Timestamp(OR_END).time()).sum())
        if n_or:
            levels += [(h[:n_or].max(), -1, n_or), (l[:n_or].min(), +1, n_or)]
        ok = _ok(d)
        for lvl, direction, j0 in levels:
            for j in range(j0, len(d)):
                if direction > 0 and l[j] < lvl:
                    if o[j] >= lvl and c[j] > lvl and ok[j]:
                        ev.append(_event(d, j, "SWEEP", +1))
                    break
                if direction < 0 and h[j] > lvl:
                    if o[j] <= lvl and c[j] < lvl and ok[j]:
                        ev.append(_event(d, j, "SWEEP", -1))
                    break
        prev = d
    return _frame(ev)


def all_events(b):
    """All events; one per (bar, setup, direction): a bar that retests two gaps, or sweeps two levels,
    counts once."""
    parts = [fvg_retest_events(b), ifvg_events(b), sweep_events(b)]
    parts = [p for p in parts if len(p)]
    if not parts:
        return _frame([])
    e = pd.concat(parts, ignore_index=True).drop_duplicates(["start", "setup", "dir"])
    return e.sort_values(["time", "setup", "dir"]).reset_index(drop=True)


def close_grid(b):
    """Closes on a full (day x slot) grid; missing bars are NaN."""
    return b.pivot_table(index="day", columns="slot", values="close", aggfunc="last")


def forward(b, events, horizon, grid=None):
    """Signed forward return (bps) from the event bar's close to the close `horizon` slots
    (horizon x 5 min) later, same day. NaN if that bar is missing or past the session."""
    grid = close_grid(b) if grid is None else grid
    tgt = events["slot"].to_numpy() + horizon
    vals = np.full(len(events), np.nan)
    cols = {c: k for k, c in enumerate(grid.columns)}
    rows = {d: k for k, d in enumerate(grid.index)}
    arr = grid.to_numpy()
    for n, (day, t) in enumerate(zip(events["day"], tgt)):
        if t in cols:
            vals[n] = arr[rows[day], cols[t]]
    return pd.Series(events["dir"].to_numpy() * (vals / events["entry"].to_numpy() - 1) * 1e4, index=events.index)


def slot_baseline(b, horizon, grid=None):
    """Mean `horizon`-slot forward return (bps, long) from each clock slot, over the sample."""
    grid = close_grid(b) if grid is None else grid
    full = grid.reindex(columns=range(int(grid.columns.max()) + 1))
    fwd = (full.shift(-horizon, axis=1) / full - 1) * 1e4
    return fwd.mean(axis=0)
