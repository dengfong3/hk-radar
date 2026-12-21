#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Aggregate live shadow-outcome days for the 5-10 day validation gate.

Shadow only.  This reports follow-through; it never changes production rules
or places orders.  A day counts as complete only after the close outcome is
recorded by shadow_outcome.py.
"""
import argparse
import glob
import json
import os
import time

ROOT = r"E:\12-1-good\hk-radar-pwa"
CODE = "300308"


def load_rows(code=CODE):
    d = os.path.join(ROOT, "research", "focus", code)
    rows = []
    for p in sorted(glob.glob(os.path.join(d, "*_shadow_outcome.json"))):
        try:
            with open(p, encoding="utf-8") as f:
                r = json.load(f)
        except Exception:
            continue
        if r.get("code") == code and r.get("date"):
            rows.append(r)
    by_date = {r["date"]: r for r in rows}
    return [by_date[k] for k in sorted(by_date)]


def summarize(rows, min_days=5):
    triggered = [r for r in rows if r.get("trigger_time")]
    complete = [r for r in triggered if r.get("status") == "complete"]
    pending = [r for r in triggered if r.get("status") != "complete"]
    down30 = [r for r in complete if r.get("down_30m") is True]
    downclose = [r for r in complete if r.get("down_close") is True]
    return {
        "code": CODE,
        "mode": "shadow_only",
        "live_days": len(rows),
        "triggered_days": len(triggered),
        "complete_days": len(complete),
        "pending_days": len(pending),
        "down_30m_days": len(down30),
        "down_close_days": len(downclose),
        "down_30m_rate": round(len(down30) / len(complete), 3) if complete else None,
        "down_close_rate": round(len(downclose) / len(complete), 3) if complete else None,
        "min_days_for_decision": min_days,
        "ready_for_decision": len(complete) >= min_days,
        "success_definition": "30m ret <= -0.5% or close < trigger price; validation metric only, not a trade rule",
        "dates": [r["date"] for r in rows],
        "pending_dates": [r["date"] for r in pending],
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-days", type=int, default=5)
    args = ap.parse_args()
    out = summarize(load_rows(), args.min_days)
    p = os.path.join(ROOT, "research", "focus", CODE, "shadow_validation_summary.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
