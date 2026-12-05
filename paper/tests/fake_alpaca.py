"""Deterministic stand-in for the Alpaca paper API, for integration replays of rebalance.run().

It models what the rebalancer relies on: cash, positions marked at a fixed price, the market clock,
open orders, and fills. Scripted behaviour per order (`script`): "fill" (default), "partial" (fills
`partial_frac` of it and stays open), "reject_submit" (HTTP 403 at submission), "rejected" (accepted,
then rejected), "pending" (accepted, never fills: e.g. queued while the market is closed),
"accept_timeout" (the broker accepts and processes the order, but the client never gets the reply).
`Stale(api, ...)` replays an earlier account/positions/open-orders snapshot, to interleave two runs.
"""
import itertools


class FakeAlpaca:
    def __init__(self, cash, positions, prices, is_open=True, script=None, partial_frac=0.5):
        self.cash = float(cash)
        self.qty = dict(positions)                  # sym -> shares
        self.prices = dict(prices)
        self.is_open = is_open
        self.script = list(script or [])
        self.partial_frac = partial_frac
        self.orders = {}
        self.submitted = []
        self._ids = itertools.count(1)

    # --- read endpoints -------------------------------------------------------
    def equity(self):
        return self.cash + sum(q * self.prices[s] for s, q in self.qty.items())

    def account(self):
        return {"account_number": "PA-FAKE", "equity": f"{self.equity():.2f}", "cash": f"{self.cash:.2f}"}

    def clock(self):
        return {"is_open": self.is_open, "next_open": "2026-12-07T09:30:00-05:00",
                "timestamp": "2026-12-07T10:30:00-05:00" if self.is_open else "2026-12-05T16:00:00-05:00"}

    def positions(self):
        return [{"symbol": s, "qty": str(q), "market_value": f"{q * self.prices[s]:.2f}"}
                for s, q in self.qty.items() if q > 0]

    def asset(self, sym):
        return {"fractionable": True}

    def last_price(self, sym):
        return self.prices[sym]

    def open_orders(self):
        return [dict(o) for o in self.orders.values() if o["status"] in ("new", "accepted", "partially_filled")]

    def get_order(self, oid):
        return dict(self.orders[oid])

    def order_by_client_id(self, cid):
        for o in self.orders.values():
            if o["client_order_id"] == cid:
                return dict(o)
        raise RuntimeError("GET /orders:by_client_order_id -> 404: order not found")

    # --- order entry ----------------------------------------------------------
    def order(self, sym, side, notional=None, qty=None, client_order_id=None):
        if client_order_id and any(o["client_order_id"] == client_order_id for o in self.orders.values()):
            raise RuntimeError("POST /orders -> 422: client_order_id must be unique")
        how = self.script.pop(0) if self.script else "fill"
        if how == "reject_submit":
            raise RuntimeError("POST /orders -> 403: insufficient qty available for order")
        oid = f"o{next(self._ids)}"
        px = self.prices[sym]
        want = float(qty) if qty is not None else float(notional) / px
        o = {"id": oid, "client_order_id": client_order_id, "symbol": sym, "side": side, "notional": notional,
             "status": "accepted", "filled_qty": "0", "filled_avg_price": None, "want": want}
        self.orders[oid] = o
        self.submitted.append((sym, side, round(want * px, 2)))
        if how == "fill" and self.is_open:
            self._fill(o, want)
            o["status"] = "filled"
        elif how == "partial" and self.is_open:
            self._fill(o, want * self.partial_frac)
            o["status"] = "partially_filled"
        elif how == "rejected":
            o["status"] = "rejected"
        elif how == "accept_timeout":
            if self.is_open:
                self._fill(o, want)
                o["status"] = "filled"
            raise TimeoutError("POST /orders: read timed out")
        return dict(o)

    def _fill(self, o, q):
        sgn = 1 if o["side"] == "buy" else -1
        px = self.prices[o["symbol"]]
        self.qty[o["symbol"]] = self.qty.get(o["symbol"], 0.0) + sgn * q
        self.cash -= sgn * q * px
        o["filled_qty"] = f"{q:.9f}"
        o["filled_avg_price"] = f"{px:.2f}"

    def open_market(self):
        """Market opens: every queued order fills in full at the current price."""
        self.is_open = True
        for o in self.orders.values():
            if o["status"] == "accepted":
                self._fill(o, o["want"])
                o["status"] = "filled"


class Stale:
    """Wraps a FakeAlpaca; the first account/positions/open_orders reads return a snapshot taken earlier.

    Models a second run that took its snapshot (and passed the open-order check) before the first run
    submitted anything. Later reads, such as the cash read used to size each buy, are live.
    """

    def __init__(self, api, account, positions, open_orders):
        self._api = api
        self._snap = {"account": [account], "positions": [positions], "open_orders": [open_orders]}

    def __getattr__(self, name):
        if name in self._snap and self._snap[name]:
            v = self._snap[name].pop(0)
            return lambda: v
        return getattr(self._api, name)
