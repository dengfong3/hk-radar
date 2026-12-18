#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Live shadow watcher for 300308 second-high failure.

Shadow only: never fires a PWA popup and never changes a trade rule.
Reads the 3s ticks file and writes YYYYMMDD_shadow_live.json once the
morning's second high fails.  Deployed as a 10:00-10:30 weekday task so
the 10:05 second-high failure can be validated before 11:40.
"""
import argparse
import json
import os
import sys
import time

ROOT = r"E:\12-1-good\hk-radar-pwa"


def load_ticks(date, code):
    p = os.path.join(ROOT, "research", "forward_data", "ticks_auto", date, code + ".jsonl")
    rows = []
    if not os.path.exists(p):
        return rows
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            t = str(r.get("time", ""))
            if len(t) < 8:
                continue
            rows.append({"time": t, "price": float(r.get("price") or 0), "vol": float(r.get("vol") or 0)})
    rows.sort(key=lambda x: x["time"])
    return rows


def evaluate(ticks, until):
    rows = [r for r in ticks if r["time"] <= until]
    morning = [r for r in rows if r["time"] < "09:50:00"]
    after = [r for r in rows if r["time"] >= "09:50:00"]
    if not morning or not after:
        return {"status": "watching", "reason": "two high tests not complete yet", "ticks": len(rows)}
    first = max(morning, key=lambda x: x["price"])
    second = max(after, key=lambda x: x["price"])
    gap = (second["price"] / first["price"] - 1) * 100 if first["price"] else None
    if gap is None or not (-0.8 <= gap <= 0.8):
        return {"status": "no_double_top", "first_high": first, "second_high": second,
                "gap_pct": round(gap, 2) if gap is not None else None, "ticks": len(rows)}
    fail_thr = second["price"] * 0.995
    fail = None
    for r in rows:
        if r["time"] <= second["time"]:
            continue
        if r["price"] <= fail_thr:
            fail = r
            break
    return {
        "status": "triggered" if fail else "watching_failure",
        "first_high": first,
        "second_high": second,
        "gap_pct": round(gap, 2),
        "fail_threshold": round(fail_thr, 3),
        "fail_tick": fail,
        "ticks": len(rows),
    }


def write_state(date, code, until, state):
    op = os.path.join(ROOT, "research", "focus", code, "%s_shadow_live.json" % date)
    old = {}
    if os.path.exists(op):
        try:
            with open(op, encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = {}
    if old.get("status") == "triggered" and state.get("status") != "triggered":
        return old
    state = dict(state)
    state.update({"date": date, "code": code, "until": until, "mode": "shadow_only", "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S")})
    if old.get("first_triggered_at") and state.get("status") == "triggered":
        state["first_triggered_at"] = old["first_triggered_at"]
    elif state.get("status") == "triggered":
        state["first_triggered_at"] = state["updatedAt"]
    with open(op, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    return state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=time.strftime("%Y%m%d"))
    ap.add_argument("--code", default="300308")
    ap.add_argument("--until", default="10:30:00")
    ap.add_argument("--loop", action="store_true")
    args = ap.parse_args()
    while True:
        ticks = load_ticks(args.date, args.code)
        state = evaluate(ticks, args.until)
        write_state(args.date, args.code, args.until, state)
        print(json.dumps(state, ensure_ascii=False))
        sys.stdout.flush()
        if not args.loop:
            return 0
        now = time.strftime("%H:%M:%S")
        if args.date != time.strftime("%Y%m%d") or now >= args.until:
            return 0
        time.sleep(10)


if __name__ == "__main__":
    raise SystemExit(main())
