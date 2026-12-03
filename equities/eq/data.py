"""Daily data: fetch once, verify by hash on every load.

    python -m eq.data fetch     # downloads SPY, QQQ, ^IRX, ^VIX to data/raw/ and writes data/manifest.json
    python -m eq.data check     # verifies hashes
"""
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.json"
SPLITS = json.loads((ROOT / "splits.json").read_text())
TICKERS = {"SPY": "SPY", "QQQ": "QQQ", "IRX": "^IRX", "VIX": "^VIX"}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch():
    import yfinance as yf

    RAW.mkdir(parents=True, exist_ok=True)
    end = (pd.Timestamp(SPLITS["data_end"]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    manifest = {"fetched_at": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
                "source": "yfinance auto_adjust=True", "files": {}}
    for name, sym in TICKERS.items():
        d = yf.download(sym, start="1993-01-01", end=end, auto_adjust=True, progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        d = d.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
        d.index = pd.to_datetime(d.index).tz_localize(None)
        d.index.name = "date"
        d = d.dropna(subset=["close"])
        path = RAW / f"{name}.csv"
        d.to_csv(path, float_format="%.6f")
        manifest["files"][name] = {"sha256": _sha(path), "rows": len(d),
                                   "first": str(d.index[0].date()), "last": str(d.index[-1].date())}
        print(f"{name}: {len(d)} rows {d.index[0].date()} -> {d.index[-1].date()}")
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


def check():
    m = json.loads(MANIFEST.read_text())
    for name, info in m["files"].items():
        got = _sha(RAW / f"{name}.csv")
        if got != info["sha256"]:
            raise RuntimeError(f"{name}.csv does not match manifest (data changed). Re-fetch and commit the manifest.")
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()[:12]


def _read(name):
    return pd.read_csv(RAW / f"{name}.csv", index_col="date", parse_dates=True)


def load(ticker, end=None):
    """Price frame for `ticker` from data_start to `end` (inclusive), nothing later.

    Columns: open high low close volume, cash (daily T-bill return), vix (VIX close on day t, settles
    15 min after the equity close; fine because trades happen at the next open), spy_close (SPY close
    on day t, so rules can use S&P signals while trading another ticker).
    """
    px = _read(ticker)
    px = px.loc[SPLITS["data_start"]:SPLITS["data_end"]]
    irx = _read("IRX")["close"].reindex(px.index).ffill().bfill()
    px["cash"] = irx / 100.0 / 252.0
    px["vix"] = _read("VIX")["close"].reindex(px.index).ffill()
    px["spy_close"] = _read("SPY")["close"].reindex(px.index).ffill()
    if end is not None:
        px = px.loc[:end]
    return px


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "fetch":
        fetch()
    print("data hash", check())
