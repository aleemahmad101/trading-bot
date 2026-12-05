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

    def open_orders(self):
        return self._req("GET", f"{TRADE_URL}/orders", params={"status": "open", "limit": 500})

    def order(self, sym, side, notional=None, qty=None, client_order_id=None):
        body = {"symbol": sym, "side": side, "type": "market", "time_in_force": "day"}
        if client_order_id:
            body["client_order_id"] = client_order_id      # Alpaca rejects a reused id: no double submit on retry
        if notional is not None:
            body["notional"] = f"{notional:.2f}"
        else:
            body["qty"] = str(qty)
        return self._req("POST", f"{TRADE_URL}/orders", json=body)

    def get_order(self, oid):
        return self._req("GET", f"{TRADE_URL}/orders/{oid}")

    def order_by_client_id(self, cid):
        return self._req("GET", f"{TRADE_URL}/orders:by_client_order_id", params={"client_order_id": cid})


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


FILL_TIMEOUT_S = 90


def wait_filled(api, oid, timeout=None):
    timeout = FILL_TIMEOUT_S if timeout is None else timeout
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


def session_of(clock):
    """The NYSE session an order is for: today's if the market is open, else the next one (ET date)."""
    return (clock["timestamp"] if clock["is_open"] else clock["next_open"])[:10].replace("-", "")


def client_id(sym, side, session):
    """One id per symbol, side and session. Alpaca refuses a reused id, so however many runs, retries or
    restarts try it, the broker accepts that order at most once. The amount is deliberately not part of
    the id: two runs can size the same intended order differently. A second rebalance of the same symbol
    and side in one session is therefore refused (journalled as `exists`)."""
    return f"rb-{session}-{sym}-{side}"


def find_order(api, cid):
    """The broker's order for this client id, or None if the broker has none or cannot be reached."""
    try:
        return api.order_by_client_id(cid)
    except Exception:                                   # noqa: BLE001 - any failure means "not confirmed"
        return None


def run(api, a):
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

    done = []
    status = "dry-run"
    try:
        if a.execute and trades:
            clock = api.clock()
            pending = api.open_orders()
            queue = not clock["is_open"] and a.queue and all(side == "buy" for _, side, _ in trades)
            if pending:
                # Positions do not include orders that have not filled yet, so the plan above would repeat them.
                status = "open-orders"
                done = [f"open {o['side']} {o['symbol']} {o['status']} id={o['id']}" for o in pending]
                print(f"{len(pending)} order(s) still open; no new orders placed. Re-run once they fill or are cancelled.")
            elif not clock["is_open"] and not queue:
                status = "market-closed"
                why = " (--queue only allowed when every trade is a buy)" if a.queue else ""
                print(f"Market is closed (next open {clock['next_open']}); no orders placed{why}.")
            else:
                status = "queued" if queue else "executed"
                session = session_of(clock)
                spent = 0.0                     # queued buys do not reduce reported cash until they fill
                for s, side, usd in trades:
                    if side == "buy":
                        cash = float(api.account()["cash"]) - (spent if queue else 0.0)
                        usd = min(usd, cash - CONFIG["cash_buffer"] * equity)
                        if usd < CONFIG["min_trade_usd"]:
                            print(f"  skip buy {s}: only ${cash:,.2f} cash")
                            done.append(f"skip buy {s} cash={cash:.2f}")
                            continue
                    cid = client_id(s, side, session)
                    note = ""
                    try:
                        if s in pos and side == "sell" and targets.get(s, 0) == 0:
                            o = api.order(s, side, qty=pos[s]["qty"], client_order_id=cid)   # close a non-target holding
                        elif api.asset(s).get("fractionable"):
                            o = api.order(s, side, notional=round(usd, 2), client_order_id=cid)
                        else:
                            q = math.floor(usd / api.last_price(s))
                            if q < 1:
                                continue
                            o = api.order(s, side, qty=q, client_order_id=cid)
                    except Exception as e:                  # noqa: BLE001 - rejected, or reply lost
                        o = find_order(api, cid)            # did the broker accept it anyway?
                        if o is None:
                            refused = "unresolved" if not isinstance(e, RuntimeError) else "error"
                            print(f"  {side} {s}: {refused.upper()} {e}")
                            done.append(f"{side} {s} {refused} cid={cid}: {str(e)[:120]}")
                            status = "errors"
                            continue
                        note = " exists" if "422" in str(e) else " reconciled"
                        usd = float(o.get("notional") or usd)
                    if side == "buy":
                        spent += usd
                    if not queue:
                        o = wait_filled(api, o["id"])
                    ok = o["status"] in (("filled",) if not queue else ("filled", "new", "accepted", "pending_new"))
                    if o["status"] in ("rejected", "canceled", "expired"):
                        status = "errors"
                    elif not ok and status != "errors":
                        status = "partial"              # still open (e.g. partly filled): the next run waits for it
                    print(f"  {side} {s}: {o['status']}, {o.get('filled_qty')} @ {o.get('filled_avg_price')}")
                    done.append(f"{side} {s} {o.get('filled_qty')}@{o.get('filled_avg_price')} {o['status']}{note} id={o['id']}")
        elif a.execute:
            status = "no-trade"
    finally:                                            # the journal is written even if an order call fails
        journal({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": status,
                 "equity": round(equity, 2), "cash": round(float(acct["cash"]), 2),
                 **{f"w_{s}": round(weights.get(s, 0.0), 4) for s in targets},
                 "drift": round(drift, 4), "orders": "; ".join(done)})
    return status


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true", help="place paper orders (default: dry run)")
    ap.add_argument("--force", action="store_true", help="rebalance to target even inside the band")
    ap.add_argument("--queue", action="store_true",
                    help="if the market is closed, queue the orders for the next open (buy-only plans)")
    return run(Alpaca(keys()), ap.parse_args(argv))


if __name__ == "__main__":
    main()
