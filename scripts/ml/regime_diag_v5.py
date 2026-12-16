#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M1 regime diagnostic: why the fixed M0 holdout cannot satisfy the 3-regime gate.

Reads only research/samples_v2.json and research/data/IDX_sz399006.json.
Writes research/ml_v5/regime_diag.json. No model/threshold changes.
"""
import io
import json
import os
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLES = os.path.join(BASE, "research", "samples_v2.json")
INDEX = os.path.join(BASE, "research", "data", "IDX_sz399006.json")
OUT = os.path.join(BASE, "research", "ml_v5", "regime_diag.json")
H0 = ("2026-10-15", "2026-11-04")


def main():
    j = json.load(io.open(INDEX, encoding="utf-8"))
    days = sorted((b["day"], float(b["close"])) for b in j.get("daily", []))
    r = {}
    for i in range(20, len(days)):
        r20 = (days[i][1] / days[i - 20][1] - 1.0) * 100.0
        r5 = (days[i][1] / days[i - 5][1] - 1.0) * 100.0 if i >= 5 else 0.0
        old = "strong" if r20 >= 3 else ("weak" if r20 <= -3 else "neutral")
        if r20 >= 3:
            new = "strong"
        elif r20 <= -3:
            new = "rebound" if r5 >= 0 else "weak"
        else:
            new = "neutral"
        r[days[i][0]] = {"r20": round(r20, 2), "r5": round(r5, 2),
                         "old": old, "v2": new}
    samples = json.load(io.open(SAMPLES, encoding="utf-8"))["samples"]
    dates = sorted(set(s["date"] for s in samples))
    hold = [d for d in dates if H0[0] <= d <= H0[1]]
    missing = [d for d in dates if d not in r]
    out = {
        "index": "sz399006",
        "samples_dates": len(dates),
        "missing_regime_dates": missing,
        "all_dates": {
            "old": dict(Counter(r[d]["old"] for d in dates if d in r)),
            "v2": dict(Counter(r[d]["v2"] for d in dates if d in r)),
        },
        "holdout_2026-10-15_2026-11-04": {
            "dates": len(hold),
            "old": dict(Counter(r[d]["old"] for d in hold if d in r)),
            "v2": dict(Counter(r[d]["v2"] for d in hold if d in r)),
            "r20_min": min(r[d]["r20"] for d in hold if d in r),
            "r20_max": max(r[d]["r20"] for d in hold if d in r),
        },
        "diagnosis": (
            "Old 20d rule: all holdout dates are weak (r20 -26.6%..-16.6%). "
            "M0 gate requires >=3 regimes, so the fixed holdout can never pass the gate. "
            "v2 (trend + 5d direction) still yields only one state in this holdout. "
            "M2 must use a pre-registered walk-forward OOS over a longer window, "
            "with train-only refits, rather than treating the 15-day window as multi-regime."
        ),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
