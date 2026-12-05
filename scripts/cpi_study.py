"""H-015 event study: H-001 vs H-001 with a CPI entry blackout vs placebo blackouts (train only).

Pre-registration: research/H-015_cpi_entry_blackout.md (committed before this script existed).

    .venv-ft/bin/python -I scripts/cpi_study.py prepare   # windows + placebo sets (no prices read)
    .venv-ft/bin/python -I scripts/cpi_study.py run       # ledgered bt.py runs, 300 placebo runs, analysis
    .venv-ft/bin/python -I scripts/cpi_study.py analyze   # analysis only, from existing results

Train split only. The script refuses validation/test, and never unlocks the test split.
"""
import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cpi_calendar as cc  # noqa: E402

ROOT = cc.ROOT
PY = Path(sys.executable)
FT = PY.parent / "freqtrade"
CONFIG = ROOT / "user_data" / "config.json"
LEDGER = ROOT / "data" / "trial_ledger.csv"
OUT = ROOT / "data" / "event_studies"
EVENTS = ROOT / "data" / "events"
REAL_JSON = EVENTS / "h015_windows_train.json"
PLACEBO_JSON = EVENTS / "h015_placebo_sets.json"
SPLITS = json.loads((ROOT / "splits.json").read_text())
TIMERANGE = SPLITS["train"]["timerange"]
HYP = "H-015 CPI-Release Entry Blackout on H-001"
STRAT_F = "H015_CPIBlackout"
STRAT_O = "H001_DonchianTrend"
START_BAL = 10000.0
BTC_SHARPE_TRAIN = 0.367
N_BOOT = 10_000
BOOT_SEED = 20261205
RUNS = {  # ledger id -> (strategy, fee, reason)
    "E-001R": (STRAT_O, 0.0015, None),   # already run: reproduction of E-001
    "E-009": (STRAT_F, 0.0015, "H-015 as pre-registered: H-001 + CPI entry blackout [R-4h, R+24h)"),
    "E-009H": (STRAT_F, 0.0025, "H-015 pre-registered higher-cost check (0.25%/side)"),
    "E-001H": (STRAT_O, 0.0025, "H-001 at the H-015 pre-registered higher cost (0.25%/side), comparison run"),
}


# ---------------------------------------------------------------- data helpers
def candle_index():
    idx = None
    for p in CONFIG_PAIRS():
        f = ROOT / "user_data" / "data" / "okx" / f"{p.replace('/', '_')}-4h.feather"
        d = pd.DatetimeIndex(pd.read_feather(f, columns=["date"])["date"])
        idx = d if idx is None else idx.intersection(d)
    return idx


def CONFIG_PAIRS():
    return json.loads(CONFIG.read_text())["exchange"]["pair_whitelist"]


def have_candles_factory():
    idx = candle_index()

    def have(a, b):
        need = pd.date_range(pd.Timestamp(a).floor("4h"), pd.Timestamp(b).ceil("4h"), freq="4h", tz="UTC")
        return need.isin(idx).all()
    return have


def ledger():
    with open(LEDGER, newline="") as f:
        return list(csv.DictReader(f))


def result_zip(run_id):
    rows = [r for r in ledger() if r["id"] == run_id and r["status"] == "completed" and r["split"] == "train"]
    if not rows:
        return None, None
    r = rows[-1]
    return ROOT / r["result_file"].replace("\\", "/"), r


def load_trades(zip_path, strategy):
    z = zipfile.ZipFile(zip_path)
    name = [n for n in z.namelist() if n.endswith(".json") and not n.endswith("_config.json")][0]
    s = json.loads(z.read(name))["strategy"][strategy]
    t = pd.DataFrame(s["trades"])
    t["open_date"] = pd.to_datetime(t["open_date"], utc=True)
    t["close_date"] = pd.to_datetime(t["close_date"], utc=True)
    return t, s


