# Equities research (round E1): SPY/QQQ daily

Same discipline as the crypto round (pre-registration, ledger, locked test), moved to a market
with 27 years of data and ~0.02% costs. Rules: [`RULES.md`](RULES.md). Round E1 is closed: [`CONCLUSION_E1.md`](CONCLUSION_E1.md).
Round E2 is a single pre-registered re-test of Q-004 on 2015-2020: [`E2_PREREG.md`](E2_PREREG.md), run with
`../.venv/bin/python -m eq.e2` (one run only). Result: **FAIL**, Q-004 closed ([`CONCLUSION_E2.md`](CONCLUSION_E2.md)). Audit: [`AUDIT.md`](AUDIT.md).
Next ideas (unrun): [`NEXT_HYPOTHESES.md`](NEXT_HYPOTHESES.md). E3 pre-registration (approved 2026-12-05): [`E3_PREREG.md`](E3_PREREG.md), run once with
`../.venv/bin/python -m eq.e3` after `python -m eq.data_e3 fetch` and committing `data/manifest_e3.json`. Result: **FAIL** on the concentration gate (2008), closed ([`CONCLUSION_E3.md`](CONCLUSION_E3.md)).
Evidence report: [`reports/stock_bot_evidence.html`](reports/stock_bot_evidence.html).

## Setup
```bash
python3.12 -m venv .venv && .venv/bin/pip install pandas numpy scipy yfinance pytest
cd equities
../.venv/bin/python -m eq.data fetch     # once; then commit data/manifest.json
../.venv/bin/python -m pytest -q tests
```

## Running a trial
```bash
../.venv/bin/python -m eq.run --hyp B-SPY --split train --reason "benchmark"
../.venv/bin/python -m eq.run --hyp Q-001 --split train --reason "as pre-registered"
```
The runner refuses: uncommitted changes, an uncommitted pre-registration note, unregistered
variations, validation before a train pass, and the test split unless validation passed and
`--unlock-test` is given (once only). It re-runs each rule on truncated data to catch lookahead.
Every run lands in `data/trial_ledger.csv` and `notes/`.

## Layout
| path | contents |
|---|---|
| `eq/data.py` | fetch SPY, QQQ, ^IRX, ^VIX from Yahoo; hash-checked loads, cut at the split end |
| `eq/engine.py` | next-open execution, costs, T-bill cash, metrics, block bootstrap, deflated Sharpe, lookahead check |
| `eq/run.py` | the only way to run a trial |
| `eq/cal.py` | approximate NYSE session calendar |
| `hypotheses/` | pre-registration notes (`.md`) and rules (`.py`) |
| `tests/` | engine timing/cost tests, lookahead tests for every rule |

## Multi-agent loop
Agents live in `../.claude/agents/`. One round, run from Claude Code:
1. **quant-proposer** writes one new hypothesis (note + code) from a published mechanism.
2. **quant-skeptic** reviews it for lookahead and snooping. KILL → discard (log why in the note).
3. You read it and commit. The commit is the pre-registration.
4. `eq.run ... --split train`. Results go to the ledger, pass or fail.
5. On a train pass: skeptic again, then validation. On validation pass: the locked test, once.

Not a 24/7 search: each loop adds a trial, and the deflated Sharpe gets harder to beat with every
one. Round E1 stops at 6 hypotheses (see RULES.md).

## After a pass
Paper trading on Alpaca for at least 3 months before any real money.
