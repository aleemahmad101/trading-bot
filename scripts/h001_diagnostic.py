"""Descriptive diagnostic of frozen H-001 vs BTC held at H-001's own average exposure (train only).

    .venv-ft/bin/python -I scripts/h001_diagnostic.py

Reuses the ledgered result bundles E-001R (0.15%/side) and E-001H (0.25%/side); runs no backtest and
appends nothing to the ledger. Benchmark = scripts/exposure.py convention: constant BTC fraction e = the run's
average exposure, rest in cash, daily rebalanced, no fees, BTC/USDT OKX 1h closes resampled to UTC days.

Outputs (data/diagnostics/): H001_monthly_gap.csv, H001_pair_pnl.csv, H001_diagnostic.json, H001_evidence.png
"""
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exposure import BTC_FILE, exposure_metrics  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "diagnostics"
LEDGER = ROOT / "data" / "trial_ledger.csv"
SPLITS = json.loads((ROOT / "splits.json").read_text())
TRAIN_START = pd.Timestamp(SPLITS["train"]["start"], tz="UTC")
TRAIN_END = pd.Timestamp(SPLITS["train"]["end"], tz="UTC")
STRAT = "H001_DonchianTrend"
RUNS = {"0.15": "E-001R", "0.25": "E-001H"}
EXPECT = {"E-001R": {"total_trades": 302, "profit_total_pct": 20.30, "wallet_max_dd_pct": 39.03,
                     "avg_exposure_pct": 32.85, "btc_matched_return_pct": 21.53},
          "E-001H": None}   # filled from the ledger row


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


def ledger_row(run_id):
    led = pd.read_csv(LEDGER, dtype=str)
    r = led[(led["id"] == run_id) & (led["status"] == "completed")].iloc[-1]
    return r


def load_bundle(zip_path):
    z = zipfile.ZipFile(zip_path)
    jname = [n for n in z.namelist() if n.endswith(".json") and not n.endswith("_config.json")][0]
    s = json.loads(z.read(jname))["strategy"][STRAT]
    t = pd.DataFrame(s["trades"])
    for c in ("open_date", "close_date"):
        t[c] = pd.to_datetime(t[c], utc=True)
    w = pd.read_feather(io.BytesIO(z.read([n for n in z.namelist() if n.endswith("_wallet.feather")][0])))
    w["date"] = pd.to_datetime(w["date"], utc=True)
    cfg = json.loads(z.read([n for n in z.namelist() if n.endswith("_config.json")][0]))
    return s, t, w, cfg


def guard(ts, what):
    """Every timestamp read must lie inside the train split (end exclusive, plus the final 00:00 mark)."""
    ts = pd.DatetimeIndex(ts)
    if ts.min() < TRAIN_START or ts.max() > TRAIN_END:
        sys.exit(f"REFUSED: {what} reaches outside train ({ts.min()} .. {ts.max()})")


def series(s, w):
    """Daily normalized equity (UTC day label, end-of-day value) for H-001 and the exposure-matched benchmark.

    Mirrors scripts/exposure.py exactly: the benchmark starts at the first hourly open at backtest start, then
    daily closes; the strategy uses its wallet total resampled to the same UTC days.
    """
    start, end = pd.Timestamp(s["backtest_start"], tz="UTC"), pd.Timestamp(s["backtest_end"], tz="UTC")
    tot = w.groupby("date")["total_quote"].sum()
    coins = w[w["currency"] != "USDT"].groupby("date")["total_quote"].sum().reindex(tot.index, fill_value=0.0)
    e = float((coins / tot).clip(0, 1).mean())
    btc = pd.read_feather(BTC_FILE)
    btc["date"] = pd.to_datetime(btc["date"], utc=True)
    h = btc.set_index("date").loc[start:end]
    guard(h.index, "BTC 1h benchmark data")
    px = pd.concat([pd.Series([h["open"].iloc[0]], index=[start - pd.Timedelta("1s")]),
                    h["close"].resample("1D").last().dropna()])
    r = px.pct_change().dropna()
    bench = (1 + e * r).cumprod()
    strat = tot.resample("1D").last().dropna() / float(s["starting_balance"])
    idx = bench.index.intersection(strat.index)
    df = pd.DataFrame({"h001": strat.reindex(idx), "btc_matched": bench.reindex(idx)})
    df.index.name = "day_utc"
    return df, e, px


