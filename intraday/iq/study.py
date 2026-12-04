"""Round I1 event study: do FVG / IFVG / sweep setups beat the same time of day at random? Train only.

    python -m iq.study --reason "as pre-registered"
    python -m iq.study --reason "smoke" --allow-dirty     # January 2016 only, prints event counts only

Refuses uncommitted changes to code/rules. Reads train data only; there is no option to read more.
Logs every run to data/study_ledger.csv and notes/S-NNNN.md.
"""
import argparse
import csv
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import data, setups

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data" / "study_ledger.csv"
NOTES = ROOT / "notes"
PRIMARY, CHECK = "SPY", "QQQ"
H_MAIN, H_ALT = 6, 12             # 30 and 60 minutes; 30 is the pre-registered primary
COST_BPS = 2.0                    # ES round trip at 2016-21 prices: ~2 ticks + commission
STRESS_BPS = (3.0, 5.0)           # reported: MES-sized commissions, worse fills in fast markets
ALPHA = 0.05
SETUPS = ["FVG", "IFVG", "SWEEP"]
CRASH = ("2020-02-20", "2020-04-30")
SMOKE_END = "2016-01-31"
RULES_VERSION = "I1.0"
COLS = ["run_id", "run_at", "git_commit", "data_hash", "rules", "setup", "symbol", "horizon_min", "events",
        "days_with_event", "mean_bps", "slot_mean_bps", "edge_bps", "edge_day_weighted_bps", "hit_rate",
        "p_vs_zero", "p_vs_cost", "p_holm", "edge_ex_crash_bps", "top5pct_days_share", "passed", "reason"]


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def boot_p(edge, day, hurdle=0.0, n=5000, seed=20261203):
    """One-sided p that the mean edge <= hurdle, resampling whole days (null-shifted bootstrap)."""
    if len(edge) == 0:
        return 1.0
    g = pd.DataFrame({"e": np.asarray(edge, float), "d": np.asarray(day)}).groupby("d")["e"]
    s, c = g.sum().to_numpy(), g.count().to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(s), size=(n, len(s)))
    means = s[idx].sum(1) / c[idx].sum(1)
    obs = s.sum() / c.sum()
    return float(((means - obs) >= (obs - hurdle)).mean())


def holm(ps):
    order = np.argsort(ps)
    adj, run = np.empty(len(ps)), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


def summarise(edge, raw, e, base_signed):
    days = e["day"]
    day_mean = edge.groupby(days.to_numpy()).mean()
    day_sum = edge.groupby(days.to_numpy()).sum()
    top = day_sum.abs().nlargest(max(1, int(np.ceil(0.05 * len(day_sum))))).index
    crash = (days >= CRASH[0]) & (days <= CRASH[1] + " 23:59")
    tot = day_sum.sum()
    return {"events": int(len(edge)), "days_with_event": int(days.nunique()), "mean_bps": raw.mean(),
            "slot_mean_bps": base_signed.mean(), "edge_bps": edge.mean(), "edge_day_weighted_bps": day_mean.mean(),
            "hit_rate": (raw > 0).mean(), "p_vs_zero": boot_p(edge, days), "p_vs_cost": boot_p(edge, days, COST_BPS),
            "edge_ex_crash_bps": edge[~crash.to_numpy()].mean(),
            "top5pct_days_share": float(day_sum[top].sum() / tot) if tot else float("nan")}


def measure(sym, end):
    b = setups.bars5(data.load(sym, end=end))
    ev = setups.all_events(b)
    grid = setups.close_grid(b)
    out = {}
    for h in (H_MAIN, H_ALT):
        base = setups.slot_baseline(b, h, grid)
        r = setups.forward(b, ev, h, grid)
        for name in SETUPS:
            m = ((ev["setup"] == name) & r.notna()).to_numpy()
            e = ev[m]
            base_signed = pd.Series(e["dir"].to_numpy() * e["slot"].map(base).to_numpy(), index=e.index)
            edge = r[m] - base_signed
            out[(name, h)] = summarise(edge, r[m], e, base_signed)
    return out, ev


