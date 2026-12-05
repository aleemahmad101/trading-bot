"""Round E3: the single frozen first judgment of E3-01 (multi-asset trend overlay), per E3_PREREG.md.

    python -m eq.e3            # refuses unless E3_PREREG.md, this code and data/manifest_e3.json are committed

Scores 2005-09-01 -> 2014-12-31 once. Loads nothing after 2014-12-31. Logs one ledger row (rules E3), a note,
data/E3_result.json and data/E3_daily.csv (the input for `eq/e3_plots.py`).
"""
import json
import sys

import numpy as np
import pandas as pd

from . import cal, data_e3, e2, engine, multi, run

HYP = "E3-01"
WARMUP_START, START, END = "2004-11-18", "2005-09-01", "2014-12-31"
COSTS, STRESS = 5.0, 10.0
N_MONTHS, MIN_SWITCHES = 112, 30
N_RANDOM, SEED, MIN_SHIFT = 1000, 20261205, 12
OUT = run.ROOT / "data" / "E3_result.json"
DAILY = run.ROOT / "data" / "E3_daily.csv"


def coverage(opens, closes, highs, lows, cash):
    """Blockers from the frozen coverage checks over warm-up and window."""
    out = []
    span = slice(WARMUP_START, END)
    sess = cal.sessions(WARMUP_START, END)
    idx = closes.loc[span].index
    if len(sess.difference(idx)) or len(idx.difference(sess)):
        out.append(f"session mismatch: missing {[str(d.date()) for d in sess.difference(idx)[:5]]}, "
                   f"extra {[str(d.date()) for d in idx.difference(sess)[:5]]}")
    for s in data_e3.SLEEVES:
        o, c, h, lo = (x.loc[span, s] for x in (opens, closes, highs, lows))
        if o.isna().any() or c.isna().any():
            out.append(f"{s}: {int(o.isna().sum() + c.isna().sum())} missing opens/closes")
        bad = ((o > h * 1.0001) | (o < lo * 0.9999)).sum()
        if bad:
            out.append(f"{s}: {int(bad)} opens outside high-low")
    if cash.loc[span].isna().any():
        out.append("^IRX missing")
    return out


def schedule(closes):
    """Decision month-ends whose fill (next session) lies in the window, and those fills."""
    idx = closes.index
    me = multi.month_ends(idx)
    pos = idx.get_indexer(me)
    fills = pd.DatetimeIndex([idx[p + 1] if p + 1 < len(idx) else pd.NaT for p in pos])
    keep = (fills >= pd.Timestamp(START)) & (fills <= pd.Timestamp(END))
    return me[keep], fills[keep]


def lookahead(closes, decisions):
    full = multi.trend_signals(closes)
    bad = []
    for q in np.linspace(0.15, 0.95, 5):
        cut = decisions[int(q * (len(decisions) - 1))]
        part = multi.trend_signals(closes.loc[:cut])
        if not (part == full.loc[part.index]).all().all():
            bad.append(str(cut.date()))
    return bad