def drawdown(x):
    return 1 - x / x.cummax()


def month_gap(df):
    prev = pd.DataFrame({"h001": [1.0], "btc_matched": [1.0]}, index=[df.index[0] - pd.Timedelta("1D")])
    d = pd.concat([prev, df]).diff().dropna()
    d["gap"] = d["h001"] - d["btc_matched"]
    m = d.groupby(d.index.strftime("%Y-%m")).sum()
    m.index.name = "month_utc"
    return m.rename(columns={"h001": "h001_contrib", "btc_matched": "btc_contrib", "gap": "gap_contrib"})


def pair_table(t):
    g = t.groupby("pair")
    tab = pd.DataFrame({"trades": g.size(), "net_pnl_usdt": g["profit_abs"].sum(),
                        "avg_pnl_usdt": g["profit_abs"].mean(), "avg_return_pct": 100 * g["profit_ratio"].mean(),
                        "win_rate_pct": 100 * g["profit_abs"].apply(lambda x: (x > 0).mean()),
                        "force_exits": g["exit_reason"].apply(lambda x: (x == "force_exit").sum())})
    return tab.sort_values("net_pnl_usdt", ascending=False)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                    text=True).stdout.strip(),
           "train": [str(TRAIN_START), str(TRAIN_END)], "costs": {}, "inputs": {}}
    pairs_cfg, months, pairs = None, {}, {}
    for cost, rid in RUNS.items():
        row = ledger_row(rid)
        zp = ROOT / row["result_file"].replace("\\", "/")
        s, t, w, cfg = load_bundle(zp)
        pairs_cfg = cfg["exchange"]["pair_whitelist"]
        guard([pd.Timestamp(s["backtest_start"], tz="UTC"), pd.Timestamp(s["backtest_end"], tz="UTC")], rid)
        guard(w["date"], f"{rid} wallet")
        guard(pd.concat([t["open_date"], t["close_date"]]), f"{rid} trades")
        res["inputs"][rid] = {"result_zip": str(zp.relative_to(ROOT)), "sha256_16": sha(zp),
                              "freqtrade": s.get("freqtrade_version") or "2026.10", "fee": float(row["fee"])}
        em = exposure_metrics(zp, STRAT, s["backtest_start"], s["backtest_end"])
        df, e, px = series(s, w)
        final_w = float(w[w["date"] == w["date"].max()]["total_quote"].sum())
        dd_wallet = float(drawdown(w.groupby("date")["total_quote"].sum()).max())
        m = month_gap(df)
        months[cost], pairs[cost] = m, pair_table(t)
        led_vals = {"total_trades": int(row["total_trades"]), "profit_total_pct": float(row["profit_total_pct"]),
                    "wallet_max_dd_pct": float(row["wallet_max_dd_pct"]),
                    "avg_exposure_pct": float(row["avg_exposure_pct"]),
                    "btc_matched_return_pct": float(row["btc_matched_return_pct"])}
        recomputed = {"total_trades": int(s["total_trades"]), "profit_total_pct": round(100 * s["profit_total"], 2),
                      "wallet_max_dd_pct": round(100 * dd_wallet, 2), "avg_exposure_pct": round(100 * e, 2),
                      "btc_matched_return_pct": round(100 * (df["btc_matched"].iloc[-1] - 1), 2)}
        expect = EXPECT[rid] or led_vals
        diffs = {k: round(recomputed[k] - expect[k], 4) for k in expect}
        if any(abs(v) > 0.011 for v in diffs.values()):            # beyond 2-decimal rounding
            sys.exit(f"STOP: {rid} does not reconcile with the ledger: {diffs}")
        realized = float(t["profit_abs"].sum())
        gap_sum = float(m["gap_contrib"].sum())
        terminal_gap = float(df["h001"].iloc[-1] - df["btc_matched"].iloc[-1])
        worst = m["gap_contrib"].nsmallest(3)
        best = m["gap_contrib"].nlargest(3)
        res["costs"][cost] = {
            "run": rid, "exposure_e": round(e, 6),
            "ledger": led_vals, "recomputed": recomputed, "diff_vs_expected": diffs,
            "exposure_py_check": {"btc_matched_return_pct": em["btc_matched_return_pct"],
                                  "avg_exposure_pct": em["avg_exposure_pct"]},
            "h001_return_pct": round(100 * (df["h001"].iloc[-1] - 1), 4),
            "btc_matched_return_pct": round(100 * (df["btc_matched"].iloc[-1] - 1), 4),
            "terminal_gap_pp": round(100 * terminal_gap, 4),
            "sum_monthly_gap_pp": round(100 * gap_sum, 4),
            "sum_check_abs_err_pp": round(100 * abs(gap_sum - terminal_gap), 8),
            "h001_max_dd_daily_pct": round(100 * float(drawdown(df["h001"]).max()), 2),
            "btc_matched_max_dd_daily_pct": round(100 * float(drawdown(df["btc_matched"]).max()), 2),
            "worst_months_pp": {k: round(100 * v, 3) for k, v in worst.items()},
            "best_months_pp": {k: round(100 * v, 3) for k, v in best.items()},
            "gap_without_worst_month_pp": round(100 * (gap_sum - worst.iloc[0]), 3),
            "months_negative": int((m["gap_contrib"] < 0).sum()), "months_total": len(m),
            "pnl_reconciliation": {"sum_trade_profit_abs": round(realized, 2),
                                   "final_balance_minus_start": round(s["final_balance"] - s["starting_balance"], 2),
                                   "wallet_final_mark_minus_start": round(final_w - s["starting_balance"], 2),
                                   "force_exits_at_end": int((t["exit_reason"] == "force_exit").sum()),
                                   "open_trades_at_end": int(t["is_open"].sum())},
            "trade_concentration": {"top5_trades_share_of_net_pct": round(100 * t["profit_abs"].nlargest(5).sum() / realized, 1),
                                    "net_without_top5_usdt": round(realized - t["profit_abs"].nlargest(5).sum(), 2)},
            "timing": {"start": s["backtest_start"], "end": s["backtest_end"], "days": len(df),
                       "benchmark_first_price": "BTC 1h open at backtest start",
                       "benchmark_last_price": f"close of the 1h candle opening {px.index[-1].date()} 00:00 UTC "
                                               "(last daily close label = end day)"},
        }
    # data coverage + hashes of every candle file the runs read (train-guarded)
    res["inputs"]["candles"] = {}
    for p in pairs_cfg:
        f = ROOT / "user_data" / "data" / "okx" / f"{p.replace('/', '_')}-4h.feather"
        d = pd.read_feather(f, columns=["date"])["date"]
        d = pd.to_datetime(d, utc=True)
        inside = d[(d >= TRAIN_START) & (d < TRAIN_END)]
        res["inputs"]["candles"][p] = {"file": str(f.relative_to(ROOT)), "sha256_16": sha(f),
                                       "train_candles": int(len(inside)), "expected": 6576}
    res["inputs"]["btc_1h"] = {"file": str(BTC_FILE.relative_to(ROOT)), "sha256_16": sha(BTC_FILE)}

    mt = months["0.15"].add_suffix("_015").join(months["0.25"].add_suffix("_025"))
    (mt * 100).round(4).to_csv(OUT / "H001_monthly_gap.csv")   # percentage points of starting capital
    pt = pairs["0.15"].add_suffix("_015").join(pairs["0.25"][["trades", "net_pnl_usdt", "avg_pnl_usdt"]].add_suffix("_025"))
    pt.round(3).to_csv(OUT / "H001_pair_pnl.csv")
    res["pairs_losing_015"] = int((pairs["0.15"]["net_pnl_usdt"] < 0).sum())
    res["top3_pairs_share_of_net_015_pct"] = round(100 * pairs["0.15"]["net_pnl_usdt"].nlargest(3).sum()
                                                   / pairs["0.15"]["net_pnl_usdt"].sum(), 1)
    res["year_gap_pp_015"] = (months["0.15"].groupby(months["0.15"].index.str[:4])["gap_contrib"].sum() * 100).round(3).to_dict()
    (OUT / "H001_diagnostic.json").write_text(json.dumps(res, indent=1, default=str))
    figure(res)
    print(json.dumps({k: res["costs"][k] for k in res["costs"]}, indent=1, default=str)[:6000])


