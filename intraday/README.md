# Intraday research (round I1): FVG, IFVG and liquidity sweeps on SPY/QQQ

Rules: [`RULES.md`](RULES.md). Round I1 is closed: [`CONCLUSION_I1.md`](CONCLUSION_I1.md). SPY and QQQ stand in for ES and NQ futures (regular session only).

## Setup
1. Create a free Alpaca account and a **paper trading** API key (dashboard → Paper → API keys).
2. `cp .env.example .env` and paste the key ID and secret into `.env` (it is gitignored; never commit it).
3. From this folder:
```bash
../.venv/bin/python -m iq.data fetch      # ~11 years x 2 symbols of 1-minute bars; then commit data/manifest.json
../.venv/bin/python -m pytest -q tests
```

## Running the study (once)
```bash
../.venv/bin/python -m iq.study --reason "as pre-registered"
```
It refuses uncommitted code or rules, reads train data only, and logs to `data/study_ledger.csv` and `notes/`.

## Layout
| path | contents |
|---|---|
| `iq/data.py` | Alpaca download, hash-checked loads, regular-session filter |
| `iq/setups.py` | exact FVG / IFVG / sweep definitions and the forward response |
| `iq/study.py` | time-of-day baseline, day-block bootstrap, Holm correction, gates, ledger |
| `tests/` | setup definitions on hand-built bars, no-lookahead truncation test |