def main():
    rows = run.ledger()
    if any(r["hyp"] == HYP and r.get("rules") == "E3" for r in rows):
        sys.exit("REFUSED: E3-01 has already been scored (one run only).")
    dirty = run.git("status", "--porcelain", "--", "eq", "E3_PREREG.md", "data/manifest_e3.json", "splits.json")
    if dirty or not run.git("ls-files", "--", "E3_PREREG.md") or not run.git("ls-files", "--", "data/manifest_e3.json"):
        sys.exit("REFUSED: commit E3_PREREG.md, the E3 code and data/manifest_e3.json first.")
    data_hash = data_e3.check()
    opens, closes, highs, lows, cash = data_e3.load()

    blockers = coverage(opens, closes, highs, lows, cash)
    decisions, fills = schedule(closes)
    if len(fills) != N_MONTHS:
        blockers.append(f"{len(fills)} monthly periods, expected {N_MONTHS}")
    sig_all = multi.trend_signals(closes)
    S = sig_all.loc[decisions].to_numpy()
    prev = sig_all.shift(1).loc[decisions].to_numpy()
    switches = int((S != prev).sum())
    if switches < MIN_SWITCHES:
        blockers.append(f"{switches} sleeve switches < {MIN_SWITCHES}")
    bad = lookahead(closes, decisions)
    if bad:
        blockers.append(f"lookahead at cuts {bad}")

    o, c, cs = opens.loc[:END], closes.loc[:END], cash.loc[:END]
    sim = lambda W, bps: multi.simulate(o, c, cs, fills, W, bps)          # noqa: E731
    k = len(data_e3.SLEEVES)
    W_ov, W_fx = 0.25 * S, np.full((len(fills), k), 0.25)
    ov, fx = {b: sim(W_ov, b) for b in (COSTS, STRESS)}, {b: sim(W_fx, b) for b in (COSTS, STRESS)}
    m_ov, m_fx = multi.summary(ov[COSTS]), multi.summary(fx[COSTS])
    xbar = m_ov["exposure"]
    matched = sim(np.full((len(fills), k), xbar / k), COSTS)
    spy60 = sim(np.tile([0.6, 0, 0, 0], (len(fills), 1)), COSTS)
    spy = sim(np.tile([1.0, 0, 0, 0], (len(fills), 1)), COSTS)

    rng = np.random.default_rng(SEED)
    shifts = rng.integers(MIN_SHIFT, N_MONTHS - MIN_SHIFT + 1, size=N_RANDOM)
    rand_tot = {COSTS: np.empty(N_RANDOM), STRESS: np.empty(N_RANDOM)}
    paths = np.empty((N_RANDOM, len(ov[COSTS])))
    for i, sh in enumerate(shifts):
        Wr = 0.25 * np.roll(S, sh, axis=0)
        for b in (COSTS, STRESS):
            bt = sim(Wr, b)
            rand_tot[b][i] = bt["equity"].iloc[-1] - 1
            if b == COSTS:
                paths[i] = bt["equity"].to_numpy()
    p90_5, p50_5 = np.percentile(rand_tot[COSTS], 90), np.median(rand_tot[COSTS])
    p90_10 = np.percentile(rand_tot[STRESS], 90)

    r_ov, r_fx, cash_w = ov[COSTS]["r"], fx[COSTS]["r"], ov[COSTS]["cash"]
    sdiff = m_ov["sharpe"] - m_fx["sharpe"]
    m_ov10, m_fx10 = multi.summary(ov[STRESS]), multi.summary(fx[STRESS])
    yr = lambda r: (1 + r).groupby(r.index.year).prod() - 1               # noqa: E731
    ydiff = yr(r_ov) - yr(r_fx)
    best_year = int(ydiff.idxmax())
    keep = r_ov.index.year != best_year
    sdiff_wo = multi.sharpe(r_ov[keep], cash_w[keep]) - multi.sharpe(r_fx[keep], cash_w[keep])

    gates = {
        "1 Sharpe > fixed portfolio (5 bps)": sdiff > 0,
        "2 max drawdown <= 2/3 of fixed (5 bps)": abs(m_ov["maxdd"]) <= 2 / 3 * abs(m_fx["maxdd"]),
        "3 return > 90th pct random timing (5 bps)": m_ov["total"] > p90_5,
        "4 at 10 bps: gates 1 and 3 hold": m_ov10["sharpe"] > m_fx10["sharpe"] and m_ov10["total"] > p90_10,
        f"5 gate 1 holds without the best year ({best_year})": sdiff_wo > 0,
    }
    verdict = "INSUFFICIENT EVIDENCE" if blockers else ("PASS" if all(gates.values()) else "FAIL")

    p = engine.boot_p(r_ov, r_fx, cash_w)
    diffs = e2.boot_diffs(r_ov, r_fx, cash_w)
    ci = (float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)))
    exps = [r for r in rows if r["kind"] == "experiment" and r["status"] == "completed"]
    n_trials = len(exps) + 1
    prior = [float(r["sharpe"]) / np.sqrt(252) for r in exps if r["sharpe"]]
    dsr = engine.deflated_sharpe(r_ov, cash_w, n_trials, prior + [m_ov["sharpe"] / np.sqrt(252)])

    sleeves = []
    for i, s in enumerate(data_e3.SLEEVES):
        Wi = W_fx.copy()
        Wi[:, i] = 0.25 * S[:, i]
        alone = multi.summary(sim(Wi, COSTS))
        sleeves.append({"sleeve": s, "months_invested": int(S[:, i].sum()), "switches": int((S[:, i] != prev[:, i]).sum()),
                        "marginal_return_vs_fixed": alone["total"] - m_fx["total"],
                        "marginal_sharpe_vs_fixed": alone["sharpe"] - m_fx["sharpe"]})
    years = [{"year": int(y), "overlay": float(yr(r_ov)[y]), "fixed": float(yr(r_fx)[y]),
              "spy60": float(yr(spy60["r"])[y])} for y in yr(r_ov).index]

    run_id = f"R-{len(rows) + 1:04d}"
    commit = run.git("rev-parse", "--short", "HEAD")
    f = run.fmt
    run.RULES_VERSION = "E3"
    run.append({"run_id": run_id, "run_at": pd.Timestamp.now().isoformat(timespec="seconds"), "git_commit": commit,
                "dirty": False, "data_hash": data_hash, "kind": "experiment", "hyp": HYP, "variation": 0,
                "split": "train", "cost_bps": COSTS, "status": "completed", "entries": switches,
                "exposure": f(m_ov["exposure"]), "cagr": f(m_ov["cagr"], True), "sharpe": f(m_ov["sharpe"]),
                "maxdd": f(m_ov["maxdd"], True), "bh_cagr": f(m_fx["cagr"], True), "bh_sharpe": f(m_fx["sharpe"]),
                "bh_maxdd": f(m_fx["maxdd"], True), "matched_total": f(multi.summary(matched)["total"], True),
                "total": f(m_ov["total"], True), "sharpe_diff": f(sdiff), "p_boot": f(p),
                "stress_ok": gates["4 at 10 bps: gates 1 and 3 hold"], "dsr": f(dsr), "n_trials": n_trials,
                "passed": verdict == "PASS",
                "reason": f"E3 first judgment 2005-09..2014-12 vs fixed 25x4, pre-registered in E3_PREREG.md ({commit}): {verdict}",
                "random_p90": f(p90_5, True), "random_median": f(p50_5, True), "risk_cycles": switches})

    series = {"overlay": ov[COSTS], "fixed": fx[COSTS], "matched": matched, "spy60": spy60}
    daily = pd.DataFrame({f"{n}_equity": s["equity"] for n, s in series.items()})
    daily["overlay_exposure"] = ov[COSTS]["exposure"]
    daily["overlay_traded"] = ov[COSTS]["traded"]
    daily["fixed_traded"] = fx[COSTS]["traded"]
    daily["random_p05"], daily["random_p50"], daily["random_p95"] = np.percentile(paths, [5, 50, 95], axis=0)
    daily["sleeves_on"] = pd.Series(S.sum(axis=1), index=fills).reindex(daily.index).ffill()
    daily.to_csv(DAILY, float_format="%.8f")

    summ = {n: multi.summary(s) for n, s in series.items()} | {"spy": multi.summary(spy)}
    out = {"run_id": run_id, "commit": commit, "data_hash": data_hash, "verdict": verdict, "blockers": blockers,
           "window": [START, END], "months": len(fills), "first_decision": str(decisions[0].date()),
           "switches": switches, "gates": gates, "summary_5bps": summ,
           "summary_10bps": {"overlay": m_ov10, "fixed": m_fx10}, "matched_exposure": xbar,
           "random_timing": {"p50_5": p50_5, "p90_5": p90_5, "p90_10": p90_10,
                             "overlay_percentile_5": float((rand_tot[COSTS] < m_ov["total"]).mean())},
           "best_year": best_year, "sharpe_diff_without_best_year": sdiff_wo,
           "uncertainty": {"boot_p": p, "sharpe_diff_ci95": ci}, "dsr": dsr, "n_trials": n_trials,
           "sleeves": sleeves, "years": years,
           "signals": {str(d.date()): dict(zip(data_e3.SLEEVES, map(int, row))) for d, row in zip(decisions, S)}}
    OUT.write_text(json.dumps(out, indent=2, default=float) + "\n")

    pct = lambda x: f"{x:+.1%}"                                            # noqa: E731
    L = [f"# {run_id}: E3-01 multi-asset trend overlay, first judgment (round E3)", "",
         f"Pre-registration: [`E3_PREREG.md`](../E3_PREREG.md). Commit `{commit}`, data `{data_hash}`. "
         "Results `data/E3_result.json`, daily series `data/E3_daily.csv`, plots `reports/e3/`.", "",
         f"## Verdict: **{verdict}**" + (f" ({'; '.join(blockers)})" if blockers else ""), "",
         "| 2005-09-01 → 2014-12-31, 5 bps | overlay | fixed 25×4 | matched (ex-post) | SPY 60/40 | SPY |",
         "|---|---|---|---|---|---|"]
    for key, lab in [("total", "total return"), ("cagr", "CAGR"), ("vol", "volatility")]:
        L.append(f"| {lab} | " + " | ".join(pct(summ[n][key]) for n in ("overlay", "fixed", "matched", "spy60", "spy")) + " |")
    L.append("| Sharpe | " + " | ".join(f"{summ[n]['sharpe']:.3f}" for n in ("overlay", "fixed", "matched", "spy60", "spy")) + " |")
    L.append("| max drawdown | " + " | ".join(f"{summ[n]['maxdd']:.1%}" for n in ("overlay", "fixed", "matched", "spy60", "spy")) + " |")
    L.append("| avg exposure | " + " | ".join(f"{summ[n]['exposure']:.2f}" for n in ("overlay", "fixed", "matched", "spy60", "spy")) + " |")
    L += ["", f"- Months {len(fills)} (first decision {decisions[0].date()}), sleeve switches {switches}",
          f"- Sharpe diff vs fixed {sdiff:+.3f}; bootstrap p {p:.3f}; 95% interval {ci[0]:+.3f} … {ci[1]:+.3f}",
          f"- Random timing (1,000 joint shifts): median {p50_5:.1%}, 90th pct {p90_5:.1%}; overlay at the "
          f"{out['random_timing']['overlay_percentile_5']:.0%} percentile",
          f"- 10 bps: overlay Sharpe {m_ov10['sharpe']:.3f} vs fixed {m_fx10['sharpe']:.3f}; return {m_ov10['total']:.1%} vs random 90th pct {p90_10:.1%}",
          f"- Best year for the overlay: {best_year}; Sharpe diff without it {sdiff_wo:+.3f}",
          f"- Deflated Sharpe {dsr:.3f} over {n_trials} experiment trials", "",
          "| sleeve | months invested | switches | marginal return vs fixed | marginal Sharpe vs fixed |", "|---|---|---|---|---|"]
    L += [f"| {s['sleeve']} | {s['months_invested']} / {len(fills)} | {s['switches']} | {pct(s['marginal_return_vs_fixed'])} | "
          f"{s['marginal_sharpe_vs_fixed']:+.3f} |" for s in sleeves]
    L += ["", "| year | overlay | fixed | SPY 60/40 |", "|---|---|---|---|"]
    L += [f"| {y['year']} | {pct(y['overlay'])} | {pct(y['fixed'])} | {pct(y['spy60'])} |" for y in years]
    L += ["", "## Gates", ""] + [f"- {'PASS' if v else 'FAIL'}  {g}" for g, v in gates.items()] + [""]
    (run.NOTES / f"{run_id}_{HYP}_train_E3.md").write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
