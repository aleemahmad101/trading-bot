"""Data-quality report for every split. Computes nothing about the setups (RULES.md, Data).

    python -m iq.quality

Per symbol and year: sessions, share of sessions with all 390 regular-session minutes, and how far the
last regular-session close is from the daily close in ../equities (both split/dividend adjusted, by
different vendors, so small differences are expected; anything large means a price-scale problem).
The last regular-session bar starts 15:59, so its close is not the 16:00 closing auction: a few bps of
difference is normal. `short_sessions` counts sessions under 300 minutes (early closes or holes).
"""
import sys
from pathlib import Path

import pandas as pd

from . import data

EQ_RAW = Path(__file__).resolve().parents[2] / "equities" / "data" / "raw"


def report(sym):
    m1 = data.load(sym, rth=True)
    day = m1.index.normalize()
    per_day = m1.groupby(day).size()
    close = m1["close"].groupby(day).last()
    daily = pd.read_csv(EQ_RAW / f"{sym}.csv", index_col="date", parse_dates=True)["close"]
    both = pd.concat([close, daily], axis=1, keys=["alpaca", "yahoo"], sort=True).dropna()
    dev = (both["alpaca"] / both["yahoo"] - 1).abs() * 1e4
    rows = []
    for y, idx in per_day.groupby(per_day.index.year).groups.items():
        d = dev[dev.index.year == y]
        rows.append({"year": y, "sessions": len(idx), "full_390": f"{(per_day[idx] >= 390).mean():.1%}",
                     "median_bars": int(per_day[idx].median()), "close_dev_med_bps": round(d.median(), 1),
                     "close_dev_max_bps": round(d.max(), 1), "days_dev_over_50bps": int((d > 50).sum()),
                     "short_sessions": int((per_day[idx] < 300).sum())})   # unlisted early closes / data holes
    return pd.DataFrame(rows).set_index("year")


if __name__ == "__main__":
    print("data hash", data.check())
    for s in data.SYMBOLS:
        print(f"\n{s}\n{report(s).to_string()}")
    sys.exit(0)
