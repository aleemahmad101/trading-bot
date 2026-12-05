"""Paper account vs a simulated 60/40 from the same start date and balance. Read-only: places no orders.

    .venv/bin/python paper/compare.py            # prints the report, writes data/compare_report.json

Benchmark convention (frozen 2026-12-05):
- Starts with the account's deposits before its first fill, invested at the IEX open of the session of
  the first fill, at exactly the target weights, fractional shares, no cash, no fees.
- Rebalances to target with the same band (config.json) checked at every session's close and traded at
  the next session's open, at the open price, with no costs.
- Dividends are credited as cash on the pay date, at the per-share amount the paper account received,
  and are reinvested only at the next rebalance (the same as the paper account).
- Both sides are marked at the same IEX daily close. Alpaca's own position marks are reported
  separately.

Attribution of the gap (paper - benchmark), exact by construction:
- execution: shares lost or gained by filling away from the session open, marked at the latest close
- cash and sizing: notional traded differs from the benchmark's (cash buffer, rounding), plus residual
  cash, fees and dividends
- rebalance timing and other: whatever remains (the two sides rebalanced on different days)
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import rebalance  # noqa: E402

OUT = ROOT / "data" / "compare_report.json"


def simulate(deposit, targets, band, bars, divs_per_share, start_day):
    """Benchmark path. bars: {day: {sym: (open, close)}} in session order. Returns {day: state}."""
    days = [d for d in sorted(bars) if d >= start_day]
    sh = {s: targets[s] * deposit / bars[days[0]][s][0] for s in targets}
    cash, path, pending = 0.0, {}, False
    for d in days:
        if pending:                                     # band breached at yesterday's close: trade at today's open
            eq = cash + sum(sh[s] * bars[d][s][0] for s in sh)
            sh = {s: targets[s] * eq / bars[d][s][0] for s in targets}
            cash, pending = 0.0, False
        cash += sum(sh[s] * divs_per_share.get((d, s), 0.0) for s in sh)
        eq = cash + sum(sh[s] * bars[d][s][1] for s in sh)
        w = {s: sh[s] * bars[d][s][1] / eq for s in sh}
        pending = max(abs(w[s] - targets[s]) for s in targets) >= band - 1e-9
        path[d] = {"equity": eq, "cash": cash, "shares": dict(sh), "weights": w, "rebalance_next_open": pending}
    return path


def paper_path(fills, cash_flows, bars, start_day):
    """Paper account rebuilt from its fills and cash activities, marked at the same closes."""
    days = [d for d in sorted(bars) if d >= start_day]
    path = {}
    for d in days:
        sh, cash = defaultdict(float), 0.0
        for f in fills:
            if f["day"] <= d:
                sgn = 1 if f["side"] == "buy" else -1
                sh[f["symbol"]] += sgn * f["qty"]
                cash -= sgn * f["qty"] * f["price"]
        cash += sum(c["amount"] for c in cash_flows if c["day"] <= d)
        eq = cash + sum(q * bars[d][s][1] for s, q in sh.items())
        path[d] = {"equity": eq, "cash": cash, "shares": dict(sh),
                   "weights": {s: q * bars[d][s][1] / eq for s, q in sh.items()}}
    return path


def attribute(fills, bench_path, paper, bars, targets, deposit, start_day):
    """Split the latest gap into execution, cash and sizing, and rebalance timing and other."""
    last = max(paper)
    close = {s: bars[last][s][1] for s in targets}
    gap = paper[last]["equity"] - bench_path[last]["equity"]
    execution = 0.0
    notional = defaultdict(float)
    for f in fills:
        sgn = 1 if f["side"] == "buy" else -1
        n = f["qty"] * f["price"]
        execution += sgn * (n / f["price"] - n / bars[f["day"]][f["symbol"]][0]) * close[f["symbol"]]
        notional[f["symbol"]] += sgn * n
    first = bars[start_day]
    sizing = sum((notional[s] - targets[s] * deposit) / first[s][0] * close[s] for s in targets) + paper[last]["cash"]
    single_entry = all(f["day"] == start_day for f in fills) and not any(
        bench_path[d]["rebalance_next_open"] for d in bench_path if d < last)
    return {"gap": gap, "execution": execution, "cash_and_sizing": sizing,
            "rebalance_timing_and_other": gap - execution - sizing, "single_entry_exact": single_entry}


def fetch(api):
    acts, token = [], None
    while True:
        params = {"direction": "asc", "page_size": 100, **({"page_token": token} if token else {})}
        page = api._req("GET", f"{rebalance.TRADE_URL}/account/activities", params=params)
        acts += page
        if len(page) < 100:
            break
        token = page[-1]["id"]
    fills = [{"day": a["transaction_time"][:10], "symbol": a["symbol"], "side": a["side"], "qty": float(a["qty"]),
              "price": float(a["price"]), "order_id": a["order_id"]} for a in acts if a["activity_type"] == "FILL"]
    flows = [{"day": a["date"], "type": a["activity_type"], "amount": float(a["net_amount"])}
             for a in acts if a["activity_type"] in ("JNLC", "CSD", "CSW", "FEE", "DIV", "DIVNRA")]
    divs = [a for a in acts if a["activity_type"] in ("DIV", "DIVNRA")]
    start = min(f["day"] for f in fills)
    syms = sorted(rebalance.CONFIG["targets"])
    raw = api._req("GET", f"{rebalance.DATA_URL}/stocks/bars",
                   params={"symbols": ",".join(syms), "timeframe": "1Day", "start": start, "feed": "iex",
                           "adjustment": "raw", "limit": 10000})["bars"]
    bars = defaultdict(dict)
    for s, rows in raw.items():
        for b in rows:
            bars[b["t"][:10]][s] = (float(b["o"]), float(b["c"]))
    bars = {d: v for d, v in bars.items() if len(v) == len(syms)}
    return acts, fills, flows, divs, dict(bars), start


def main():
    api = rebalance.Alpaca(rebalance.keys())
    acct = api.account()
    if not str(acct.get("account_number", "")).startswith("PA"):
        sys.exit("Refusing: the account is not a paper account.")
    acts, fills, flows, divs, bars, start = fetch(api)
    targets, band = rebalance.CONFIG["targets"], rebalance.CONFIG["band"]
    deposit = sum(c["amount"] for c in flows if c["type"] in ("JNLC", "CSD", "CSW") and c["day"] <= start)
    dps = {}
    paper = paper_path(fills, flows, bars, start)
    for a in divs:                                      # per-share rate from what the paper account received
        held = paper[max(d for d in paper if d <= a["date"])]["shares"].get(a["symbol"], 0.0)
        if held:
            dps[(a["date"], a["symbol"])] = float(a["net_amount"]) / held
    bench = simulate(deposit, targets, band, bars, dps, start)
    attr = attribute(fills, bench, paper, bars, targets, deposit, start)

    pos = {p["symbol"]: p for p in api.positions()}
    recon = {"cash_rebuilt": round(paper[max(paper)]["cash"], 2), "cash_broker": float(acct["cash"]),
             "shares_rebuilt": {s: round(q, 9) for s, q in paper[max(paper)]["shares"].items()},
             "shares_broker": {s: float(p["qty"]) for s, p in pos.items()},
             "equity_broker_marks": float(acct["equity"]),
             "equity_iex_close": round(paper[max(paper)]["equity"], 2)}
    exec_rows = []
    for f in fills:
        o = bars[f["day"]][f["symbol"]][0]
        exec_rows.append({**f, "session_open_iex": o, "slippage_bps": round((f["price"] / o - 1) * 1e4 *
                                                                          (1 if f["side"] == "buy" else -1), 2)})
    days = sorted(paper)
    report = {
        "convention": __doc__.split("Benchmark convention (frozen 2026-12-05):")[1].split("Attribution")[0].strip(),
        "start_session": start, "deposit": deposit, "sessions": len(days), "last_session": days[-1],
        "fills": exec_rows, "dividends_received": [{"date": a["date"], "symbol": a["symbol"],
                                                     "amount": float(a["net_amount"])} for a in divs],
        "fees": sum(c["amount"] for c in flows if c["type"] == "FEE"),
        "daily": [{"day": d, "paper_equity": round(paper[d]["equity"], 2), "bench_equity": round(bench[d]["equity"], 2),
                   "gap": round(paper[d]["equity"] - bench[d]["equity"], 2),
                   "paper_weights": {s: round(w, 4) for s, w in paper[d]["weights"].items()},
                   "paper_drift": round(max(abs(paper[d]["weights"].get(s, 0) - t) for s, t in targets.items()), 4),
                   "paper_cash": round(paper[d]["cash"], 2), "bench_rebalance_next_open": bench[d]["rebalance_next_open"]}
                  for d in days],
        "attribution": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in attr.items()},
        "reconciliation": recon,
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("start_session", "deposit", "last_session", "fills", "fees",
                                              "dividends_received", "attribution", "reconciliation")}, indent=2))
    for r in report["daily"]:
        print(r)


if __name__ == "__main__":
    main()
