#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""300308 user-level watcher: rebound 447 / low break 441 / hard stop 435.09.

Read-only paper alert for the 2026-12-22 "not sold yet" decision.
No order, no PWA change, no data file write. Exits on first alert so the
agent session receives a completion notification and can notify the user.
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
    parts = raw.split('"')[1].split("~")
    return {
        "name": parts[1],
        "code": parts[2],
        "price": float(parts[3]),
        "prev": float(parts[4]),
        "open": float(parts[5]),
        "time": parts[30],
        "pct": float(parts[32]),
        "high": float(parts[33]),
        "low": float(parts[34]),
        "amount_wan": float(parts[37]) if parts[37] else 0.0,
    }


def classify(q, low_break, rebound, hard, upper):
    p = q["price"]
    if p <= hard:
        return "ALERT_HARD_STOP", "跌破/触及 435.09 硬止损"
    if p <= low_break:
        return "ALERT_BREAK_441", "跌破今日低点 441 附近，防加速"
    if p >= rebound and p <= upper:
        return "ALERT_REBOUND_447", "反弹进入 447-450.50 减仓/卖出窗口"
    if p > upper:
        return "ABOVE_450_5", "站上 450.50，观察能否站稳 15 分钟"
    return "WATCH", "441-447 区间内，继续盯"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--low-break", type=float, default=441.0)
    ap.add_argument("--rebound", type=float, default=447.0)
    ap.add_argument("--hard", type=float, default=435.09)
    ap.add_argument("--upper", type=float, default=450.5)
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
        kind, msg = classify(q, args.low_break, args.rebound, args.hard, args.upper)
        line = {"t": datetime.now(tz).strftime("%H:%M:%S"), "price": q["price"], "pct": q["pct"],
                "high": q["high"], "low": q["low"], "kind": kind, "msg": msg}
        if args.once:
            print(json.dumps(line, ensure_ascii=False), flush=True)
            return 0
        if kind != last or kind != "WATCH":
            print(json.dumps(line, ensure_ascii=False), flush=True)
            last = kind
        if kind != "WATCH":
            # Read-only; exit so the session gets a completion notification.
            print(f"ALERT_DONE {kind} price={q['price']:.2f} time={line['t']}", flush=True)
            return 0
        now = datetime.now(tz)
        if now.strftime("%H:%M:%S") >= args.until or now.weekday() >= 5:
            print(f"WATCH_TIMEOUT {now.strftime('%H:%M:%S')} price={q['price']:.2f}", flush=True)
            return 2
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
