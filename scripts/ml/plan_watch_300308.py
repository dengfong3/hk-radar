#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""300308 计划位自动核对（只读 3 秒分笔，不预测、不下单）。

核对用户 2026-12-17 确认的规则：
- 450.50 下方连续 >= 15 分钟 -> 减 100；
- 跌破 439.46 -> 转弱；跌破 435.09 -> 硬止损。
只写观察 JSON，不修改 PWA 规则、不触发自动交易。
"""
import argparse
import json
import os
import time

ROOT = r"E:\12-1-good\hk-radar-pwa"


def hms_seconds(t):
    parts = str(t).split(":")
    if len(parts) < 2:
        return 0
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2] if len(parts) > 2 else 0))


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
                t = str(r.get("time", ""))
                if len(t) < 8 or t < "09:30:00":
                    continue
                rows.append({"time": t, "price": float(r.get("price") or 0)})
            except Exception:
                continue
    rows.sort(key=lambda x: x["time"])
    return rows


def analyze(rows, reduce_below=450.50, reduce_seconds=900, stop=435.09, weaken=439.46):
    if not rows:
        return {"status": "no_data", "triggers": [], "mode": "watch_only"}
    price = rows[-1]["price"]
    high = max(r["price"] for r in rows)
    low = min(r["price"] for r in rows)
    # 当前连续在 450.50 下方的起点；相邻分笔间隔 > 180 秒视为断档（午休/停牌），
    # 不能把 11:30→13:00 拼成连续（2026-12-21 修正）。
    cur_start = None
    for i in range(len(rows) - 1, -1, -1):
        r = rows[i]
        if cur_start is not None:
            nxt = rows[i + 1]
            if hms_seconds(nxt["time"]) - hms_seconds(r["time"]) > 180:
                break
        if r["price"] < reduce_below:
            cur_start = r["time"]
        else:
            break
    cur_seconds = (hms_seconds(rows[-1]["time"]) - hms_seconds(cur_start)) if cur_start else 0
    # 全天最长连续下方区间（逐 tick，按时间差）
    max_seconds = 0
    max_range = None
    start = None
    prev = None
    for r in rows:
        if prev is not None and hms_seconds(r["time"]) - hms_seconds(prev) > 180:
            start = None
            prev = None
        if r["price"] < reduce_below:
            if start is None:
                start = r["time"]
            prev = r["time"]
            sec = hms_seconds(prev) - hms_seconds(start)
            if sec > max_seconds:
                max_seconds = sec
                max_range = [start, prev]
        else:
            start = None
            prev = None
    triggers = []
    if max_seconds >= reduce_seconds:
        triggers.append("reduce_100:below_450.50_for_%ds" % max_seconds)
    # 午后重新连续低于 450.50 >=15 分钟：与上午 max 分开标记，供二次破位复核。
    if cur_start and cur_start >= "13:00:00" and cur_seconds >= reduce_seconds:
        triggers.append("afternoon_rebreak:below_450.50_for_%ds" % cur_seconds)
    if low <= stop:
        triggers.append("hard_stop:low_%.2f" % low)
    elif low <= weaken:
        triggers.append("weaken:low_%.2f" % low)
    return {
        "status": "triggered" if triggers else "watching",
        "price": price,
        "lastTick": rows[-1]["time"],
        "high": high,
        "low": low,
        "levels": {"reduce_below": reduce_below, "reduce_seconds": reduce_seconds,
                   "weaken": weaken, "hard_stop": stop},
        "current_below": bool(cur_start),
        "current_below_start": cur_start,
        "current_below_seconds": cur_seconds,
        "max_below_seconds": max_seconds,
        "max_below_range": max_range,
        "triggers": triggers,
        "mode": "watch_only",
        "note": "只作人工核对，不自动下单；触发后按用户计划执行。",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=time.strftime("%Y%m%d"))
    ap.add_argument("--code", default="300308")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rows = load_ticks(args.date, args.code)
    out = analyze(rows)
    out.update({"date": args.date, "code": args.code, "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S")})
    op = os.path.join(ROOT, "research", "focus", "300308", "%s_plan_watch.json" % args.date)
    os.makedirs(os.path.dirname(op), exist_ok=True)
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("%s %s price=%.2f high=%.2f low=%.2f" % (args.date, args.code, out.get("price", 0), out.get("high", 0), out.get("low", 0)))
        print("current_below=%s start=%s seconds=%s; max_below=%ss %s; triggers=%s" % (
            out.get("current_below"), out.get("current_below_start"), out.get("current_below_seconds"),
            out.get("max_below_seconds"), out.get("max_below_range"), out.get("triggers")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