def fmt(v):
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reason", required=True)
    ap.add_argument("--allow-dirty", action="store_true", help="smoke test: January 2016 only, event counts only")
    a = ap.parse_args()
    dirty = git("status", "--porcelain", "--", "iq", "RULES.md", "splits.json", "data/manifest.json", "tests")
    if dirty and not a.allow_dirty:
        sys.exit("Refusing: uncommitted changes to code/rules. Commit first (the commit is the pre-registration).")
    dh = data.check()
    if a.allow_dirty:
        for sym in (PRIMARY, CHECK):
            ev = setups.all_events(setups.bars5(data.load(sym, end=SMOKE_END)))
            print(sym, "Jan 2016 event counts:", ev.groupby("setup").size().to_dict() if len(ev) else {})
        return

    end = data.SPLITS["train"][1]
    res = {s: measure(s, end)[0] for s in (PRIMARY, CHECK)}
    p_adj = dict(zip(SETUPS, holm(np.array([res[PRIMARY][(n, H_MAIN)]["p_vs_cost"] for n in SETUPS]))))

    prev = list(csv.DictReader(LEDGER.open())) if LEDGER.exists() else []
    run_id = f"S-{len({r['run_id'] for r in prev}) + 1:04d}"
    now = datetime.now().isoformat(timespec="seconds")
    commit = git("rev-parse", "--short", "HEAD")
    lines = [f"# {run_id}: round I1 event study (train {data.SPLITS['train'][0]} -> {end})", "",
             f"- Run at {now}, commit `{commit}`, data `{dh}`, rules {RULES_VERSION}. Reason: {a.reason}",
             "- Edge = signed forward return minus the same clock slot's average forward return, in bps.",
             f"- Gates on SPY, {H_MAIN * 5} min: (1) Holm-adjusted p(edge <= {COST_BPS} bps) < {ALPHA}; "
             f"(2) edge > {COST_BPS} bps; (3) QQQ edge > 0; (4) SPY edge > 0 without {CRASH[0]}..{CRASH[1]}.",
             f"- Stress (reported): edge minus {STRESS_BPS[0]} and {STRESS_BPS[1]} bps.", ""]
    new = []
    for name in SETUPS:
        m, q = res[PRIMARY][(name, H_MAIN)], res[CHECK][(name, H_MAIN)]
        gates = [p_adj[name] < ALPHA, m["edge_bps"] > COST_BPS, q["edge_bps"] > 0, m["edge_ex_crash_bps"] > 0]
        passed = bool(all(gates))
        lines += [f"## {name}: {'PASS' if passed else 'FAIL'}", "",
                  "| symbol | horizon | events | days | raw bps | slot bps | edge bps | edge (day-wtd) | hit | "
                  "p vs 0 | p vs cost | edge ex-crash | top 5% days share |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for sym in (PRIMARY, CHECK):
            for h in (H_MAIN, H_ALT):
                x = res[sym][(name, h)]
                lines.append(f"| {sym} | {h * 5} min | {x['events']} | {x['days_with_event']} | {fmt(x['mean_bps'])} | "
                             f"{fmt(x['slot_mean_bps'])} | {fmt(x['edge_bps'])} | {fmt(x['edge_day_weighted_bps'])} | "
                             f"{x['hit_rate']:.1%} | {x['p_vs_zero']:.3f} | {x['p_vs_cost']:.3f} | "
                             f"{fmt(x['edge_ex_crash_bps'])} | {x['top5pct_days_share']:.0%} |")
                main_row = (sym, h) == (PRIMARY, H_MAIN)
                new.append({"run_id": run_id, "run_at": now, "git_commit": commit, "data_hash": dh,
                            "rules": RULES_VERSION, "setup": name, "symbol": sym, "horizon_min": h * 5,
                            **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()},
                            "p_holm": round(p_adj[name], 4) if main_row else "",
                            "passed": passed if main_row else "", "reason": a.reason})
        lines += ["", "Gates: " + ", ".join(f"{i + 1} {'PASS' if g else 'FAIL'}" for i, g in enumerate(gates))
                  + f" (Holm p {p_adj[name]:.3f}; stress edge {m['edge_bps'] - STRESS_BPS[0]:.2f} / "
                  f"{m['edge_bps'] - STRESS_BPS[1]:.2f} bps)", ""]
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if not prev:
            w.writeheader()
        w.writerows(new)
    NOTES.mkdir(exist_ok=True)
    (NOTES / f"{run_id}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
