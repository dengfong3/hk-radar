#!/usr/bin/env python3
"""D3 extension: condition 5m sell-rule outcomes on prior-day main fund flow.

Only 120 trading days of daily fund flow are available (2026-06-24–2026-12-16),
so this is descriptive, not a gate. The question is narrow: if the prior day's
main money was strong/weak, does a VWAP/MA30/prior-low sell signal become more
or less useful over the next 15/30 minutes?
"""
from __future__ import annotations

import json
import math
from bisect import bisect_left
from pathlib import Path
from statistics import mean

BASE = Path(__file__).resolve().parent.parent.parent
PEERS = BASE / "research" / "focus" / "peers" / "rule_replay_peers_rows.json"
FF = BASE / "research" / "ext_data" / "fundflow"
OUT = BASE / "research" / "focus" / "flow_daily_condition.json"


def wilson(k, n, z=1.96):
    if not n:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]


def load_flow(code: str):
    names = {f.stem: f for f in FF.glob("*.json")}
    # keys are sz300308 / sh600183 ...
    cand = None
    for k, f in names.items():
        if k.endswith(code):
            cand = f
            break
    if not cand:
        return {}
    d = json.loads(cand.read_text(encoding="utf-8"))
    rows = d.get("rows") or []
    return {r[0]: r for r in rows if r and r[0]}


def flow_state(flow: dict, date: str, days: list[str]):
    i = bisect_left(days, date) - 1
    if i < 0:
        return None
    prev = flow[days[i]]
    s5 = sum(flow[days[j]][1] for j in range(max(0, i - 4), i + 1))
    main = prev[1]
    if main > 0 and s5 > 0:
        return "strong"
    if main < 0 and s5 < 0:
        return "weak"
    return "mixed"


def summarize(rows):
    if not rows:
        return {"n": 0}
    r15 = [x for x in rows if x[0] is not None]
    r30 = [x for x in rows if x[1] is not None]
    hit = sum(1 for x in r15 if x[0] <= -0.5)
    false = sum(1 for x in r30 if x[1] >= 1.0)
    return {
        "n": len(rows),
        "hit15Pct": round(hit / len(r15) * 100, 1) if r15 else None,
        "hit15CI": wilson(hit, len(r15)),
        "false30Pct": round(false / len(r30) * 100, 1) if r30 else None,
        "avgR15": round(mean([x[0] for x in r15]), 3) if r15 else None,
        "avgR30": round(mean([x[1] for x in r30]), 3) if r30 else None,
        "net30": round(-mean([x[1] for x in r30]) - 0.25, 3) if r30 else None,
    }


def main():
    data = json.loads(PEERS.read_text(encoding="utf-8"))
    out = {}
    for code, v in data.items():
        flow = load_flow(code)
        days = sorted(flow)
        rule_out = {}
        for rule, rr in v["rules"].items():
            rows = rr.get("allRows") or []
            buckets = {"strong": [], "mixed": [], "weak": [], "unknown": []}
            for r in rows:
                st = flow_state(flow, r["date"], days)
                if st is None:
                    buckets["unknown"].append((r.get("r15"), r.get("r30")))
                else:
                    buckets[st].append((r.get("r15"), r.get("r30")))
            rule_out[rule] = {k: summarize(b) for k, b in buckets.items()}
        out[code] = {"name": v["name"], "rules": rule_out}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"window": "2026-06-24..2026-12-16 daily fund flow", "data": out}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"window": "2026-06-24..2026-12-16", "data": out}, ensure_ascii=False, indent=2))
    print("JSON:", OUT)


if __name__ == "__main__":
    main()
