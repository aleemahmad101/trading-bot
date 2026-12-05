"""Round E3 data: SPY, EFA, IEF, GLD and ^IRX, fetched only up to 2014-12-31 and hash-checked.

    python -m eq.data_e3 fetch     # downloads to data/raw/e3/ (gitignored), writes data/manifest_e3.json
    python -m eq.data_e3 check     # verifies hashes

Nothing after END is ever requested from Yahoo, written or loaded. Yahoo's dividend adjustment scales all
pre-2015 prices of a fund by one constant for each later dividend, so returns inside the window carry no
information about later data.
"""
import hashlib
import json
import sys

import pandas as pd

from .data import ROOT

RAW = ROOT / "data" / "raw" / "e3"
MANIFEST = ROOT / "data" / "manifest_e3.json"
START, END = "2004-01-01", "2014-12-31"
TICKERS = {"SPY": "SPY", "EFA": "EFA", "IEF": "IEF", "GLD": "GLD", "IRX": "^IRX"}
SLEEVES = ["SPY", "EFA", "IEF", "GLD"]


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch():
    import yfinance as yf

    RAW.mkdir(parents=True, exist_ok=True)
    stop = (pd.Timestamp(END) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")      # Yahoo's end is exclusive
    manifest = {"fetched_at": pd.Timestamp.now("UTC").isoformat(timespec="seconds"),
                "source": "yfinance auto_adjust=True", "start": START, "end": END, "files": {}}
    for name, sym in TICKERS.items():
        d = yf.download(sym, start=START, end=stop, auto_adjust=True, progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)
        d = d.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
        d.index = pd.to_datetime(d.index).tz_localize(None)
        d.index.name = "date"
        d = d.dropna(subset=["close"]).loc[:END]
        path = RAW / f"{name}.csv"
        d.to_csv(path, float_format="%.6f")
        manifest["files"][name] = {"sha256": _sha(path), "rows": len(d),
                                   "first": str(d.index[0].date()), "last": str(d.index[-1].date())}
        print(f"{name}: {len(d)} rows {d.index[0].date()} -> {d.index[-1].date()}")
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")


def check():
    m = json.loads(MANIFEST.read_text())
    for name, info in m["files"].items():
        if _sha(RAW / f"{name}.csv") != info["sha256"]:
            raise RuntimeError(f"{name}.csv does not match manifest_e3.json")
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest()[:12]


def load():
    """(opens, closes, highs, lows, cash) on SPY's sessions; raises if any row is after END."""
    frames = {n: pd.read_csv(RAW / f"{n}.csv", index_col="date", parse_dates=True) for n in TICKERS}
    for n, f in frames.items():
        if f.index.max() > pd.Timestamp(END):
            raise AssertionError(f"{n} has data after {END}")
    idx = frames["SPY"].index
    pick = lambda col: pd.DataFrame({s: frames[s][col].reindex(idx) for s in SLEEVES})   # noqa: E731
    cash = frames["IRX"]["close"].reindex(idx).ffill() / 100.0 / 252.0
    return pick("open"), pick("close"), pick("high"), pick("low"), cash


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "fetch":
        fetch()
    print("e3 data hash", check())
