#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M0 evaluator: executable T+1 labels + selective high-confidence scorecard.

This replaces no model and tunes no threshold. It answers one question:
"Under the user-approved 90% high-confidence definition, does the current
deployed ML model clear the gates on the fixed holdout?"

Definitions live in scripts/ml/scorecard_targets.json.
Data: research/samples_v2.json + research/data/*.json (daily OHLC).
Model: research/ml_model_v2.json (RF, 51 features, tree JSON).
"""
import argparse
import glob
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_TARGETS = os.path.join(BASE, "scripts", "ml", "scorecard_targets.json")
DEFAULT_SAMPLES = os.path.join(BASE, "research", "samples_v2.json")
DEFAULT_DATA = os.path.join(BASE, "research", "data")
DEFAULT_MODEL = os.path.join(BASE, "research", "ml_model_v2.json")
DEFAULT_OUT = os.path.join(BASE, "research", "ml_v5", "ml_v5_eval_result.json")


def wilson(k, n, z=1.96):
    if n <= 0:
        return None
    p = k / n
    den = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / den
    h = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den
    return [round(max(0.0, c - h) * 100.0, 2), round(min(1.0, c + h) * 100.0, 2)]


def limit_pct(code):
    """Price limit in percent for A-share boards (ST not detectable here)."""
    c = str(code).zfill(6)
    if c.startswith(("300", "301", "688")):
        return 20.0
    if c.startswith(("8", "4", "920")):
        return 30.0
    return 10.0


def limit_threshold(code):
    return limit_pct(code) * 0.95


def is_one_word(bar):
    o, h, l, c = bar
    return (abs(h - l) <= 1e-9) or (abs(o - h) <= 1e-9 and abs(c - l) <= 1e-9)


def tree_predict(tree, x):
    """Evaluate one exported tree. f=-2/leaf and l=-1 marks a leaf."""
    node = 0
    while tree["l"][node] != -1:
        if x[tree["f"][node]] <= tree["t"][node]:
            node = tree["l"][node]
        else:
            node = tree["r"][node]
    return tree["v"][node]


def rf_predict(model, x):
    trees = model["trees"]
    avg = sum(tree_predict(t, x) for t in trees) / float(len(trees))
    # 旧 ml2 导出（export_ml_model_v2.py 旧版）的 v 是 class 0 概率；
    # 新导出显式带 vClass=1 时直接返回 class 1。当前 ml_model_v2.json 无字段，默认按 0 处理。
    if model.get("vClass", 0) == 1:
        return avg
    return 1.0 - avg


def auc_score(rows):
    """Rank AUC of p against executable winNet; no external dependency."""
    pairs = [(float(r["p"]), 1 if r["winNet"] else 0) for r in rows if r.get("p") is not None]
    npos = sum(y for _, y in pairs)
    nneg = len(pairs) - npos
    if npos == 0 or nneg == 0:
        return None
    pairs.sort(key=lambda z: z[0])
    ranks = [0.0] * len(pairs)
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        i = j + 1
    rank_sum_pos = sum(ranks[i] for i, (_, y) in enumerate(pairs) if y == 1)
    auc = (rank_sum_pos - npos * (npos + 1) / 2.0) / (npos * nneg)
    return round(auc, 4)


def load_daily(data_dir):
    out = {}
    for f in glob.glob(os.path.join(data_dir, "*.json")):
        if os.path.basename(f).startswith("IDX_"):
            continue
        j = json.load(open(f, encoding="utf-8"))
        code = str(j.get("code", "")).zfill(6)
        out[code] = {
            b["day"]: (float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]))
            for b in j.get("daily", [])
        }
    return out


def load_regimes(data_dir, index_symbol, lookback):
    path = os.path.join(data_dir, "IDX_%s.json" % index_symbol)
    if not os.path.exists(path):
        return {}, {"error": "missing %s" % path}
    j = json.load(open(path, encoding="utf-8"))
    days = [(b["day"], float(b["close"])) for b in j.get("daily", [])]
    days.sort()
    out = {}
    for i in range(lookback, len(days)):
        d, c = days[i]
        r = (c / days[i - lookback][1] - 1.0) * 100.0
        if r >= 3.0:
            out[d] = "strong"
        elif r <= -3.0:
            out[d] = "weak"
        else:
            out[d] = "neutral"
    return out, {"index": index_symbol, "lookback": lookback, "rule": ">=+3 strong, <=-3 weak, else neutral"}


def flatten_signal(s, daily, regimes, model_features):
    code = str(s.get("code", "")).zfill(6)
    date = s.get("date")
    price = float(s.get("price") or 0.0)
    f = s.get("f") or {}
    day_ret = float(f.get("dayRet", 0.0) or 0.0)
    next_day = s.get("nextDate")
    bar = daily.get(code, {}).get(next_day)
    near_limit = abs(day_ret) >= limit_threshold(code)
    rec = {
        "code": code, "date": date, "cut": s.get("cut"), "price": price,
        "nextDate": next_day, "dayRet": day_ret,
        "exitRet": float(s.get("exitRet", 0.0) or 0.0),
        "exitType": s.get("exitType"),
        "winTarget": int(bool(s.get("win"))),
        "nextOpenRet": float(s.get("nextOpenRet", 0.0) or 0.0),
        "nearLimit": bool(near_limit),
        "regime": regimes.get(date, "unknown"),
    }
    rec["p"] = round(rf_predict(
        {"trees": _MODEL_CACHE["trees"], "vClass": _MODEL_CACHE.get("vClass", 0)},
        [float(f.get(k, 0.0) or 0.0) for k in model_features]
    ), 6) if _MODEL_CACHE else None
    if bar is None:
        rec.update(eligible=False, excludeReason="missing_next", nextOpenRetCalc=None,
                   nextCloseRet=None, nextCloseRetCalc=None, oneWord=False,
                   winNet=False, winOpenNet=False, winCloseNet=False)
        return rec
    o, h, l, c = bar
    calc_open = (o / price - 1.0) * 100.0 if price else None
    calc_close = (c / price - 1.0) * 100.0 if price else None
    one_word = is_one_word(bar)
    net = rec["exitRet"] - 0.25
    rec.update(
        nextOpenRetCalc=round(calc_open, 4) if calc_open is not None else None,
        nextCloseRet=round(calc_close, 4) if calc_close is not None else None,
        nextCloseRetCalc=round(calc_close, 4) if calc_close is not None else None,
        oneWord=bool(one_word),
        winNet=bool(net > 0.0),
        winOpenNet=bool(calc_open is not None and (calc_open - 0.25) > 0.0),
        winCloseNet=bool(calc_close is not None and (calc_close - 0.25) > 0.0),
        net=round(net, 4),
    )
    reasons = []
    if near_limit:
        reasons.append("near_limit_cut")
    if one_word:
        reasons.append("one_word_next")
    if not price:
        reasons.append("bad_price")
    rec["eligible"] = len(reasons) == 0
    rec["excludeReason"] = ",".join(reasons)
    return rec


_MODEL_CACHE = {}


def compact_row(r):
    return {k: r[k] for k in (
        "code", "date", "cut", "price", "nextDate", "dayRet", "exitRet", "exitType",
        "winTarget", "nextOpenRet", "nearLimit", "oneWord", "eligible", "excludeReason",
        "p", "net", "winNet", "winOpenNet", "winCloseNet", "regime"
    )}


def metrics(rows, th=None, require_eligible=True):
    elig = [r for r in rows if (r["eligible"] or not require_eligible)]
    sel = [r for r in elig if (th is None or r["p"] >= th)]
    n = len(sel)
    denom = len(elig)
    if n == 0:
        return {"th": th, "n": 0, "eligible_n": denom, "coverage": 0.0,
                "winNet": None, "avgNet": None, "wilson": None, "regimes": 0,
                "regimeCounts": {}, "maxDrawdown": None, "gate_ok": False}
    wins = sum(1 for r in sel if r["winNet"])
    w = wilson(wins, n)
    auc = auc_score(sel)
    avg_net = sum(r["net"] for r in sel) / n
    # cumulative equal-weight curve by date order; max drawdown in percent
    ordered = sorted(sel, key=lambda r: (r["date"], r["code"]))
    eq = 1.0
    peak = 1.0
    mdd = 0.0
    for r in ordered:
        eq *= 1.0 + r["net"] / 100.0
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1.0)
    rc = dict(Counter(r["regime"] for r in sel))
    out = {
        "th": th, "n": n, "eligible_n": denom,
        "coverage": round(100.0 * n / denom, 2) if denom else 0.0,
        "winNet": round(100.0 * wins / n, 2), "avgNet": round(avg_net, 3),
        "auc": auc,
        "wilson": w, "regimes": len([k for k in rc if k != "unknown"]),
        "regimeCounts": rc,
        "maxDrawdown": round(mdd * 100.0, 2),
        "targetWin": round(100.0 * sum(1 for r in sel if r["winTarget"]) / n, 2),
        "openWin": round(100.0 * sum(1 for r in sel if r["winOpenNet"]) / n, 2),
        "closeWin": round(100.0 * sum(1 for r in sel if r["winCloseNet"]) / n, 2),
    }
    return out


def gate_ok(m, t):
    if not m or not m.get("n"):
        return False
    p = t["primary"]
    return bool(
        m["n"] >= p["sample_min"]
        and (m["coverage"] / 100.0) >= p["coverage_min"]
        and m["winNet"] >= p["precision_min"] * 100.0
        and m["wilson"] is not None and m["wilson"][0] >= p["wilson_lower_min"]
        and m["regimes"] >= p["regimes_min"]
        and m["maxDrawdown"] is not None and m["maxDrawdown"] >= -abs(p["max_drawdown_max_pct"])
    )


def evaluate(rows, thresholds, targets):
    out = {}
    for name, subset in [("holdout", rows), ("all_dates", rows)]:
        elig = [r for r in subset if r["eligible"]]
        base = metrics(elig, None, require_eligible=False)
        base["gate_ok"] = False
        tiers = []
        for th in thresholds:
            m = metrics(elig, th, require_eligible=False)
            m["gate_ok"] = gate_ok(m, targets)
            tiers.append(m)
        pass_tiers = [m for m in tiers if m["gate_ok"]]
        best = max(tiers, key=lambda m: (m["winNet"] or -1, m["n"])) if tiers else None
        out[name] = {"n_all": len(subset), "eligible_n": len(elig), "base": base,
                     "tiers": tiers, "passed_tiers": pass_tiers, "best_by_win": best}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", default=DEFAULT_TARGETS)
    ap.add_argument("--samples", default=DEFAULT_SAMPLES)
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    targets = json.load(open(args.targets, encoding="utf-8"))
    model = json.load(open(args.model, encoding="utf-8"))
    _MODEL_CACHE["trees"] = model["trees"]
    _MODEL_CACHE["vClass"] = model.get("vClass", 0)
    model_features = model["features"]
    holdout = targets["holdout"]
    cut = holdout["cut"]

    daily = load_daily(args.data)
    regimes, regime_meta = load_regimes(args.data, targets["regime_rule"]["index"],
                                        targets["regime_rule"]["lookback"])
    samples_raw = json.load(open(args.samples, encoding="utf-8"))
    samples = [s for s in samples_raw["samples"] if s.get("cut") == cut]
    rows = [flatten_signal(s, daily, regimes, model_features) for s in samples]
    hold_rows = [r for r in rows if holdout["start"] <= r["date"] <= holdout["end"]]

    # data quality checks
    mism = []
    for r in rows:
        if r.get("nextOpenRetCalc") is not None:
            mism.append(abs(r["nextOpenRetCalc"] - r["nextOpenRet"]))
    ex = Counter(r["excludeReason"] or "eligible" for r in rows)
    regime_counts = dict(Counter(r["regime"] for r in rows))

    res = {
        "meta": {
            "script": "scripts/ml/eval_v5.py",
            "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "targets": args.targets,
            "samples": args.samples,
            "data": args.data,
            "model": args.model,
            "model_version": model.get("version"),
            "model_algo": model.get("algo"),
            "model_features": len(model_features),
            "cut": cut,
            "holdout": holdout,
            "cost_pct": targets["primary"]["cost_pct_round_trip"],
            "n_samples_total": len(samples_raw["samples"]),
            "n_cut": len(samples),
            "n_holdout": len(hold_rows),
            "eligible_holdout": sum(1 for r in hold_rows if r["eligible"]),
            "exclusions": dict(ex),
            "next_open_max_abs_diff": round(max(mism), 4) if mism else None,
            "next_open_mismatch_gt_001": sum(1 for x in mism if x > 0.01),
            "regime_counts_holdout": dict(Counter(r["regime"] for r in hold_rows if r["eligible"])),
            "regime_meta": regime_meta,
            "definitions": targets["primary"],
        },
        "evaluation": evaluate(hold_rows, targets["thresholds"], targets),
    }
    # For "all_dates" use all rows, not just holdout
    res["evaluation"]["all_dates"] = evaluate(rows, targets["thresholds"], targets)["all_dates"]
    res["prior_p1"] = {"note": "P1 results are in research/ml_v4_result.json; scorecard.py merges them."}

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

    h = res["evaluation"]["holdout"]
    print("M0 eval:", args.out)
    print("holdout", holdout["start"], "..", holdout["end"], "n_all", h["n_all"], "eligible", h["eligible_n"])
    print("base", json.dumps(h["base"], ensure_ascii=False)[:300])
    print("tiers:")
    for m in h["tiers"]:
        print(" ", m["th"], "n", m["n"], "cov", m["coverage"], "winNet", m["winNet"],
              "avgNet", m["avgNet"], "wilson", m["wilson"], "regimes", m["regimes"],
              "mdd", m["maxDrawdown"], "PASS" if m["gate_ok"] else "")
    print("passed_tiers", len(h["passed_tiers"]))
    print("exclusions", ex)


if __name__ == "__main__":
    main()
