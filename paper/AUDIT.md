# Paper rebalancer audit (2026-12-05)

Scope: `rebalance.py` path account snapshot → plan → sell fills → buy sizing → order reconciliation →
journal. Each check is labelled **paper-observed** (seen in the Alpaca paper account) or **simulated**
(replayed against `tests/fake_alpaca.py`).

## Defects reproduced and fixed
Reproduced against the unmodified code (commit 12a4e9d) by driving `main()` with the fake API.

| # | Defect | Reproduction (old code) | Fix | Regression test |
|---|---|---|---|---|
| 1 | **Duplicate orders on a second run while orders are open.** Positions exclude unfilled orders, so the plan repeats them. | Two `--execute --queue` runs before the open queued 4 buys ($40,000 SGOV + $59,500 SPY, twice); after the open, cash was **−$99,000**. The account has a 2× margin multiplier, so Alpaca would lend it. | Before any order, `GET /orders?status=open`; if anything is open, place nothing and journal `open-orders` with the ids. | `test_second_queued_run_places_no_duplicate_orders` |
| 2 | **An order rejected at submission crashed the run before the journal was written.** | A 403 on the sell: exception, no journal row. Sell filled, then a 403 on the buy: exception, and the **filled sell was missing from the journal**. | Per-order errors are caught, recorded and the run continues (buys are still sized from actual cash). The journal is written in a `finally`. Status `errors`. | `test_rejected_sell_is_journaled_not_crashed`, `test_filled_sell_kept_in_journal_when_buy_is_rejected` |
| 3 | **A partly filled order was journalled as `executed`.** | Sell half filled at the 90 s timeout: status `executed`. | Status `partial` when an order is still open; `errors` when rejected, cancelled or expired. A later run then waits (fix 1). | `test_partial_sell_sizes_buy_from_actual_cash_and_rerun_waits`, `test_rejected_after_acceptance_marks_errors_and_skips_buy` |
| 4 | **No idempotency key.** A POST retried after a lost response would place a second order. | Not reproducible without a network fault; the old code sent no `client_order_id`. | Deterministic `client_order_id` `rb-YYYYMMDD-SYM-side-cents`. Alpaca refuses a reused id (HTTP 422). | `test_client_order_id_blocks_resubmission_of_same_order` (simulated 422) |

### Follow-up, 2026-12-05 (second pass): races and lost replies
Reproduced against d9d7ca4 (`paper/tests/test_races.py`, replay-verified):

| # | Defect | Reproduction (d9d7ca4) | Fix | Regression test |
|---|---|---|---|---|
| 5 | **Two runs that both pass the open-order check could still duplicate an order.** The client id contained the dollar amount, and the second run sized its SPY buy differently ($60,000 vs $59,500) because its refused SGOV buy was not counted as spent | Queued race: the broker accepted SGOV once and **SPY twice**; cash after the open was **−$59,500** | `client_order_id` is now `rb-<session>-<SYM>-<side>`: one per symbol, side and session, whatever the amount. A refused duplicate is looked up and journalled as `exists`, and its notional counts as spent | `test_two_queued_runs_that_both_saw_no_open_orders`, `test_two_runs_at_the_open_that_both_saw_no_open_orders` |
| 6 | **A lost reply (broker accepted, client timed out) escaped as an exception.** Later orders were never placed, and the accepted order was missing from the journal | `TimeoutError` escaped the order loop | Any submission error triggers `GET /orders:by_client_order_id`. If the broker has the order it is followed to its final status (`reconciled`); if not, it is journalled as `unresolved` with its client id. A restart is held by the open-order check | `test_accepted_order_whose_reply_was_lost_is_reconciled_in_the_same_run`, `test_restart_after_lost_reply_waits_for_the_queued_original`, `test_lost_reply_and_broker_has_no_order_is_journaled_unresolved` |
| 7 | **The client id used the UTC calendar date**, not the session the order is for. A queued order placed after midnight UTC belongs to the next session | A run queued on Saturday 2026-12-05 for the 12-07 open got id date 20261205 | The session comes from the broker clock: today if the market is open, else `next_open`, as an ET date | `test_client_order_id_blocks_resubmission_of_same_order` |

Trade-off: a second rebalance of the same symbol and side within one session is refused by design
(`test_retry_of_the_same_intent_later_that_session_is_refused_and_reconciled`). Weekly use never needs it.

