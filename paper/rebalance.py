"""Fixed-allocation rebalancer for an Alpaca PAPER account. Never trades real money.

    python paper/rebalance.py              # dry run: shows holdings, drift and the orders it would place
    python paper/rebalance.py --execute    # places the orders in the paper account (market hours only)
    python paper/rebalance.py --execute --force   # rebalance to target even inside the band
    python paper/rebalance.py --execute --queue   # market closed: queue buy-only orders for the next open

Rule (config.json): hold the target weights; when any holding drifts `band` or more from its target
(as a share of total equity, cash included), trade everything back to target. Sells go first, then buys
sized to the cash actually available. Every run is appended to data/journal.csv.

Safety: the trading URL is hard-coded to Alpaca's paper endpoint, the key ID must be a paper key (PK...),
and the account number must be a paper account (PA...). Any mismatch stops the script before an order.
"""
import argparse
import csv
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text())
JOURNAL = ROOT / "data" / "journal.csv"
TRADE_URL = "https://paper-api.alpaca.markets/v2"
DATA_URL = "https://data.alpaca.markets/v2"
ENV_FILES = [ROOT / ".env", ROOT.parent / "intraday" / ".env"]


def keys():
    vals = {}
    for f in ENV_FILES:
        if f.exists():
            for line in f.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    vals.setdefault(k.strip(), v.strip())
    for k in ("APCA_API_KEY_ID", "APCA_API_SECRET_KEY"):
        vals[k] = os.environ.get(k) or vals.get(k)
    if not vals["APCA_API_KEY_ID"] or not vals["APCA_API_SECRET_KEY"]:
        sys.exit("Missing Alpaca keys: put APCA_API_KEY_ID and APCA_API_SECRET_KEY in paper/.env or intraday/.env.")
    if not vals["APCA_API_KEY_ID"].startswith("PK"):
        sys.exit("Refusing: this is not a paper-trading key (paper key IDs start with PK).")
    return {"APCA-API-KEY-ID": vals["APCA_API_KEY_ID"], "APCA-API-SECRET-KEY": vals["APCA_API_SECRET_KEY"]}


