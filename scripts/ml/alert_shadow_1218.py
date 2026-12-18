#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shadow-only alert precision rules for 300308 on 2026-12-18.

Reads 3s ticks + alert ledger; does NOT touch PWA rules/logic.
Rules tested:
  R1 second-high failure: two highs >=20min apart within 0.8%, second fails -> warning.
  R2 low-point suppression: alert near day low (<0.5%) while 5m is up -> suppress.
  R3 pre-10:00 key-level key alerts are observation, not actionable.
"""
import argparse, json, os, sys

ROOT = r"E:\12-1-good\hk-radar-pwa"
DATE = "20261218"
CODE = "300308"

def load_ticks():
    p = os.path.join(ROOT, "research", "forward_data", "ticks_auto", DATE, CODE + ".jsonl")
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            t = r.get("time", "")
            if len(t) < 8:
                continue
            rows.append((t, float(r["price"]), float(r.get("vol") or 0), str(r.get("side", ""))))
    rows.sort(key=lambda x: x[0])
    return rows

def hhmm(t):
    return t[:5]

def main():
    global DATE, CODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=DATE, help="YYYYMMDD (default 20261218)")
    ap.add_argument("--code", default=CODE)
    args = ap.parse_args()
    DATE = args.date
    CODE = args.code
    ticks = load_ticks()
    if not ticks:
        print("no ticks")
        return 1
    # day high tests
    # two high tests: first before 09:50, second after 09:50
    morning = [x for x in ticks if x[0] < "09:50:00"]
    after = [x for x in ticks if x[0] >= "09:50:00"]
    first = max(morning, key=lambda x: x[1]) if morning else max(ticks, key=lambda x: x[1])
    second = max(after, key=lambda x: x[1]) if after else first
    # failure threshold: below second high -0.5%
    fail_thr = second[1] * 0.995
    fail = None
    for t, p, v, s in ticks:
        if t <= second[0]:
            continue
        if p <= fail_thr:
            fail = (t, p)
            break
    # alert ledger
    lp = os.path.join(ROOT, "research", "forward_data", "alert_ledger", "ledger.json")
    led = {}
    with open(lp, encoding="utf-8") as f:
        led = json.load(f)
    entries = led.get("entries", [])
    # time index lookup
    def price_at(ts):
        best = None
        for t, p, v, s in ticks:
            if t <= ts:
                best = (t, p)
            else:
                break
        return best
    reviews = []
    date_dash = "%s-%s-%s" % (DATE[:4], DATE[4:6], DATE[6:8])
    for e in entries:
        if date_dash not in str(e.get("date", "")) or CODE not in str(e.get("code", "")):
            continue
        tm = str(e.get("hhmm", "00:00:00"))[:8]
        price = float(e.get("price", 0))
        # 5m prior
        h, m, s = map(int, tm.split(":"))
        m5 = (h * 60 + m - 5)
        m5 = max(0, m5)
        tm5 = "%02d:%02d:%02d" % (m5 // 60, m5 % 60, s)
        p5 = price_at(tm5)
        chg5 = ((price / p5[1] - 1) * 100) if p5 and p5[1] else None
        prior = [(t, p) for t, p, v, s in ticks if t <= tm]
        low_time, low_so_far = min(prior, key=lambda x: x[1])
        lh, lm, ls = map(int, low_time.split(":"))
        held_min = (h * 60 + m) - (lh * 60 + lm)
        low_age_min = held_min
        dist_low = (price / low_so_far - 1) * 100 if low_so_far else None
        suppress = False
        reason = []
        if dist_low is not None and dist_low <= 0.5 and low_age_min <= 10 and held_min >= 3:
            suppress = True
            reason.append("近日内低点%.2f%%且低点后已过%d分钟(低点新鲜)" % (dist_low, held_min))
        tier = "action"
        if tm < "10:00:00":
            tier = "observe"
            reason.append("10:00前关键位只观察")
        reviews.append({
            "time": tm, "price": price, "5m_pct": round(chg5, 2) if chg5 is not None else None,
            "low_so_far": low_so_far, "low_time": low_time, "low_age_min": low_age_min, "held_above_low_min": held_min,
            "dist_low_pct": round(dist_low, 2) if dist_low is not None else None,
            "shadow_tier": tier, "shadow_suppress": suppress, "reason": "; ".join(reason)
        })
    out = {
        "date": DATE, "code": CODE,
        "ticks": len(ticks),
        "first_high": {"time": first[0], "price": first[1]},
        "second_high": {"time": second[0], "price": second[1]},
        "second_high_gap_pct": round((second[1] / first[1] - 1) * 100, 2),
        "second_high_fail": {"time": fail[0] if fail else None, "price": fail[1] if fail else None, "threshold": round(fail_thr, 2)},
        "alert_reviews": reviews,
        "summary": {
            "original_alerts": len(reviews),
            "shadow_would_suppress": sum(1 for x in reviews if x["shadow_suppress"]),
            "shadow_observe": sum(1 for x in reviews if x["shadow_tier"] == "observe"),
            "new_second_high_warning": (fail[0] if fail else None),
        }
    }
    op = os.path.join(ROOT, "research", "focus", "300308", "%s_alert_shadow.json" % DATE)
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
