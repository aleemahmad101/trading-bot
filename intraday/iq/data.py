"""1-minute SPY/QQQ bars from Alpaca (stand-ins for ES/NQ). Fetch once, verify by hash on every load.

    python -m iq.data fetch     # needs intraday/.env with Alpaca paper keys; writes data/raw/ and data/manifest.json
    python -m iq.data check     # verifies hashes

Source: Alpaca market data v2, feed=sip (consolidated tape; free plan allows SIP history older than
15 minutes), adjustment=all (splits and dividends), timeframe 1Min, all sessions (04:00-20:00 ET).
"""
import gzip
import hashlib
import io
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.json"
SPLITS = json.loads((ROOT / "splits.json").read_text())
SYMBOLS = ["SPY", "QQQ"]
URL = "https://data.alpaca.markets/v2/stocks/bars"
TZ = "America/New_York"
# NYSE 13:00 early closes, 2016-2026 (known in advance). Bars after 12:59 on these days are thin
# after-hours prints and are dropped from the regular session.
EARLY_CLOSES = ["2016-11-25", "2017-07-03", "2017-11-24", "2018-07-03", "2018-11-23", "2018-12-24",
                "2019-07-03", "2019-11-29", "2019-12-24", "2020-11-27", "2020-12-24", "2021-11-26",
                "2022-11-25", "2023-07-03", "2023-11-24", "2024-07-03", "2024-11-29", "2024-12-24",
                "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24"]


def _keys():
    env = ROOT / ".env"
    vals = dict(os.environ)
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals.setdefault(k.strip(), v.strip())
    kid, sec = vals.get("APCA_API_KEY_ID"), vals.get("APCA_API_SECRET_KEY")
    if not kid or not sec:
        sys.exit("Missing Alpaca keys: copy intraday/.env.example to intraday/.env and fill it in.")
    return {"APCA-API-KEY-ID": kid, "APCA-API-SECRET-KEY": sec}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fetch_year(sess, headers, sym, year):
    import requests

    # Non-overlapping windows: [Jan 1 05:00Z, next Jan 1 05:00Z) = New York midnight to midnight (EST in winter).
    start = max(pd.Timestamp(f"{year}-01-01"), pd.Timestamp(SPLITS["data_start"]))
    end = min(pd.Timestamp(f"{year + 1}-01-01"), pd.Timestamp(SPLITS["data_end"]) + pd.Timedelta(days=1))
    params = {"symbols": sym, "timeframe": "1Min", "start": start.strftime("%Y-%m-%dT05:00:00Z"),
              "end": end.strftime("%Y-%m-%dT04:59:59Z"),
              "limit": 10000, "adjustment": "all", "feed": "sip"}
    rows = []
    while True:
        for attempt in range(5):
            try:
                r = sess.get(URL, headers=headers, params=params, timeout=60)
            except requests.RequestException:
                time.sleep(15 * (attempt + 1))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            raise RuntimeError("rate limited or server errors 5 times in a row; try again later")
        j = r.json()
        rows += (j.get("bars") or {}).get(sym) or []
        token = j.get("next_page_token")
        time.sleep(0.35)                      # stay well under the free plan's 200 requests/minute
        if not token:
            break
        params["page_token"] = token
    d = pd.DataFrame(rows).rename(columns={"t": "ts", "o": "open", "h": "high", "l": "low", "c": "close",
                                           "v": "volume", "n": "trades", "vw": "vwap"})
    return d[["ts", "open", "high", "low", "close", "volume", "trades", "vwap"]]


def fetch():
    import requests

    headers = _keys()
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = {"fetched_at": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
                "source": "Alpaca v2 bars, feed=sip, adjustment=all, 1Min", "files": {}}
    first, last = pd.Timestamp(SPLITS["data_start"]).year, pd.Timestamp(SPLITS["data_end"]).year
    with requests.Session() as sess:
        for sym in SYMBOLS:
            for year in range(first, last + 1):
                d = _fetch_year(sess, headers, sym, year)
                path = RAW / f"{sym}_{year}.csv.gz"
                buf = io.BytesIO()
                with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:   # mtime=0: same bytes -> same hash
                    gz.write(d.to_csv(index=False).encode())
                path.write_bytes(buf.getvalue())
                manifest["files"][path.name] = {"sha256": _sha(path), "rows": len(d),
                                                "first": d["ts"].iloc[0] if len(d) else None,
                                                "last": d["ts"].iloc[-1] if len(d) else None}
                print(f"{sym} {year}: {len(d):,} bars")
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


def check():
    m = json.loads(MANIFEST.read_text())
    for name, info in m["files"].items():
        if _sha(RAW / name) != info["sha256"]:
            raise RuntimeError(f"{name} does not match manifest (data changed). Re-fetch and commit the manifest.")
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()[:12]


def load(sym, end=None, rth=True):
    """1-minute bars for `sym`, index = bar start in New York time (tz-naive), nothing after `end` (a date).

    rth=True keeps the regular session only (bars starting 09:30-15:59, or -12:59 on early-close days).
    """
    files = sorted(RAW.glob(f"{sym}_*.csv.gz"))
    if end is not None:
        files = [f for f in files if int(f.stem.split("_")[1].split(".")[0]) <= pd.Timestamp(end).year]
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    d.index = pd.to_datetime(d.pop("ts"), utc=True).dt.tz_convert(TZ).dt.tz_localize(None)
    d.index.name = "time"
    d = d[~d.index.duplicated(keep="first")].sort_index()
    d = d.loc[SPLITS["data_start"]:]
    if end is not None:
        d = d.loc[: pd.Timestamp(end) + pd.Timedelta(hours=23, minutes=59)]
    if rth:
        t = d.index.time
        d = d[(t >= pd.Timestamp("09:30").time()) & (t <= pd.Timestamp("15:59").time())]
        early = d.index.normalize().isin(pd.DatetimeIndex(EARLY_CLOSES))
        d = d[~(early & (d.index.time > pd.Timestamp("12:59").time()))]
    return d


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "fetch":
        fetch()
    print("data hash", check())