def figure(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    bg, fg, sub, grid = "#111821", "#e6edf3", "#9fb0c3", "#243040"
    blue, green, amber, red = "#5aaef5", "#63d6b8", "#fdca6e", "#ff8a8a"
    plt.rcParams.update({"font.size": 9, "text.color": fg, "axes.labelcolor": sub, "xtick.color": sub,
                         "ytick.color": sub, "axes.edgecolor": "#3a4a5c", "axes.facecolor": bg})
    # every plotted value comes from the exported artifacts
    m = pd.read_csv(OUT / "H001_monthly_gap.csv", index_col=0)
    pt = pd.read_csv(OUT / "H001_pair_pnl.csv", index_col=0)
    zp = ROOT / res["inputs"]["E-001R"]["result_zip"]
    s, t, w, _ = load_bundle(zp)
    df, e, _ = series(s, w)
    c15, c25 = res["costs"]["0.15"], res["costs"]["0.25"]

    fig = plt.figure(figsize=(15, 9), facecolor=bg)
    gs = fig.add_gridspec(2, 3, width_ratios=[1.6, 1.6, 1], height_ratios=[1, 1], hspace=0.42, wspace=0.28,
                          left=0.06, right=0.98, top=0.86, bottom=0.08)
    fig.text(0.06, 0.95, "H-001's gap to matched BTC is large monthly swings that net out, not one bad month", fontsize=17, weight="bold", color=fg)
    fig.text(0.06, 0.915, f"E-001R / E-001H · OKX spot · 18 pairs · 4h · train {c15['timing']['start'][:10]}→"
                          f"{c15['timing']['end'][:10]} UTC · benchmark: BTC + cash at H-001's own avg exposure "
                          f"({100 * c15['exposure_e']:.2f}%), daily rebalanced, no fees", fontsize=9.5, color=sub)

    ax = fig.add_subplot(gs[0, 0])
    ax.plot(df.index, 100 * (df["h001"] - 1), color=blue, lw=1.2, label=f"H-001 {c15['h001_return_pct']:+.2f}%")
    ax.plot(df.index, 100 * (df["btc_matched"] - 1), color=amber, lw=1.2,
            label=f"BTC matched to H-001 {c15['btc_matched_return_pct']:+.2f}%")
    ax.set_title("Normalized equity, 0.15% cost per side", color=fg, fontsize=11)
    ax.set_ylabel("return on starting capital (%)"); ax.grid(color=grid, lw=0.6)
    ax.legend(facecolor=bg, edgecolor="#3a4a5c", fontsize=8.5, loc="upper left")

    ax = fig.add_subplot(gs[1, 0], sharex=ax)
    ax.fill_between(df.index, -100 * drawdown(df["h001"]), color=blue, alpha=0.35, lw=0,
                    label=f"H-001 max {c15['h001_max_dd_daily_pct']:.1f}% (daily)")
    ax.plot(df.index, -100 * drawdown(df["btc_matched"]), color=amber, lw=1.1,
            label=f"BTC matched max {c15['btc_matched_max_dd_daily_pct']:.1f}%")
    ax.set_title("Drawdown, 0.15% cost per side", color=fg, fontsize=11)
    ax.set_ylabel("% below running peak"); ax.grid(color=grid, lw=0.6)
    import matplotlib.dates as mdates
    ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(facecolor=bg, edgecolor="#3a4a5c", fontsize=8.5, loc="lower left")

    ax = fig.add_subplot(gs[:, 1])
    g = m["gap_contrib_015"]
    cols = [green if v > 0 else red for v in g]
    ypos = np.arange(len(g))[::-1]
    ax.barh(ypos, g.values, color=cols, height=0.75)
    ax.set_yticks(ypos); ax.set_yticklabels(g.index, fontsize=6.8)
    extremes = list(c15["worst_months_pp"]) + list(c15["best_months_pp"])
    for y, (k, v) in zip(ypos, g.items()):
        if k in extremes:
            ax.text(v + (0.25 if v > 0 else -0.25), y, f"{v:+.2f}", va="center", ha="left" if v > 0 else "right",
                    fontsize=8, color=fg)
    ax.set_xlim(-24, 34)
    ax.axvline(0, color="#5c6e82", lw=0.8)
    ax.set_title("Monthly gap contribution vs matched BTC (pp)", color=fg, fontsize=11)
    ax.set_xlabel("Δ H-001 normalized equity − Δ matched BTC, summed per UTC month")
    ax.grid(axis="x", color=grid, lw=0.6)
    ax.text(0.985, 0.995,
            f"0.15%: sum {c15['sum_monthly_gap_pp']:+.2f} pp = terminal mark gap\n{c15['months_negative']}/{c15['months_total']} months negative\n"
            f"without worst month ({list(c15['worst_months_pp'])[0]}):\n{c15['gap_without_worst_month_pp']:+.2f} pp (concentration check)\n"
            f"0.25%: sum {c25['sum_monthly_gap_pp']:+.2f} pp\nwithout worst: {c25['gap_without_worst_month_pp']:+.2f} pp",
            transform=ax.transAxes, fontsize=8, color=sub, va="top", ha="right")

    ax = fig.add_subplot(gs[:, 2])
    p = pt["net_pnl_usdt_015"].sort_values()
    ax.barh(range(len(p)), p.values, color=[green if v > 0 else red for v in p], height=0.7)
    ax.set_yticks(range(len(p)))
    ax.set_yticklabels([f"{k.split('/')[0]} ({int(pt.loc[k, 'trades_015'])})" for k in p.index], fontsize=8)
    for i, v in enumerate(p.values):
        ax.text(v + (40 if v > 0 else -40), i, f"{v:+,.0f}", va="center", ha="left" if v > 0 else "right",
                fontsize=7.5, color=fg)
    ax.axvline(0, color="#5c6e82", lw=0.8)
    ax.set_title("Net trade P&L by pair, 0.15% (USDT)", color=fg, fontsize=11)
    ax.set_xlabel("completed trades incl. end-of-period force exits")
    ax.margins(x=0.25); ax.grid(axis="x", color=grid, lw=0.6)

    fig.text(0.06, 0.02, "Sources: data/diagnostics/H001_monthly_gap.csv, H001_pair_pnl.csv, H001_diagnostic.json "
             "(from E-001R/E-001H bundles). Segment rankings are exploratory. The pair panel is trade P&L, "
             "not a decomposition of the benchmark gap.", fontsize=8, color=sub)
    fig.savefig(OUT / "H001_evidence.png", dpi=140, facecolor=bg)
    plt.close(fig)


if __name__ == "__main__":
    main()