Order ids now go into the journal's `orders` field (`... filled id=<order id>`), so each journal row
reconciles to the broker. No journal columns changed.

Commands:
```bash
.venv/bin/python -m pytest -q paper/tests          # 22 passed
```

## One full rebalance
| Check | Result | Label |
|---|---|---|
| Dry plan, 2026-12-05 21:21 UTC | equity $99,514.47; SPY 81.054926641 × $728.08 = $59,014.47 (59.30%); SGOV 398.128695132 × $100.47 = $39,999.99 (40.19%); cash $500.01 (0.50%). Largest drift 0.70 pts < 5 → no orders. Recomputed by hand: matches | paper-observed |
| Initial rebalance, 2026-12-04 (queued 01:59 UTC per the journal, routed 09:00 UTC per the broker's `submitted_at`, filled 14:31 UTC) | SGOV order c59487e6…: $40,000 notional, 398.128695132 @ $100.47. SPY order 59f45aec…: $59,500 notional, 81.054926641 @ $734.07. Fee $0.01. Rebuilt cash and shares match the broker exactly | paper-observed |
| Buys sized from confirmed cash | SPY got $59,500, not $60,000: cash after the SGOV buy, less the 0.5% buffer | paper-observed |
| Rerun creates no duplicate orders | The dry run found no trades. A controlled forced run was **not** done: the only paper account is the live 60/40 allocation (not a scratch account), and the market was closed (Saturday) | not run |
| Full out-of-band rebalance, then rerun | 66/34 → sell $6,000 SPY, buy $5,500 SGOV → 60.0/39.5/0.5 cash; the rerun places nothing | simulated |
| Partial sell, rejected order, second run with an order open | see the table above | simulated |

**Broker step, 2026-12-05 second pass: blocked.** The only paper keys (`intraday/.env`) belong to the live
60/40 account, which is left untouched, and the market was closed (next open 2026-12-07 09:30 ET).
**Still needs a scratch paper account during market hours**: a forced rebalance with a
sell, Alpaca's real 422 response to a reused `client_order_id`, how `GET /orders?status=open` lists a
queued order, and a partial fill.

## Comparison with a simulated 60/40 (`paper/compare.py`)
Convention (frozen in the script): $100,000 at the IEX open of the first fill session, exact 60/40, fractional,
no cash or fees. It rebalances with the same 5-point band, checked at each close and traded at the next open.
Dividends are credited on the pay date at the paper account's per-share rate. Both sides are marked at the
IEX close.

As of 2026-12-04 (one session):

| | value |
|---|---|
| Paper equity (IEX close) / benchmark | $99,520.96 / $99,507.58 → **gap +$13.37** |
| Execution (fills vs IEX open) | **+$9.26**: SPY 1.91 bps below the open, SGOV 0.5 bps above |
| Cash and sizing (the $500 buffer, the $0.01 fee) | **+$4.11**: the buffer sat out SPY's −0.82% session |
| Rebalance timing and other | $0.00 (no rebalance yet) |
| Allocation drift | 0.69 pts (SPY 59.31%, SGOV 40.19%) |
| Residual cash | $500.01 |
| Dividends | none yet |
| Broker marks vs IEX close | $99,514.47 vs $99,520.96: Alpaca marks SPY at $728.08, IEX closed at $728.16 |

One rebalance is an execution check, not evidence about returns.

## Lower-priority findings (not changed)
1. **The cash buffer always shortens the last buy.** Buys run in alphabetical order, so SPY absorbs the whole
   0.5% buffer and sits about 0.6 points under target from day one. Benefit of sizing every target on
   (equity − buffer): weights on target, and the drift band is no longer partly used up at the start.
2. **Margin account.** The multiplier is 2. The rebalancer only ever sizes from cash, and fix 1 removes the
   way it could overspend, but turning off margin on the paper account would make overspending impossible.
3. **Journal header is fixed by its first row.** Changing the targets in `config.json` would misalign the
   `w_*` columns. Benefit: safe config changes. Rewrite the header as `eq/run.py` does for the ledger.
4. **Non-fractionable symbols** are sized from the IEX last trade, which can be stale. SPY and SGOV are
   fractionable, so this path is unused today.
5. **The weekly task runs Mondays at 07:30 PST** (10:30 ET, market open). On a Monday holiday it journals
   `market-closed` and waits a week. That's acceptable inside a 5-point band.
