# -*- coding: utf-8 -*-
"""D3 大单/主动买卖条件 pilot（仅 2026-12-17 当日 3 秒分笔，不构成回测验证）。
目的：在价格触发（跌破 VWAP 且 5m 走弱）之上，观察大单净额、主动买占比能否把
"有资金承接的回调"与"资金流出"区分开。只做当日事件研究，样本极小，不部署规则。
"""
import json, os, math, statistics
from collections import defaultdict

BASE = r"E:\12-1-good\hk-radar-pwa"
TICK_DIR = os.path.join(BASE, "research", "forward_data", "ticks_auto", "20261217")
OUT = os.path.join(BASE, "research", "focus", "flow_rule_pilot_20261217.json")
BIG = 1_000_000.0
FOCUS = ["300308", "300620", "300502", "300394", "600183", "000988"]


def load_ticks(code):
    p = os.path.join(TICK_DIR, code + ".jsonl")
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("time", "") < "09:30:00":
                continue
            rows.append(r)
    return rows


def bar_key(t):
    h, m, s = [int(x) for x in t.split(":")]
    return "%02d:%02d" % (h, (m // 5) * 5)


def metrics(rows, idx):
    """At the close of bar idx (inclusive), use ticks from 09:30 to current time."""
    sub = rows[: idx + 1]
    amt = sum(float(r.get("amount") or 0) for r in sub)
    vol = sum(float(r.get("vol") or 0) for r in sub)
    vwap = amt / (vol * 100.0) if vol > 0 else None
    px = float(sub[-1]["price"])
    # day big order net (same definition as collect_ticks_auto.BIG_AMOUNT)
    day_big = 0.0
    buy_amt = sell_amt = 0.0
    for r in sub:
        a = float(r.get("amount") or 0)
        s = r.get("side")
        if s == "B":
            buy_amt += a
            if a >= BIG:
                day_big += a
        elif s == "S":
            sell_amt += a
            if a >= BIG:
                day_big -= a
    # last 5 minutes (by timestamp) big net / amount
    tcur = sub[-1]["time"]
    h, m, s = [int(x) for x in tcur.split(":")]
    cut = h * 3600 + m * 60 + s - 300
    l5 = [r for r in sub if (lambda x: x[0] * 3600 + x[1] * 60 + x[2] >= cut)([int(x) for x in r["time"].split(":")])]
    l5_big = 0.0
    l5_amt = 0.0
    for r in l5:
        a = float(r.get("amount") or 0)
        l5_amt += a
        if a >= BIG:
            if r.get("side") == "B":
                l5_big += a
            elif r.get("side") == "S":
                l5_big -= a
    active = buy_amt / (buy_amt + sell_amt) if (buy_amt + sell_amt) > 0 else None
    return {"px": px, "vwap": vwap, "devPct": (px / vwap - 1) * 100 if vwap else None,
            "dayBig": day_big, "l5Big": l5_big, "l5Amt": l5_amt,
            "active": active, "amt": amt}


def run(code):
    rows = load_ticks(code)
    if not rows:
        return None
    bars = []
    seen = set()
    for i, r in enumerate(rows):
        k = bar_key(r["time"])
        if k in seen:
            continue
        seen.add(k)
        m = metrics(rows, i)
        bars.append({"time": k, "px": m["px"], "vwap": m["vwap"], "devPct": m["devPct"],
                     "dayBig": m["dayBig"], "l5Big": m["l5Big"], "l5Amt": m["l5Amt"],
                     "active": m["active"], "amt": m["amt"]})
    # evaluate each 5m bar close from 10:00 to 13:25; forward returns from 5-min closes
    events = []
    for j in range(1, len(bars) - 6):
        b = bars[j]
        if b["time"] < "10:00" or b["time"] > "13:25":
            continue
        prev = bars[j - 1]
        if b["vwap"] is None or prev["px"] is None:
            continue
        ret5 = b["px"] / prev["px"] - 1
        trigger = (b["px"] < b["vwap"] * 0.998) and (ret5 < -0.001)
        if not trigger:
            continue
        flow_strong = (b["dayBig"] > 0) and (b["active"] is not None and b["active"] > 0.50)
        flow_weak = (b["dayBig"] < 0) and (b["l5Big"] < 0)
        fwd = {}
        for k in (1, 3, 6):
            if j + k < len(bars):
                fwd["m%d" % (k * 5)] = (bars[j + k]["px"] / b["px"] - 1) * 100
        events.append({"time": b["time"], "px": b["px"], "vwap": b["vwap"],
                       "devPct": b["devPct"], "dayBig": b["dayBig"], "l5Big": b["l5Big"],
                       "l5Amt": b["l5Amt"], "active": b["active"],
                       "flowStrong": flow_strong, "flowWeak": flow_weak,
                       "fwd": fwd})
    return {"code": code, "ticks": len(rows), "bars": len(bars), "events": events,
            "last": bars[-1] if bars else None}


def summarize(events, key):
    vals = [e["fwd"][key] for e in events if key in e["fwd"]]
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "avg": round(statistics.mean(vals), 4),
            "neg": round(sum(1 for v in vals if v < 0) / len(vals) * 100, 1),
            "median": round(statistics.median(vals), 4)}


def main():
    out = {"date": "2026-12-17", "note": "pilot only; 5m approximation, one day; not validation",
           "bigThreshold": BIG, "stocks": {}}
    agg = defaultdict(list)
    for code in FOCUS:
        r = run(code)
        if not r:
            continue
        ev = r["events"]
        groups = {
            "price_only": ev,
            "flow_aware_suppress_strong": [e for e in ev if not e["flowStrong"]],
            "flow_weak_only": [e for e in ev if e["flowWeak"]],
            "flow_strong_only": [e for e in ev if e["flowStrong"]],
        }
        r["summary"] = {g: {k: summarize(es, k) for k in ("m5", "m15", "m30")} for g, es in groups.items()}
        r["groups"] = {g: len(es) for g, es in groups.items()}
        for g, es in groups.items():
            for e in es:
                agg[(g, "m15")].append(e["fwd"].get("m15"))
                agg[(g, "m30")].append(e["fwd"].get("m30"))
        out["stocks"][code] = r
    # aggregate across the 6 stocks (5m-bar events; not independent, illustrative)
    ag = {}
    for g in ("price_only", "flow_aware_suppress_strong", "flow_weak_only", "flow_strong_only"):
        ag[g] = {}
        for k in ("m15", "m30"):
            vals = [v for v in agg[(g, k)] if v is not None]
            ag[g][k] = summarize([{"fwd": {k: v}} for v in vals], k)
    out["aggregate"] = ag
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("saved", OUT)
    for code, r in out["stocks"].items():
        print("\n==", code, "events", len(r["events"]), "groups", r["groups"], "last", round(r["last"]["px"], 2), "vwap", round(r["last"]["vwap"], 2), "dayBig", round(r["last"]["dayBig"] / 1e8, 2))
        for g in ("price_only", "flow_aware_suppress_strong", "flow_weak_only", "flow_strong_only"):
            print(" ", g, "m15", r["summary"][g].get("m15"), "m30", r["summary"][g].get("m30"))
        for e in r["events"]:
            if code == "300308" and e["time"] in ("10:55", "10:56", "11:00", "11:30"):
                print("  CASE", e)
    print("\nAGG", json.dumps(out["aggregate"], ensure_ascii=False))


if __name__ == "__main__":
    main()
