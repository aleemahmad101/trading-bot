"""Round E2: the single frozen evaluation of Q-004 on 2015-2020, as pre-registered in E2_PREREG.md.

    python -m eq.e2            # refuses unless E2_PREREG.md and this file are committed, and runs once only

Loads nothing after 2020-12-31. Logs one ledger row (rules E2), a note and data/E2_result.json.
"""
import json
import sys

import numpy as np
import pandas as pd

from . import cal, data, engine, run

HYP, VAR = "Q-004", 0
START, END = "2015-01-01", "2020-12-31"
DATA_HASH = "9026deec8530"
COSTS, STRESS, EXTRA = 2.0, 5.0, 10.0
TRAIN_EXPOSURE = 0.0892
MIN_CYCLES = 20
BLOCKS = [("2015-01-01", "2016-12-31"), ("2017-01-01", "2018-12-31"), ("2019-01-01", "2020-12-31")]
PREREG = run.ROOT / "E2_PREREG.md"
OUT = run.ROOT / "data" / "E2_result.json"


def window_frame(ticker):
    df = data.load(ticker, end=END)
    if df.index.max() > pd.Timestamp(END):
        raise AssertionError("data past the E2 window was loaded")
    return df


def boot_diffs(r_s, r_b, cash, block=20, n=2000, seed=20261202):
    """Circular block-bootstrap Sharpe differences (same scheme and seed as engine.boot_p), annualised."""
    rng = np.random.default_rng(seed)
    a, b, c = r_s.to_numpy(), r_b.to_numpy(), cash.to_numpy()
    T = len(a)
    k = int(np.ceil(T / block))
    idx = ((rng.integers(0, T, size=(n, k))[:, :, None] + np.arange(block)) % T).reshape(n, -1)[:, :T]
    ea, eb = a[idx] - c[idx], b[idx] - c[idx]
    return (ea.mean(1) / ea.std(1, ddof=1) - eb.mean(1) / eb.std(1, ddof=1)) * np.sqrt(252)


def trades(bt):
    """One row per trade: entry at an open, exit at a later open. Uses every day the position earns."""
    w_in = bt["w"]
    w_over = w_in.shift(1).fillna(0.0)      # weight held over the night before each day
    live = (w_in > 0) | (w_over > 0)
    starts = (w_in > 0) & (w_over == 0)
    tid = starts.cumsum().where(live)
    out = []
    for k, g in bt[live].groupby(tid[live]):
        out.append({"entry": str(g.index[0].date()), "exit_open": str(g.index[-1].date()), "days": len(g),
                    "ret": float((1 + g["r"]).prod() - 1), "log": float(np.log1p(g["r"]).sum()), "id": int(k)})
    return out, tid


