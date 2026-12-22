#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Read-only re-entry watcher for 300308 after the 2026-12-22 flat exit.

Notifies when price enters the 438-439 pullback zone, reclaims 444 on the
right side, or breaks 435.09 (cancel the re-entry idea). Never orders.
Exits on first trigger so the agent session receives a completion notice.
"""
import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

QUOTE_URL = "https://qt.gtimg.cn/q=sz300308"


def fetch():
    req = urllib.request.Request(QUOTE_URL, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
    raw = urllib.request.urlopen(req, timeout=8).read().decode("gbk", "ignore")
    p = raw.split('"')[1].split("~")
    return {"name": p[1], "code": p[2], "price": float(p[3]), "prev": float(p[4]), "open": float(p[5]),
            "time": p[30], "pct": float(p[32]), "high": float(p[33]), "low": float(p[34]),
            "amount_wan": float(p[37]) if p[37] else 0.0}


def classify(q, zone_low=438.0, zone_high=439.2, reclaim=444.0, hard=435.09):
    p = q["price"]
    if p <= hard:
        return "ADD_CANCEL_435", "跌破 435.09：取消回补，不接刀"
    if p <= zone_high:
        return "ADD_ZONE_438", "进入 438-439 回踩观察区：等止跌/收回 440.5，不抢跑"
    if p >= reclaim:
        return "ADD_RIGHT_444", "收复 444：右侧回补观察窗口（需站稳/量能确认）"
    return "WATCH", "438-444 之间，等回踩或右侧确认"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zone-low", type=float, default=438.0)
    ap.add_argument("--zone-high", type=float, default=439.2)
    ap.add_argument("--reclaim", type=float, default=444.0)
    ap.add_argument("--hard", type=float, default=435.09)
    ap.add_argument("--interval", type=float, default=3.0)
    ap.add_argument("--until", default="15:00:00")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    tz = ZoneInfo("Asia/Shanghai")
    last = None
    while True:
        try:
            q = fetch()
        except Exception as e:
            print("FETCH_ERR", repr(e), flush=True)
            time.sleep(max(5.0, args.interval))
            continue
        kind, msg = classify(q, args.zone_low, args.zone_high, args.reclaim, args.hard)
        line = {"t": datetime.now(tz).strftime("%H:%M:%S"), "price": q["price"], "pct": q["pct"],
                "high": q["high"], "low": q["low"], "kind": kind, "msg": msg}
        if args.once:
            print(json.dumps(line, ensure_ascii=False), flush=True)
            return 0
        if kind != last or kind != "WATCH":
            print(json.dumps(line, ensure_ascii=False), flush=True)
            last = kind
        if kind != "WATCH":
            print(f"ALERT_DONE {kind} price={q['price']:.2f} time={line['t']}", flush=True)
            return 0
        now = datetime.now(tz)
        if now.strftime("%H:%M:%S") >= args.until or now.weekday() >= 5:
            print(f"WATCH_TIMEOUT {now.strftime('%H:%M:%S')} price={q['price']:.2f}", flush=True)
            return 2
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
