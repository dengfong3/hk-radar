#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Track post-trigger outcome of the 300308 second-high shadow signal.

Shadow only: reads the 10:06 state and 3s ticks; never touches production
rules.  The outcome is recorded at +5/+15/+30/+60 minutes and at the close so
the 5-10 day shadow validation has a measurable follow-through, not just a
trigger timestamp.
"""
import argparse
import datetime as dt
import json
import os
import time

ROOT = r"E:\12-1-good\hk-radar-pwa"
CODE = "300308"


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
            px = float(r.get("price") or 0)
            if len(t) >= 8 and px > 0:
                rows.append({"time": t[:8], "price": px})
    rows.sort(key=lambda x: x["time"])
    return rows


def last_at_or_before(rows, hhmmss):
    out = None
    for r in rows:
        if r["time"] <= hhmmss:
            out = r
        else:
            break
    return out


def pct(a, b):
    return round((a / b - 1) * 100, 2) if b else None


def evaluate(date, code):
    sp = os.path.join(ROOT, "research", "focus", code, "%s_shadow_live.json" % date)
    if not os.path.exists(sp):
        return {"status": "no_shadow_state", "date": date, "code": code}
    with open(sp, encoding="utf-8") as f:
        state = json.load(f)
    if state.get("status") != "triggered":
        return {"status": "not_triggered", "date": date, "code": code, "shadow_status": state.get("status")}
    ticks = load_ticks(date, code)
    if not ticks:
        return {"status": "no_ticks", "date": date, "code": code}
    stamp = str(state.get("first_triggered_at") or state.get("updatedAt") or "")
    trig_hms = stamp.split()[-1][:8]
    trig = None
    for r in ticks:
        if r["time"] >= trig_hms:
            trig = r
            break
    source = "first_tick"
    if trig is None:
        ft = state.get("fail_tick") or {}
        if ft.get("time"):
            trig = {"time": str(ft["time"])[:8], "price": float(ft.get("price") or 0)}
            source = "fail_tick"
    if trig is None or not trig["price"]:
        return {"status": "no_trigger_price", "date": date, "code": code}
    after = [r for r in ticks if r["time"] >= trig["time"]]
    if not after:
        after = [trig]
    t0 = dt.datetime.strptime(trig["time"], "%H:%M:%S")
    checkpoints = {}
    for mins in (5, 15, 30, 60):
        target = (t0 + dt.timedelta(minutes=mins)).strftime("%H:%M:%S")
        r = last_at_or_before(ticks, target)
        if r and r["time"] >= trig["time"] and ticks[-1]["time"] >= target:
            checkpoints["%dm" % mins] = {
                "target": target,
                "time": r["time"],
                "price": r["price"],
                "ret_pct": pct(r["price"], trig["price"]),
            }
        else:
            checkpoints["%dm" % mins] = {"target": target, "time": None, "price": None, "ret_pct": None}
    hi = max(after, key=lambda x: x["price"])
    lo = min(after, key=lambda x: x["price"])
    last = ticks[-1]
    out = {
        "date": date,
        "code": code,
        "mode": "shadow_only",
        "trigger_time": trig["time"],
        "trigger_price": trig["price"],
        "trigger_source": source,
        "first_triggered_at": stamp,
        "checkpoints": checkpoints,
        "max_after": {"time": hi["time"], "price": hi["price"], "ret_pct": pct(hi["price"], trig["price"])},
        "min_after": {"time": lo["time"], "price": lo["price"], "ret_pct": pct(lo["price"], trig["price"])},
        "last": {"time": last["time"], "price": last["price"], "ret_pct": pct(last["price"], trig["price"])},
        "last_data_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "success_definition": "30m ret <= -0.5% or close < trigger price; only a validation metric, not a trade rule",
    }
    r30 = checkpoints["30m"]["ret_pct"]
    out["down_30m"] = None if r30 is None else (r30 <= -0.5)
    out["down_close"] = None if last["time"] < "14:57:00" else (last["price"] < trig["price"])
    if last["time"] >= "14:57:00":
        out["status"] = "complete"
    else:
        out["status"] = "pending"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=time.strftime("%Y%m%d"))
    ap.add_argument("--code", default=CODE)
    args = ap.parse_args()
    out = evaluate(args.date, args.code)
    d = os.path.join(ROOT, "research", "focus", args.code)
    os.makedirs(d, exist_ok=True)
    op = os.path.join(d, "%s_shadow_outcome.json" % args.date)
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