class Alpaca:
    def __init__(self, headers):
        import requests

        self.s = requests.Session()
        self.s.headers.update(headers)

    def _req(self, method, url, **kw):
        r = self.s.request(method, url, timeout=30, **kw)
        if not r.ok:
            raise RuntimeError(f"{method} {url.split('/v2')[-1]} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def account(self):
        return self._req("GET", f"{TRADE_URL}/account")

    def clock(self):
        return self._req("GET", f"{TRADE_URL}/clock")

    def positions(self):
        return self._req("GET", f"{TRADE_URL}/positions")

    def asset(self, sym):
        return self._req("GET", f"{TRADE_URL}/assets/{sym}")

    def last_price(self, sym):
        return float(self._req("GET", f"{DATA_URL}/stocks/{sym}/trades/latest", params={"feed": "iex"})["trade"]["p"])

    def order(self, sym, side, notional=None, qty=None):
        body = {"symbol": sym, "side": side, "type": "market", "time_in_force": "day"}
        if notional is not None:
            body["notional"] = f"{notional:.2f}"
        else:
            body["qty"] = str(qty)
        return self._req("POST", f"{TRADE_URL}/orders", json=body)

    def get_order(self, oid):
        return self._req("GET", f"{TRADE_URL}/orders/{oid}")


def plan(equity, holdings, targets, band, min_trade, force=False):
    """Pure rebalancing logic. Returns (weights, drift, needed, trades); trades = [(sym, side, usd)].

    holdings: {sym: market value}; weights are shares of total equity (cash included).
    """
    weights = {s: holdings.get(s, 0.0) / equity for s in set(targets) | set(holdings)}
    drift = max(abs(weights.get(s, 0.0) - targets.get(s, 0.0)) for s in weights)
    needed = force or drift >= band - 1e-9
    trades = []
    if needed:
        for s in sorted(weights):
            diff = targets.get(s, 0.0) * equity - holdings.get(s, 0.0)
            if abs(diff) >= min_trade:
                trades.append((s, "buy" if diff > 0 else "sell", abs(diff)))
        trades.sort(key=lambda t: t[1] != "sell")          # sells first
    return weights, drift, needed, trades


def wait_filled(api, oid, timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        o = api.get_order(oid)
        if o["status"] in ("filled", "canceled", "expired", "rejected"):
            return o
        time.sleep(2)
    return api.get_order(oid)


def journal(row):
    JOURNAL.parent.mkdir(exist_ok=True)
    new = not JOURNAL.exists()
    with JOURNAL.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="place paper orders (default: dry run)")
    ap.add_argument("--force", action="store_true", help="rebalance to target even inside the band")
    ap.add_argument("--queue", action="store_true",
                    help="if the market is closed, queue the orders for the next open (buy-only plans)")
    a = ap.parse_args()

    api = Alpaca(keys())
    acct = api.account()
    if not str(acct.get("account_number", "")).startswith("PA"):
        sys.exit("Refusing: the account is not a paper account.")
    equity, cash = float(acct["equity"]), float(acct["cash"])
    pos = {p["symbol"]: p for p in api.positions()}
    holdings = {s: float(p["market_value"]) for s, p in pos.items()}
    targets = CONFIG["targets"]
    weights, drift, needed, trades = plan(equity, holdings, targets, CONFIG["band"], CONFIG["min_trade_usd"], a.force)

    print(f"Paper account equity ${equity:,.2f}, cash ${cash:,.2f}")
    for s in sorted(weights):
        print(f"  {s:5s} ${holdings.get(s, 0):>12,.2f}  {weights[s]:6.1%}  (target {targets.get(s, 0):.0%})")
    print(f"  cash  ${cash:>12,.2f}  {cash / equity:6.1%}")
    print(f"Largest drift {drift:.1%} (band {CONFIG['band']:.0%}): "
          f"{'rebalance' if needed else 'no rebalance needed'}{' (forced)' if a.force else ''}")
    for s, side, usd in trades:
        print(f"  would {side} ${usd:,.2f} of {s}")

    clock = api.clock()
    done = []
    status = "dry-run"
    if a.execute and trades:
        queue = not clock["is_open"] and a.queue and all(side == "buy" for _, side, _ in trades)
        if not clock["is_open"] and not queue:
            status = "market-closed"
            why = " (--queue only allowed when every trade is a buy)" if a.queue else ""
            print(f"Market is closed (next open {clock['next_open']}); no orders placed{why}.")
        else:
            status = "queued" if queue else "executed"
            spent = 0.0                     # queued buys do not reduce reported cash until they fill
            for s, side, usd in trades:
                if side == "buy":
                    cash = float(api.account()["cash"]) - (spent if queue else 0.0)
                    usd = min(usd, cash - CONFIG["cash_buffer"] * equity)
                    if usd < CONFIG["min_trade_usd"]:
                        print(f"  skip buy {s}: only ${cash:,.2f} cash")
                        continue
                if s in pos and side == "sell" and targets.get(s, 0) == 0:
                    o = api.order(s, side, qty=pos[s]["qty"])                    # close a non-target holding
                elif api.asset(s).get("fractionable"):
                    o = api.order(s, side, notional=round(usd, 2))
                else:
                    q = math.floor(usd / api.last_price(s))
                    if q < 1:
                        continue
                    o = api.order(s, side, qty=q)
                if side == "buy":
                    spent += usd
                if not queue:
                    o = wait_filled(api, o["id"])
                print(f"  {side} {s}: {o['status']}, {o.get('filled_qty')} @ {o.get('filled_avg_price')}")
                done.append(f"{side} {s} {o.get('filled_qty')}@{o.get('filled_avg_price')} {o['status']}")
    elif a.execute:
        status = "no-trade"

    journal({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": status,
             "equity": round(equity, 2), "cash": round(float(acct["cash"]), 2),
             **{f"w_{s}": round(weights.get(s, 0.0), 4) for s in targets},
             "drift": round(drift, 4), "orders": "; ".join(done)})


if __name__ == "__main__":
    main()