# ---------------------------------------------------------------- prepare
def prepare():
    have = have_candles_factory()
    used, excluded = cc.real_windows(have_candles=have)
    sets = cc.placebo_sets(used, have_candles=have)
    cc.to_json(used, REAL_JSON)
    PLACEBO_JSON.write_text(json.dumps([[P.strftime("%Y-%m-%dT%H:%M:%SZ") for P in s] for s in sets]))
    info = {"usable_windows": len(used), "excluded": excluded, "placebo_sets": len(sets),
            "min_required": 30}
    print(json.dumps(info, indent=1))
    if len(used) < 30:
        sys.exit("STOP: fewer than 30 usable releases -> insufficient data (pre-registered).")
    return info


# ---------------------------------------------------------------- runs
def bt(run_id):
    strat, fee, reason = RUNS[run_id]
    if result_zip(run_id)[0]:
        print(f"{run_id}: already in ledger, reusing")
        return
    hyp = HYP if strat == STRAT_F else "H-001 Donchian Trend Across Pairs"
    cmd = [str(PY), "-I", str(ROOT / "scripts" / "bt.py"), "--kind", "experiment", "--id", run_id,
           "--hypothesis", hyp, "--strategy", strat, "--split", "train", "--max-open-trades", "18",
           "--fee", str(fee), "--reason", reason]
    env = {**os.environ, "H015_WINDOWS": str(REAL_JSON)}
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    print(p.stdout[-600:], p.stderr[-600:])
    if p.returncode or not result_zip(run_id)[0]:
        sys.exit(f"{run_id} failed")


