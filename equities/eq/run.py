"""Single entry point for every equity trial. Enforces RULES.md and logs every run.

    python -m eq.run --hyp Q-001 --split train --reason "as pre-registered"
    python -m eq.run --hyp B-SPY --split train --reason "benchmark"
"""
import argparse
import csv
import importlib.util
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import data, engine

ROOT = Path(__file__).resolve().parents[1]
HYP_DIR = ROOT / "hypotheses"
NOTES = ROOT / "notes"
LEDGER = ROOT / "data" / "trial_ledger.csv"
SPLITS = data.SPLITS
COST_BPS, STRESS_BPS = 2.0, 5.0
PRIMARY, CHECK = "SPY", "QQQ"
COLS = ["run_id", "run_at", "git_commit", "dirty", "data_hash", "kind", "hyp", "variation", "split",
        "cost_bps", "status", "entries", "exposure", "cagr", "sharpe", "maxdd", "bh_cagr", "bh_sharpe",
        "bh_maxdd", "matched_total", "total", "sharpe_diff", "p_boot", "subperiods_pos", "stress_ok",
        "qqq_sharpe_diff", "dsr", "n_trials", "passed", "reason", "rules", "random_p90", "random_median", "risk_cycles"]
RULES_VERSION = "E1.1"   # E1.0: gates as first frozen; E1.1 (2026-12-02): gates 2 and 7 replaced, see RULES.md


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def load_hyp(hyp_id):
    for p in sorted(HYP_DIR.glob("*.py")):
        spec = importlib.util.spec_from_file_location(p.stem, p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if getattr(mod, "META", {}).get("id") == hyp_id:
            return mod, p
    sys.exit(f"no hypothesis module with META id {hyp_id!r} in {HYP_DIR}")


def ledger():
    if not LEDGER.exists():
        return []
    with LEDGER.open(newline="") as f:
        return list(csv.DictReader(f))


def append(row):
    new = not LEDGER.exists()
    if not new:
        with LEDGER.open(newline="") as f:
            r = csv.DictReader(f)
            if r.fieldnames != COLS:          # schema grew: rewrite with new header, old rows unchanged
                old = list(r)
                with LEDGER.open("w", newline="") as g:
                    w = csv.DictWriter(g, fieldnames=COLS)
                    w.writeheader()
                    w.writerows({k: o.get(k, "") for k in COLS} for o in old)
    row = {**row, "rules": RULES_VERSION}
    with LEDGER.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in COLS})


def fmt(x, pct=False):
    if isinstance(x, float):
        return f"{x * 100:.2f}" if pct else f"{x:.3f}"
    return x


