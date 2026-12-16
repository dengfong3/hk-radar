#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 pilot: pre-registered walk-forward OOS on the current 397-stock sample.

This is deliberately an UNDERPOWERED pilot, not an M2 acceptance run:
- research/data bars5 starts 2026-07-06 (~83 trading days);
- 3 expanding walk-forward folds (10/10/7 days) + the untouched M0 holdout;
- a fresh RandomForest is trained per fold; no threshold tuning; no model export.

Protocol lives in scripts/ml/registry/ml_v5_walkforward_plan.json.
Executable labels/gates are reused from eval_v5.py (same M0 definitions).
"""
import io
import json
import os
import sys

import numpy as np
from sklearn.ensemble import RandomForestClassifier

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_v5 as E  # noqa: E402

SAMPLES = os.path.join(BASE, "research", "samples_v2.json")
DATA = os.path.join(BASE, "research", "data")
MODEL = os.path.join(BASE, "research", "ml_model_v2.json")
TARGETS = os.path.join(BASE, "scripts", "ml", "scorecard_targets.json")
OUT = os.path.join(BASE, "research", "ml_v5", "m2_walkforward_pilot.json")

START = "2026-07-06"
FOLDS = [
    ("fold1", "2026-08-31", "2026-09-11"),
    ("fold2", "2026-09-14", "2026-09-28"),
    ("fold3", "2026-09-29", "2026-10-14"),
]
HOLDOUT = ("2026-10-15", "2026-11-04")
THRESHOLDS = [0.55, 0.60, 0.65]


def v2_regimes(data_dir, lookback=20):
    p = os.path.join(data_dir, "IDX_sz399006.json")
    j = json.load(io.open(p, encoding="utf-8"))
    days = sorted((b["day"], float(b["close"])) for b in j.get("daily", []))
    out = {}
    for i in range(lookback, len(days)):
        r20 = (days[i][1] / days[i - lookback][1] - 1.0) * 100.0
        r5 = (days[i][1] / days[i - 5][1] - 1.0) * 100.0 if i >= 5 else 0.0
        if r20 >= 3.0:
            out[days[i][0]] = "strong"
        elif r20 <= -3.0:
            out[days[i][0]] = "rebound" if r5 >= 0 else "weak"
        else:
            out[days[i][0]] = "neutral"
    return out


def fit_predict(train_rows, test_rows, features):
    X = np.asarray([[float(r["f"].get(k, 0.0) or 0.0) for k in features] for r in train_rows],
                   dtype=np.float32)
    y = np.asarray([1 if r["winNet"] else 0 for r in train_rows], dtype=np.int32)
    clf = RandomForestClassifier(n_estimators=200, max_depth=7, min_samples_leaf=20,
                                 random_state=42, n_jobs=-1)
    clf.fit(X, y)
    Xt = np.asarray([[float(r["f"].get(k, 0.0) or 0.0) for k in features] for r in test_rows],
                    dtype=np.float32)
    p = clf.predict_proba(Xt)[:, 1]
    for r, pp in zip(test_rows, p):
        r["p"] = round(float(pp), 6)


def summarize(rows, targets):
    out = {"n": len(rows), "base": E.metrics(rows, None, require_eligible=False), "tiers": []}
    for th in THRESHOLDS:
        m = E.metrics(rows, th, require_eligible=False)
        m["gate_ok"] = E.gate_ok(m, targets)
        out["tiers"].append(m)
    return out


def main():
    targets = json.load(open(TARGETS, encoding="utf-8"))
    model = json.load(open(MODEL, encoding="utf-8"))
    features = model["features"]
    daily = E.load_daily(DATA)
    regimes = v2_regimes(DATA)
    samples = json.load(io.open(SAMPLES, encoding="utf-8"))["samples"]
    raw = [s for s in samples if s.get("cut") == "14:45:00" and s.get("date", "") >= START]
    rows = []
    for s in raw:
        r = E.flatten_signal(s, daily, regimes, features)
        r["f"] = s.get("f") or {}
        rows.append(r)
    # flatten_signal only fills p when _MODEL_CACHE is set; we overwrite p per fold.
    eligible = [r for r in rows if r["eligible"]]

    folds = []
    pooled = []
    for name, start, end in FOLDS:
        train = [r for r in eligible if r["date"] < start]
        test = [r for r in eligible if start <= r["date"] <= end]
        fit_predict(train, test, features)
        s = summarize(test, targets)
        s.update({"name": name, "start": start, "end": end,
                  "train_n": len(train), "regimes": dict(
                      __import__("collections").Counter(r["regime"] for r in test))})
        folds.append(s)
        pooled.extend(test)

    # final untouched holdout: model trained only on dates <= 2026-10-14
    train_final = [r for r in eligible if r["date"] <= "2026-10-14"]
    test_final = [r for r in eligible if HOLDOUT[0] <= r["date"] <= HOLDOUT[1]]
    fit_predict(train_final, test_final, features)
    hold = summarize(test_final, targets)
    hold.update({"name": "holdout", "start": HOLDOUT[0], "end": HOLDOUT[1],
                 "train_n": len(train_final), "regimes": dict(
                     __import__("collections").Counter(r["regime"] for r in test_final))})
    pooled.extend(test_final)
    all_oos = summarize(pooled, targets)
    all_oos["regimes"] = dict(__import__("collections").Counter(r["regime"] for r in pooled))
    all_oos["dates"] = len(set(r["date"] for r in pooled))

    out = {
        "scope": "M2 pilot only; 397-stock sample; underpowered; no model exported",
        "protocol": "scripts/ml/registry/ml_v5_walkforward_plan.json",
        "features": len(features),
        "folds": folds,
        "holdout_final": hold,
        "all_oos": all_oos,
        "targets": {"primary": targets.get("primary")},
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for label, s in [("all_oos", all_oos), ("holdout", hold)]:
        print(label, "n", s["n"], "baseWin", s["base"].get("winNet"),
              "baseAvg", s["base"].get("avgNet"), "regimes", s.get("regimes"))
        for t in s["tiers"]:
            print("  p>=%.2f n=%d cov=%.2f win=%s avg=%s wl=%s ok=%s" % (
                t["th"], t["n"], t["coverage"], t["winNet"], t["avgNet"],
                t["wilson"], t["gate_ok"]))
    print("saved", OUT)


if __name__ == "__main__":
    main()