def one_placebo(i, windows):
    d = Path(tempfile.mkdtemp(prefix=f"h015p{i}_"))
    try:
        wf = d / "w.json"
        wf.write_text(json.dumps(windows))
        (d / "bt").mkdir()          # freqtrade treats a missing --backtest-directory as a file prefix
        cmd = [str(FT), "backtesting", "-c", str(CONFIG), "--userdir", str(ROOT / "user_data"),
               "-s", STRAT_F, "--timerange", TIMERANGE, "--fee", "0.0015", "--max-open-trades", "18",
               "--export", "trades", "--cache", "none", "--backtest-directory", str(d / "bt")]
        p = subprocess.run(cmd, cwd=ROOT, env={**os.environ, "H015_WINDOWS": str(wf)},
                           capture_output=True, text=True)
        zips = list((d / "bt").glob("*.zip"))
        if p.returncode or not zips:
            return {"set": i, "error": (p.stdout + p.stderr)[-300:]}
        t, s = load_trades(zips[0], STRAT_F)
        return {"set": i, "profit_total_pct": round(100 * s["profit_total"], 4), "trades": s["total_trades"]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def placebos(workers=4):
    sets = json.loads(PLACEBO_JSON.read_text())
    out = OUT / "E-009_placebo.csv"
    done = set()
    if out.exists():
        done = {int(r["set"]) for r in csv.DictReader(open(out))}
    todo = [i for i in range(len(sets)) if i not in done]
    print(f"placebo runs: {len(done)} done, {len(todo)} to run")
    new = not out.exists()
    with open(out, "a", newline="") as f, cf.ThreadPoolExecutor(workers) as ex:
        w = csv.DictWriter(f, fieldnames=["set", "profit_total_pct", "trades"])
        if new:
            w.writeheader()
        for k, r in enumerate(ex.map(lambda i: one_placebo(i, sets[i]), todo)):
            if "error" in r:
                sys.exit(f"placebo {r['set']} failed: {r['error']}")
            w.writerow(r)
            f.flush()
            if k % 25 == 0:
                print(f"  {len(done) + k + 1}/{len(sets)}")


# ---------------------------------------------------------------- analysis
def attribute(orig, filt, windows):
    key = lambda t: list(zip(t["pair"], t["open_date"]))
    ko, kf = set(key(orig)), set(key(filt))
    only_o = orig[[k not in kf for k in key(orig)]].copy()
    only_f = filt[[k not in ko for k in key(filt)]].copy()

    def win_of(t):
        hits = [R for R in windows if cc.in_window(t.to_pydatetime(), R)]
        return hits[0] if hits else None

    only_o["window"] = only_o["open_date"].map(win_of)
    unexplained_o = int(only_o["window"].isna().sum())
    # a replacement (filtered-only) trade belongs to the latest blocked original on the same pair before it
    rep = []
    for _, t in only_f.iterrows():
        prev = only_o[(only_o["pair"] == t["pair"]) & (only_o["open_date"] <= t["open_date"])]
        rep.append(prev["window"].iloc[-1] if len(prev) else None)
    only_f["window"] = rep
    unexplained_f = int(only_f["window"].isna().sum())
    rows = []
    for R in windows:
        b = only_o[only_o["window"] == R]
        r = only_f[only_f["window"] == R]
        rows.append({"release_utc": R.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "blocked_trades": len(b), "blocked_pnl_usdt": round(b["profit_abs"].sum(), 2),
                     "replacement_trades": len(r), "replacement_pnl_usdt": round(r["profit_abs"].sum(), 2),
                     "c_usdt": round(r["profit_abs"].sum() - b["profit_abs"].sum(), 2)})
    return pd.DataFrame(rows), only_o, only_f, unexplained_o, unexplained_f


def boot_ci(c, n=N_BOOT, seed=BOOT_SEED):
    rng = np.random.default_rng(seed)
    c = np.asarray(c, float)
    sums = c[rng.integers(0, len(c), size=(n, len(c)))].sum(axis=1)
    return float(np.percentile(sums, 2.5)), float(np.percentile(sums, 97.5)), float((sums <= 0).mean())


def metrics_row(r):
    f = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
    return {k: f(k) for k in ["total_trades", "profit_total_pct", "wallet_max_dd_pct", "wallet_sharpe",
                              "time_in_market_pct", "avg_exposure_pct", "btc_matched_return_pct",
                              "btc_matched_max_dd_pct"]}


def analyze():
    windows = cc.from_json(REAL_JSON)
    zo, ro = result_zip("E-001R")
    zf, rf = result_zip("E-009")
    zoh, roh = result_zip("E-001H")
    zfh, rfh = result_zip("E-009H")
    orig, so = load_trades(zo, STRAT_O)
    filt, sf = load_trades(zf, STRAT_F)
    m = {k: metrics_row(r) for k, r in [("original", ro), ("filtered", rf), ("original_0.25", roh),
                                         ("filtered_0.25", rfh)]}
    delta = m["filtered"]["profit_total_pct"] - m["original"]["profit_total_pct"]
    delta_hc = m["filtered_0.25"]["profit_total_pct"] - m["original_0.25"]["profit_total_pct"]

    pl = pd.read_csv(OUT / "E-009_placebo.csv")
    pl["delta_pct"] = pl["profit_total_pct"] - m["original"]["profit_total_pct"]
    pl.to_csv(OUT / "E-009_placebo.csv", index=False)
    p_placebo = (1 + int((pl["delta_pct"] >= delta).sum())) / (len(pl) + 1)

    att, only_o, only_f, uo, uf = attribute(orig, filt, windows)
    att.to_csv(OUT / "E-009_attribution.csv", index=False)
    c = att["c_usdt"].to_numpy()
    lo, hi, p_le0 = boot_ci(c)
    sum_c = float(c.sum())
    top = att.loc[att["c_usdt"].idxmax()]
    worst = att.loc[att["c_usdt"].idxmin()]
    sum_wo_top = sum_c - float(top["c_usdt"])
    resid_pct = delta - 100 * sum_c / START_BAL

    f = m["filtered"]
    gate = {
        "1_delta_pos_and_placebo_p<=0.05": bool(delta > 0 and p_placebo <= 0.05),
        "2_cluster_ci_low>0": bool(lo > 0),
        "3_survives_dropping_largest_release": bool(sum_wo_top > 0),
        "4_higher_cost_delta_pos_and_profitable": bool(delta_hc > 0 and m["filtered_0.25"]["profit_total_pct"] > 0),
        "5a_trades>=150": bool(f["total_trades"] >= 150),
        "5b_profitable": bool(f["profit_total_pct"] > 0),
        "5c_sharpe>btc_hold_0.367": bool(f["wallet_sharpe"] > BTC_SHARPE_TRAIN),
        "5d_return>exposure_matched_btc": bool(f["profit_total_pct"] > f["btc_matched_return_pct"]),
    }
    g14 = all(v for k, v in gate.items() if k[0] in "1234")
    g5 = all(v for k, v in gate.items() if k.startswith("5"))
    if g14 and g5:
        verdict = "ADVANCE TO VALIDATION"
    elif g14:
        verdict = "REJECT (filter improves H-001 but fails the benchmark)"
    else:
        verdict = "REJECT"

    res = {
        "study": "E-009 / H-015", "split": "train", "timerange": TIMERANGE, "commit": git_head(),
        "usable_windows": len(windows), "blocked_decision_times_per_window": 7,
        "versions": m, "delta_pct_points": round(delta, 3), "delta_pct_points_0.25": round(delta_hc, 3),
        "placebo": {"n": len(pl), "mean_delta": round(float(pl["delta_pct"].mean()), 3),
                    "p5": round(float(pl["delta_pct"].quantile(.05)), 3),
                    "p95": round(float(pl["delta_pct"].quantile(.95)), 3),
                    "p_value_one_sided": round(p_placebo, 4)},
        "attribution": {"blocked_original_trades": len(only_o), "replacement_trades": len(only_f),
                        "windows_with_effect": int((att["blocked_trades"] > 0).sum()),
                        "sum_c_usdt": round(sum_c, 2), "sum_c_pct": round(100 * sum_c / START_BAL, 3),
                        "residual_pct_points": round(resid_pct, 3),
                        "unexplained_unmatched": {"original_only": uo, "filtered_only": uf},
                        "bootstrap_95ci_usdt": [round(lo, 2), round(hi, 2)], "bootstrap_p_sum<=0": round(p_le0, 4),
                        "largest_release": {"release_utc": top["release_utc"], "c_usdt": float(top["c_usdt"])},
                        "most_negative_release": {"release_utc": worst["release_utc"], "c_usdt": float(worst["c_usdt"])},
                        "sum_c_without_largest_usdt": round(sum_wo_top, 2)},
        "exposure_removed_pct_points": round(m["original"]["avg_exposure_pct"] - f["avg_exposure_pct"], 3),
        "time_in_market_removed_pct_points": round(m["original"]["time_in_market_pct"] - f["time_in_market_pct"], 3),
        "gate": gate, "verdict": verdict,
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "E-009.json").write_text(json.dumps(res, indent=1, default=str))
    chart(orig, only_o, only_f, windows, pl, delta, res)
    ledger_row(res)
    print(json.dumps(res, indent=1, default=str))
    return res


def git_head():
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def ledger_row(res):
    rows = ledger()
    if any(r["id"] == "E-009S" for r in rows):
        return
    sys.path.insert(0, str(ROOT / "scripts"))
    from bt import append_ledger
    f = res["versions"]["filtered"]
    append_ledger({"run_at": dt.datetime.now().isoformat(timespec="seconds"), "id": "E-009S",
                   "kind": "event_study", "hypothesis": HYP, "variation": 0, "strategy": "scripts/cpi_study.py",
                   "split": "train", "timerange": TIMERANGE, "fee": 0.0015, "pairs": 18,
                   "status": "completed", "total_trades": f["total_trades"],
                   "profit_total_pct": f["profit_total_pct"], "result_file": "data/event_studies/E-009.json",
                   "reason": (f"Event study: delta {res['delta_pct_points']:+.2f} pp vs H-001, placebo p "
                              f"{res['placebo']['p_value_one_sided']}, cluster CI {res['attribution']['bootstrap_95ci_usdt']} USDT, "
                              f"{res['placebo']['n']} placebo sets. {res['verdict']}"),
                   "avg_exposure_pct": f["avg_exposure_pct"], "time_in_market_pct": f["time_in_market_pct"],
                   "btc_matched_return_pct": f["btc_matched_return_pct"]})


def chart(orig, only_o, only_f, windows, pl, delta, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    bg, fg, grid, amber = "#0b0d10", "#c9d1d9", "#1c2128", "#e3a008"
    plt.rcParams.update({"font.family": "monospace", "font.size": 8, "text.color": fg, "axes.labelcolor": fg,
                         "xtick.color": fg, "ytick.color": fg, "axes.edgecolor": "#30363d"})
    fig = plt.figure(figsize=(14, 7.5), facecolor=bg)
    gs = GridSpec(3, 2, width_ratios=[4.2, 1], height_ratios=[1.2, 1.6, 0.05], hspace=0.08, wspace=0.12, figure=fig)
    ax1 = fig.add_subplot(gs[0, 0]); ax2 = fig.add_subplot(gs[1, 0], sharex=ax1); ax3 = fig.add_subplot(gs[:2, 1])
    for a in (ax1, ax2, ax3):
        a.set_facecolor(bg); a.grid(color=grid, lw=0.6)

    btc = pd.read_feather(ROOT / "user_data" / "data" / "okx" / "BTC_USDT-4h.feather")
    btc = btc[(btc["date"] >= "2021-11-30") & (btc["date"] < "2024-11-10")]
    ax1.plot(btc["date"], btc["close"], color="#f0f6fc", lw=0.8)
    ax1.set_yscale("log"); ax1.set_ylabel("BTC/USDT (OKX 4h, log)")
    for R in windows:
        for a in (ax1, ax2):
            a.axvline(R, color=amber, lw=0.6, alpha=0.55)
    ax1.set_title(f"H-015 · CPI entry blackout [R−4h, R+24h) on H-001 · train 2021-11-30→2024-11-10 UTC · "
                  f"{len(windows)} BLS CPI releases (amber)", loc="left", color=fg, fontsize=9)

    pairs = CONFIG_PAIRS()
    ypos = {p: len(pairs) - i for i, p in enumerate(pairs)}
    ax2.scatter(orig["open_date"], orig["pair"].map(ypos), s=7, color="#6e7681", lw=0, label="original H-001 entries")
    ax2.scatter(only_o["open_date"], only_o["pair"].map(ypos), s=28, marker="x", color="#f85149", lw=1.2,
                label="entries blocked by the window")
    ax2.scatter(only_f["open_date"], only_f["pair"].map(ypos), s=18, marker="^", color="#3fb950", lw=0,
                label="later replacement entries")
    ax2.set_yticks(list(ypos.values())); ax2.set_yticklabels([p.split("/")[0] for p in ypos], fontsize=7)
    ax2.legend(loc="upper left", facecolor=bg, edgecolor="#30363d", fontsize=7, ncol=3)
    plt.setp(ax1.get_xticklabels(), visible=False)

    ax3.hist(pl["delta_pct"], bins=30, color="#388bfd", alpha=0.8, orientation="horizontal")
    ax3.axhline(delta, color=amber, lw=1.6)
    ax3.axhline(0, color="#6e7681", lw=0.8, ls="--")
    ax3.set_title(f"Δ net return vs H-001 (pp)\n{len(pl)} placebo blackouts", loc="left", fontsize=8, color=fg)
    ax3.text(0.97, delta, f" real {delta:+.2f} pp\n p={res['placebo']['p_value_one_sided']:.3f}", color=amber,
             va="bottom", ha="right", transform=ax3.get_yaxis_transform(), fontsize=8)
    ax3.set_xlabel("placebo sets")
    fig.text(0.01, 0.01, f"Verdict: {res['verdict']} · OKX spot, 0.15%/side · BLS archived releases · "
             f"study commit {res['commit']}", color=fg, fontsize=8)
    fig.savefig(OUT / "E-009_timeline.png", dpi=150, facecolor=bg, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "run", "analyze"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.step == "prepare":
        prepare()
    elif a.step == "run":
        if not REAL_JSON.exists():
            sys.exit("run 'prepare' and commit its window files first")
        for rid in ("E-009", "E-009H", "E-001H"):
            bt(rid)
        placebos(a.workers)
        analyze()
    else:
        analyze()


if __name__ == "__main__":
    main()