def evaluate(mod, params, ticker, split):
    s = SPLITS[split]
    df = data.load(ticker, end=s["end"])
    fn = lambda d: mod.target(d, **params)
    bad = engine.lookahead_check(fn, df, s["start"])
    w = fn(df)
    out = {"lookahead_bad": bad, "df": df, "w": w, "start": s["start"]}
    for bps in (COST_BPS, STRESS_BPS):
        st = engine.returns(df, w, bps).loc[s["start"]:]
        bh = engine.returns(df, pd.Series(1.0, index=df.index), bps).loc[s["start"]:]
        out[bps] = (st, bh)
        avg = st["w"].mean()
        out[("matched", bps)] = engine.returns(df, pd.Series(avg, index=df.index), bps).loc[s["start"]:]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hyp", required=True)
    ap.add_argument("--split", choices=["train", "validation", "test"], required=True)
    ap.add_argument("--variation", type=int, default=0)
    ap.add_argument("--reason", required=True)
    ap.add_argument("--unlock-test", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true", help="debug only: run is logged as dirty and can never pass")
    a = ap.parse_args()

    mod, path = load_hyp(a.hyp)
    meta = mod.META
    kind = meta["kind"]
    rows = ledger()
    run_id = f"R-{len(rows) + 1:04d}"
    base = {"run_id": run_id, "run_at": datetime.now().isoformat(timespec="seconds"), "kind": kind,
            "hyp": a.hyp, "variation": a.variation, "split": a.split, "cost_bps": COST_BPS, "reason": a.reason}

    def refuse(msg):
        append({**base, "status": "refused", "passed": False, "reason": f"{a.reason} | REFUSED: {msg}"})
        sys.exit(f"REFUSED ({run_id}): {msg}")

    # --- rule enforcement ---------------------------------------------------
    dirty = bool(git("status", "--porcelain", "--", "eq", "hypotheses", "splits.json", "RULES.md", "data/manifest.json"))
    if dirty and not a.allow_dirty:
        sys.exit("working tree has uncommitted changes to rules, code or data manifest (commit first, or --allow-dirty for a debug run)")
    note = HYP_DIR / meta["note"]
    if kind == "experiment" and not git("ls-files", "--", str(note)):
        refuse(f"pre-registration note {note.name} is not committed")
    if a.variation not in meta["variations"]:
        refuse(f"variation {a.variation} is not pre-registered")
    if len(meta["variations"]) > 5:
        refuse("more than 5 variations registered")
    mine = [r for r in rows if r["hyp"] == a.hyp and r["variation"] == str(a.variation) and r["status"] == "completed" and r["dirty"] == "False"]
    if kind == "experiment" and a.split == "validation" and not any(r["split"] == "train" and r["passed"] == "True" for r in mine):
        refuse("validation needs a passed train run")
    if a.split == "test":
        if not a.unlock_test:
            refuse("test split is locked; pass --unlock-test")
        if kind == "experiment" and not any(r["split"] == "validation" and r["passed"] == "True" for r in mine):
            refuse("test needs a passed validation run")
        if any(r["split"] == "test" for r in mine):
            refuse("test split already used for this hypothesis/variation")

    data_hash = data.check()
    params = meta["variations"][a.variation]
    res = evaluate(mod, params, PRIMARY, a.split)
    if res["lookahead_bad"]:
        refuse(f"lookahead: weights changed when future data was removed (cuts {res['lookahead_bad']})")
    chk = evaluate(mod, params, CHECK, a.split)

    st, bh = res[COST_BPS]
    m, mb, mm = engine.metrics(st), engine.metrics(bh), engine.metrics(res[("matched", COST_BPS)])
    sdiff = m["sharpe"] - mb["sharpe"]
    p = engine.boot_p(st["r"], bh["r"], st["cash"])
    chunks = np.array_split(np.arange(len(st)), 5)
    sub = sum(engine.sharpe(st["r"].iloc[c], st["cash"].iloc[c]) > engine.sharpe(bh["r"].iloc[c], bh["cash"].iloc[c]) for c in chunks)
    s2, b2 = res[STRESS_BPS]
    m2, mb2 = engine.metrics(s2), engine.metrics(b2)
    mm2 = engine.metrics(res[("matched", STRESS_BPS)])
    null2 = engine.random_timing(res["df"], res["w"], COST_BPS, res["start"])
    null5 = engine.random_timing(res["df"], res["w"], STRESS_BPS, res["start"])
    p90, p50, p90_5 = np.percentile(null2, 90), np.median(null2), np.percentile(null5, 90)
    cycles = engine.risk_cycles(st["w"])
    stress_ok = (m2["sharpe"] - mb2["sharpe"] >= 0.10) and (m2["total"] > p90_5)
    cq, bq = chk[COST_BPS]
    qdiff = engine.metrics(cq)["sharpe"] - engine.metrics(bq)["sharpe"]

    exps = [r for r in rows if r["kind"] == "experiment" and r["status"] == "completed"]
    n_trials = len(exps) + (1 if kind == "experiment" else 0)
    prior_sr = [float(r["sharpe"]) / np.sqrt(252) for r in exps if r["sharpe"]]
    dsr = engine.deflated_sharpe(st["r"], st["cash"], max(n_trials, 1),
                                 prior_sr + [m["sharpe"] / np.sqrt(252)] if len(prior_sr) >= 1 else None)

    gates = {}
    if kind == "experiment":
        if a.split == "train":
            gates = {
                "1 sharpe +0.10 vs buy-and-hold": sdiff >= 0.10,
                "2 return > 90th pct of random timing": m["total"] > p90,
                "3 bootstrap p < 0.10": p < 0.10,
                "4 better in >=3 of 5 sub-periods": sub >= 3,
                "5 gates 1-2 hold at 5 bps": stress_ok,
                "6 QQQ sharpe diff > 0": qdiff > 0,
                "7 >= 10 risk-on cycles (weight crosses above 0.5)": cycles >= 10,
            }
        else:
            gates = {"sharpe diff > 0": sdiff > 0, "return > median of random timing": m["total"] > p50,
                     "QQQ sharpe diff > 0": qdiff > 0}
    passed = bool(gates) and all(gates.values()) and not dirty

    row = {**base, "git_commit": git("rev-parse", "--short", "HEAD"), "dirty": dirty, "data_hash": data_hash,
           "status": "completed", "entries": m["entries"], "exposure": fmt(m["exposure"]), "cagr": fmt(m["cagr"], True),
           "sharpe": fmt(m["sharpe"]), "maxdd": fmt(m["maxdd"], True), "bh_cagr": fmt(mb["cagr"], True),
           "bh_sharpe": fmt(mb["sharpe"]), "bh_maxdd": fmt(mb["maxdd"], True), "matched_total": fmt(mm["total"], True),
           "total": fmt(m["total"], True), "sharpe_diff": fmt(sdiff), "p_boot": fmt(p), "subperiods_pos": sub,
           "stress_ok": stress_ok, "qqq_sharpe_diff": fmt(qdiff), "dsr": fmt(dsr), "n_trials": n_trials, "passed": passed,
           "random_p90": fmt(p90, True), "random_median": fmt(p50, True), "risk_cycles": cycles}
    append(row)

    NOTES.mkdir(exist_ok=True)
    lines = [f"# {run_id}: {a.hyp} {meta['title']} (variation {a.variation}, {a.split})", "",
             f"- Run at {row['run_at']}, commit `{row['git_commit']}`{' **DIRTY**' if dirty else ''}, data `{data_hash}`",
             f"- Params: `{json.dumps(params)}`  Reason: {a.reason}",
             f"- Cost {COST_BPS:g} bps/side (stress {STRESS_BPS:g}); trade at next open; cash earns T-bills", "",
             "| | strategy (SPY) | buy-and-hold SPY | SPY at same exposure |", "|---|---|---|---|",
             f"| total return | {m['total']:.1%} | {mb['total']:.1%} | {mm['total']:.1%} |",
             f"| CAGR | {m['cagr']:.2%} | {mb['cagr']:.2%} | {mm['cagr']:.2%} |",
             f"| Sharpe | {m['sharpe']:.3f} | {mb['sharpe']:.3f} | {mm['sharpe']:.3f} |",
             f"| max drawdown | {m['maxdd']:.1%} | {mb['maxdd']:.1%} | {mm['maxdd']:.1%} |",
             f"| volatility | {m['vol']:.1%} | {mb['vol']:.1%} | {mm['vol']:.1%} |",
             f"| avg exposure | {m['exposure']:.2f} | 1.00 | {m['exposure']:.2f} |", "",
             f"- Entries {m['entries']}, risk-on cycles {cycles}, turnover {m['turnover_yr']:.1f}x/yr",
             f"- Random timing (same weights, shifted, 1000 draws): median {p50:.1%}, 90th pct {p90:.1%}; "
             f"strategy {m['total']:.1%}",
             f"- Rules {RULES_VERSION}",
             f"- Sharpe diff {sdiff:+.3f}, bootstrap p {p:.3f}, better in {sub}/5 sub-periods",
             f"- At {STRESS_BPS:g} bps: Sharpe {m2['sharpe']:.3f} vs {mb2['sharpe']:.3f}; QQQ Sharpe diff {qdiff:+.3f}",
             f"- Deflated Sharpe {dsr:.3f} over {n_trials} experiment trial(s)", ""]
    if gates:
        lines += ["## Gates", ""] + [f"- {'PASS' if v else 'FAIL'}  {k}" for k, v in gates.items()] + ["",
                  f"**Result: {'PASSED' if passed else 'FAILED'}**", ""]
    (NOTES / f"{run_id}_{a.hyp}_{a.split}.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
