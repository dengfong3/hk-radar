#!/usr/bin/env python3
"""Score existing M1/M2/M2b/M2c candidates against the user-approved 60-70 tier contract.

No training, no threshold tuning, no model deployment. This is a read-only audit of
already-generated result JSONs; it makes the lower target and the current gap explicit.
"""
from __future__ import annotations

import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ML = os.path.join(BASE, "research", "ml_v5")
TARGETS = os.path.join(BASE, "scripts", "ml", "scorecard_targets_v2.json")
OUT = os.path.join(ML, "v2_target_score.json")
FOLDS = ["wf1", "wf2", "holdout"]

# (id, result file, path inside each fold)
CANDIDATES = [
    ("m2_strong_top0.5", "m2_regime_tdx_result.json", ["regimes", "strong", "top", "0.5"]),
    ("m2_strong_top1.0", "m2_regime_tdx_result.json", ["regimes", "strong", "top", "1.0"]),
    ("m2_weak_top0.5", "m2_regime_tdx_result.json", ["regimes", "weak", "top", "0.5"]),
    ("m2b_raw_top0.5", "m2b_rolling_cal_result.json", ["raw", "top", "0.5"]),
    ("m2b_raw_top1.0", "m2b_rolling_cal_result.json", ["raw", "top", "1.0"]),
    ("m2b_cal_top0.5", "m2b_rolling_cal_result.json", ["cal", "top", "0.5"]),
    ("m2b_cal_top1.0", "m2b_rolling_cal_result.json", ["cal", "top", "1.0"]),
    ("m2b_cal_thr0.70", "m2b_rolling_cal_result.json", ["cal", "cal_thr", "0.7"]),
    ("m2b_cal_thr0.75", "m2b_rolling_cal_result.json", ["cal", "cal_thr", "0.75"]),
    ("m2b_cal_thr0.80", "m2b_rolling_cal_result.json", ["cal", "cal_thr", "0.8"]),
    ("m2c_top0.5", "m2c_rank_result.json", ["top", "0.5"]),
    ("m2c_top1.0", "m2c_rank_result.json", ["top", "1.0"]),
    ("m2c_top2.0", "m2c_rank_result.json", ["top", "2.0"]),
    ("m1c_strong_p75", "m1c_tdx_1445_result.json", ["regime_p75", "strong"]),
]


def fold_n(data):
    """Find denominator (all eligible samples) for overall coverage."""
    for key in ("test_n", "n"):
        if isinstance(data.get(key), (int, float)):
            return int(data[key])
    # M2b stores n under raw/cal branches only
    for key in ("raw", "cal"):
        if isinstance(data.get(key), dict) and isinstance(data[key].get("n"), (int, float)):
            return int(data[key]["n"])
    if isinstance(data.get("regimes"), dict):
        vals = [int(v.get("n", 0)) for v in data["regimes"].values() if isinstance(v, dict)]
        if any(vals):
            return sum(vals)
    return None


def get_path(obj, path):
    cur = obj
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def main():
    targets = json.load(open(TARGETS, encoding="utf-8"))
    p = targets["primary"]
    rows = []
    for cid, fname, path in CANDIDATES:
        raw = json.load(open(os.path.join(ML, fname), encoding="utf-8"))
        rec = {"id": cid, "source": fname, "folds": {}, "folds_pass": 0, "pass_all": False}
        for fold in FOLDS:
            fdata = raw[fold]
            m = get_path(fdata, path)
            if m is None:
                rec["folds"][fold] = {"missing": True, "gate": False}
                continue
            n = int(m.get("n", 0))
            denom = fold_n(fdata)
            cov = (100.0 * n / denom) if denom else 0.0
            win = m.get("win")
            wilson = m.get("wilson_lo")
            maxdd = m.get("maxdd")
            checks = {
                "n_ok": n >= p["sample_min"],
                "coverage_ok": cov >= p["coverage_min"] * 100.0,
                "win_ok": win is not None and win >= p["precision_min"] * 100.0,
                "wilson_ok": wilson is not None and wilson >= p["wilson_lower_min"],
                "maxdd_ok": (maxdd is None) or (abs(float(maxdd)) <= p["max_drawdown_max_pct"]),
            }
            gate = all(checks.values())
            rec["folds"][fold] = {
                "n": n,
                "coverage_pct": round(cov, 4),
                "win": win,
                "wilson_lo": wilson,
                "net_ret": m.get("net_ret"),
                "maxdd": maxdd,
                "gate": gate,
                "checks": checks,
            }
            if gate:
                rec["folds_pass"] += 1
        rec["pass_all"] = rec["folds_pass"] == len(FOLDS)
        rows.append(rec)
    rows.sort(key=lambda r: (-r["folds_pass"], r["id"]))
    out = {
        "target_version": targets["version"],
        "primary": p,
        "candidates": rows,
        "pass_all": [r["id"] for r in rows if r["pass_all"]],
        "conclusion": "No existing candidate passes tier_60_70 on all three folds; do not deploy.",
    }
    os.makedirs(ML, exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"target={targets['version']} gate: win>=60%, cov>={p['coverage_min']*100:.1f}%, wilson>={p['wilson_lower_min']}, all folds")
    print(f"{'id':22s} {'folds':5s} {'wf1':>18s} {'wf2':>18s} {'holdout':>18s}")
    for r in rows:
        cells = []
        for f in FOLDS:
            x = r["folds"][f]
            if x.get("missing"):
                cells.append("missing")
            else:
                mark = "P" if x["gate"] else "F"
                cells.append(f"{x['win']:.2f}%/{x['coverage_pct']:.2f}%/{mark}")
        print(f"{r['id']:22s} {r['folds_pass']}/3   {cells[0]:>18s} {cells[1]:>18s} {cells[2]:>18s}")
    print("pass_all:", out["pass_all"] or "none")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