def main():
    rows = run.ledger()
    if any(r["hyp"] == HYP and r["split"] == "validation" and r.get("rules") == "E2" for r in rows):
        sys.exit("REFUSED: the E2 evaluation of Q-004 has already run (one run only).")
    dirty = run.git("status", "--porcelain", "--", "eq", "hypotheses", "splits.json", "RULES.md",
                    "data/manifest.json", "E2_PREREG.md")
    if dirty or not run.git("ls-files", "--", "E2_PREREG.md"):
        sys.exit("REFUSED: commit E2_PREREG.md and the E2 code first (pre-registration).")
    blockers = []
    data_hash = data.check()
    if data_hash != DATA_HASH:
        blockers.append(f"data hash {data_hash} != frozen {DATA_HASH}")

    mod, _ = run.load_hyp(HYP)
    params = mod.META["variations"][VAR]
    fn = lambda d: mod.target(d, **params)          # noqa: E731
    df = window_frame("SPY")
    win = df.loc[START:]
    missing = cal.sessions(START, END).difference(win.index)
    if len(missing):
        blockers.append(f"missing sessions {[str(d.date()) for d in missing[:5]]}")
    bad = engine.lookahead_check(fn, df, START)
    if bad:
        blockers.append(f"lookahead at cuts {bad}")
    w = fn(df)

    res = {}
    for bps in (COSTS, STRESS, EXTRA):
        st = engine.returns(df, w, bps).loc[START:]
        bh = engine.returns(df, pd.Series(1.0, index=df.index), bps).loc[START:]
        res[bps] = (st, bh, engine.metrics(st), engine.metrics(bh))
    st, bh, m, mb = res[COSTS]
    expo = m["exposure"]
    mix = engine.metrics(engine.returns(df, pd.Series(expo, index=df.index), COSTS).loc[START:])
    mix_train = engine.metrics(engine.returns(df, pd.Series(TRAIN_EXPOSURE, index=df.index), COSTS).loc[START:])
    null2 = engine.random_timing(df, w, COSTS, START)
    null5 = engine.random_timing(df, w, STRESS, START)
    p90_2, p50_2, p90_5 = np.percentile(null2, 90), np.median(null2), np.percentile(null5, 90)
    rank2 = float((null2 < m["total"]).mean())
    cycles = engine.risk_cycles(st["w"])
    if cycles < MIN_CYCLES:
        blockers.append(f"{cycles} risk-on cycles < {MIN_CYCLES}")

    qdf = window_frame("QQQ")
    qst = engine.returns(qdf, fn(qdf), COSTS).loc[START:]
    qbh = engine.returns(qdf, pd.Series(1.0, index=qdf.index), COSTS).loc[START:]
    qm, qmb = engine.metrics(qst), engine.metrics(qbh)

    sdiff = m["sharpe"] - mb["sharpe"]
    sdiff5 = res[STRESS][2]["sharpe"] - res[STRESS][3]["sharpe"]
    blocks = []
    for a, b in BLOCKS:
        s_, b_ = st.loc[a:b], bh.loc[a:b]
        blocks.append({"block": f"{a[:4]}-{b[:4]}", "sharpe": engine.sharpe(s_["r"], s_["cash"]),
                       "bh_sharpe": engine.sharpe(b_["r"], b_["cash"]),
                       "total": float((1 + s_["r"]).prod() - 1), "bh_total": float((1 + b_["r"]).prod() - 1)})
    blocks_pos = sum(x["sharpe"] > x["bh_sharpe"] for x in blocks)
    p = engine.boot_p(st["r"], bh["r"], st["cash"])
    diffs = boot_diffs(st["r"], bh["r"], st["cash"])
    ci = (float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5)))

    exps = [r for r in rows if r["kind"] == "experiment" and r["status"] == "completed"]
    n_trials = len(exps) + 1
    prior = [float(r["sharpe"]) / np.sqrt(252) for r in exps if r["sharpe"]]
    dsr = engine.deflated_sharpe(st["r"], st["cash"], n_trials, prior + [m["sharpe"] / np.sqrt(252)])

    tr, tid = trades(st)
    logs = sorted((t["log"] for t in tr), reverse=True)
    trade_log = sum(logs)
    top5_share = sum(logs[:5]) / trade_log if trade_log else float("nan")
    best = max(tr, key=lambda t: t["log"]) if tr else None
    if best:
        r_wo = st["r"].where(tid != best["id"], st["cash"])         # best trade's days earn T-bills instead
        sdiff_wo_best = engine.sharpe(r_wo, st["cash"]) - mb["sharpe"]
    else:
        sdiff_wo_best = float("nan")
    years = []
    for y in range(2015, 2021):
        s_, b_ = st.loc[str(y)], bh.loc[str(y)]
        years.append({"year": y, "strategy": float((1 + s_["r"]).prod() - 1), "spy": float((1 + b_["r"]).prod() - 1),
                      "exposure": float(s_["w"].mean()), "entries": int(((s_["w"] > 0) & (s_["w"].shift(1, fill_value=0) == 0)).sum())})

    gates = {
        "1 Sharpe diff vs SPY > 0 (2 bps)": sdiff > 0,
        "2 return > 90th pct random timing (2 bps)": m["total"] > p90_2,
        "3 return > SPY/T-bill mix at same exposure": m["total"] > mix["total"],
        "4 at 5 bps: Sharpe diff > 0 and return > 90th pct random timing": sdiff5 > 0 and res[STRESS][2]["total"] > p90_5,
        "5 QQQ Sharpe diff > 0": qm["sharpe"] - qmb["sharpe"] > 0,
        "6 Sharpe diff > 0 in >= 2 of 3 two-year blocks": blocks_pos >= 2,
    }
    verdict = "INSUFFICIENT EVIDENCE" if blockers else ("PASS" if all(gates.values()) else "FAIL")

    run_id = f"R-{len(rows) + 1:04d}"
    commit = run.git("rev-parse", "--short", "HEAD")
    f = run.fmt
    run.RULES_VERSION = "E2"
    run.append({"run_id": run_id, "run_at": pd.Timestamp.now().isoformat(timespec="seconds"), "git_commit": commit,
                "dirty": False, "data_hash": data_hash, "kind": "experiment", "hyp": HYP, "variation": VAR,
                "split": "validation", "cost_bps": COSTS, "status": "completed", "entries": m["entries"],
                "exposure": f(m["exposure"]), "cagr": f(m["cagr"], True), "sharpe": f(m["sharpe"]),
                "maxdd": f(m["maxdd"], True), "bh_cagr": f(mb["cagr"], True), "bh_sharpe": f(mb["sharpe"]),
                "bh_maxdd": f(mb["maxdd"], True), "matched_total": f(mix["total"], True), "total": f(m["total"], True),
                "sharpe_diff": f(sdiff), "p_boot": f(p), "subperiods_pos": blocks_pos,
                "stress_ok": gates["4 at 5 bps: Sharpe diff > 0 and return > 90th pct random timing"],
                "qqq_sharpe_diff": f(qm["sharpe"] - qmb["sharpe"]), "dsr": f(dsr), "n_trials": n_trials,
                "passed": verdict == "PASS", "reason": f"E2 frozen evaluation, pre-registered in E2_PREREG.md ({commit}): {verdict}",
                "random_p90": f(p90_2, True), "random_median": f(p50_2, True), "risk_cycles": cycles})

    out = {"run_id": run_id, "commit": commit, "data_hash": data_hash, "verdict": verdict, "blockers": blockers,
           "window": [START, END], "sessions": len(st), "gates": gates,
           "strategy": m, "spy": mb, "mix_same_exposure": mix, "mix_train_exposure": mix_train,
           "stress_5bps": {"strategy": res[STRESS][2], "spy": res[STRESS][3], "random_p90": p90_5},
           "extra_10bps": {"strategy": res[EXTRA][2], "spy": res[EXTRA][3]},
           "random_timing_2bps": {"median": p50_2, "p90": p90_2, "strategy_percentile": rank2},
           "qqq": {"strategy": qm, "qqq": qmb}, "blocks": blocks, "years": years,
           "uncertainty": {"boot_p": p, "sharpe_diff_ci95": ci}, "dsr": dsr, "n_trials": n_trials,
           "concentration": {"trades": len(tr), "top5_share_of_trade_log_return": top5_share,
                             "sharpe_diff_without_best_trade": sdiff_wo_best, "best_trade": best,
                             "worst_trade": min(tr, key=lambda t: t["log"]) if tr else None,
                             "win_rate": float(np.mean([t["ret"] > 0 for t in tr])) if tr else None},
           "trades": tr}
    OUT.write_text(json.dumps(out, indent=2, default=float) + "\n")

    pct = lambda x: f"{x:+.1%}"                     # noqa: E731
    L = [f"# {run_id}: Q-004 frozen evaluation on 2015-2020 (round E2)", "",
         f"Pre-registration: [`E2_PREREG.md`](../E2_PREREG.md). Commit `{commit}`, data `{data_hash}`. Result file `data/E2_result.json`.", "",
         f"## Verdict: **{verdict}**" + (f" ({'; '.join(blockers)})" if blockers else ""), "",
         "| 2015-01-02 → 2020-12-31 | Q-004 | SPY | SPY/T-bill at same exposure | at train exposure 8.92% |", "|---|---|---|---|---|",
         f"| total return | {pct(m['total'])} | {pct(mb['total'])} | {pct(mix['total'])} | {pct(mix_train['total'])} |",
         f"| CAGR | {pct(m['cagr'])} | {pct(mb['cagr'])} | {pct(mix['cagr'])} | {pct(mix_train['cagr'])} |",
         f"| Sharpe | {m['sharpe']:.3f} | {mb['sharpe']:.3f} | {mix['sharpe']:.3f} | {mix_train['sharpe']:.3f} |",
         f"| max drawdown | {m['maxdd']:.1%} | {mb['maxdd']:.1%} | {mix['maxdd']:.1%} | {mix_train['maxdd']:.1%} |",
         f"| exposure | {m['exposure']:.3f} | 1.000 | {m['exposure']:.3f} | 0.089 |", "",
         f"- Trades {len(tr)}, risk-on cycles {cycles}, turnover {m['turnover_yr']:.1f}x/yr, win rate {out['concentration']['win_rate']:.0%}",
         f"- Sharpe diff vs SPY {sdiff:+.3f}; bootstrap p {p:.3f}; 95% interval {ci[0]:+.3f} … {ci[1]:+.3f}",
         f"- Random timing (1,000 shifts): median {p50_2:.1%}, 90th pct {p90_2:.1%}; Q-004 at the {rank2:.0%} percentile",
         f"- 5 bps: Q-004 {res[STRESS][2]['total']:.1%} (Sharpe {res[STRESS][2]['sharpe']:.3f}) vs SPY Sharpe {res[STRESS][3]['sharpe']:.3f}; random 90th pct {p90_5:.1%}",
         f"- 10 bps (reported): Q-004 {res[EXTRA][2]['total']:.1%}, Sharpe {res[EXTRA][2]['sharpe']:.3f}",
         f"- QQQ: Sharpe {qm['sharpe']:.3f} vs {qmb['sharpe']:.3f} ({qm['sharpe'] - qmb['sharpe']:+.3f}); return {qm['total']:.1%} vs {qmb['total']:.1%}",
         f"- Deflated Sharpe {dsr:.3f} over {n_trials} experiment trials",
         f"- Concentration: best 5 trades = {top5_share:.0%} of summed trade log-return; Sharpe diff without the best trade {sdiff_wo_best:+.3f}", "",
         "| block | Q-004 Sharpe | SPY Sharpe | Q-004 return | SPY return |", "|---|---|---|---|---|"]
    L += [f"| {b['block']} | {b['sharpe']:.3f} | {b['bh_sharpe']:.3f} | {pct(b['total'])} | {pct(b['bh_total'])} |" for b in blocks]
    L += ["", "| year | Q-004 | SPY | exposure | entries |", "|---|---|---|---|---|"]
    L += [f"| {y['year']} | {pct(y['strategy'])} | {pct(y['spy'])} | {y['exposure']:.3f} | {y['entries']} |" for y in years]
    L += ["", "## Gates", ""] + [f"- {'PASS' if v else 'FAIL'}  {k}" for k, v in gates.items()] + [""]
    note = run.NOTES / f"{run_id}_{HYP}_validation_E2.md"
    note.write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
