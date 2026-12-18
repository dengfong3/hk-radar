#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Aggregate daily shadow-alert evaluations for 300308.

Reads research/focus/300308/YYYYMMDD_alert_shadow.json produced by
alert_shadow_1218.py.  The summary is advisory: the shadow rules are not
merged into production until at least --min-days trading days are collected.
"""
import argparse
import glob
import json
import os

ROOT = r"E:\12-1-good\hk-radar-pwa"
CODE = "300308"


def load_records(code=CODE):
    pat = os.path.join(ROOT, "research", "focus", code, "*_alert_shadow.json")
    rows = []
    for p in sorted(glob.glob(pat)):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        if d.get("code") != code:
            continue
        rows.append(d)
    return rows


def summarize(rows, min_days=5):
    days = len(rows)
    alerts = []
    second_high_days = 0
    for d in rows:
        s = d.get("summary", {}) or {}
        rv = d.get("alert_reviews", []) or []
        alerts.extend(rv)
        if (d.get("second_high_fail") or {}).get("time"):
            second_high_days += 1
    return {
        "code": CODE,
        "days": days,
        "min_days_for_decision": min_days,
        "ready_for_decision": days >= min_days,
        "original_alerts": len(alerts),
        "shadow_suppress": sum(1 for a in alerts if a.get("shadow_suppress")),
        "shadow_observe": sum(1 for a in alerts if a.get("shadow_tier") == "observe"),
        "shadow_action": sum(1 for a in alerts if a.get("shadow_tier") == "action"),
        "second_high_fail_days": second_high_days,
        "dates": [d.get("date") for d in rows],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-days", type=int, default=5)
    args = ap.parse_args()
    rows = load_records()
    out = summarize(rows, args.min_days)
    op = os.path.join(ROOT, "research", "focus", CODE, "alert_shadow_summary.json")
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
