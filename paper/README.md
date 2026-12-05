# Paper trading: 60% SPY / 40% T-bills (Alpaca paper account)

The one approach that held up across rounds crypto, E1 and I1: a fixed allocation, not a timing signal.
This folder runs it in an Alpaca **paper** account, to practise the mechanics (orders, fills, logging,
rebalancing) with no real money.

- **Holdings** (`config.json`): SPY 60%, SGOV (0-3 month Treasury bills ETF) 40%.
- **Rule:** when any holding is 5 percentage points or more away from its target, trade everything back
  to target. Sells first, then buys sized to the cash actually available. Trades under $50 are skipped.
- **Safety:** the script only talks to Alpaca's paper endpoint, refuses non-paper keys (`PK...`) and
  non-paper accounts (`PA...`), and is a dry run unless `--execute` is given.

## Use
Keys are read from `paper/.env` or `intraday/.env` (both gitignored).
```bash
.venv/bin/python paper/rebalance.py                      # dry run: holdings, drift, orders it would place
.venv/bin/python paper/rebalance.py --execute            # place paper orders (market hours only)
.venv/bin/python paper/rebalance.py --execute --force    # back to target even inside the band
.venv/bin/python paper/rebalance.py --execute --queue    # market closed: queue buy-only orders for the next open
```
Run it about once a week. Every run is appended to `data/journal.csv`. If any order is still open (queued, or partly
filled), a run places nothing and journals `open-orders`; order ids are written to the journal, and each
order carries a `client_order_id` so a retried submission cannot place it twice. Audit and replay tests:
[`AUDIT.md`](AUDIT.md).

```bash
.venv/bin/python paper/compare.py    # read-only: paper account vs a simulated 60/40 from the same start
```

## What to watch
Compare the paper account with a plain 60/40 of the same starting value: fills versus the last price,
how often the band triggers, and that nothing unexpected happens on holidays, half days and dividends.
