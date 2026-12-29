#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""300308 3 秒关键位守护（只读提醒，不自动下单）。

- 每 3 秒抓腾讯行情；
- 首次触达任一关键位立即输出 ALERT；
- 保持在关键位同侧满 15 分钟输出 CONFIRM（仅一次）；
- 价格回到关键位内侧后重新 arm，避免反复刷屏；
- 只写日志/状态；不下单、不改 PWA、不改规则/模型。

用法：
  python scripts/ml/level_watch_300308.py --selftest
  python scripts/ml/level_watch_300308.py --once
  python scripts/ml/level_watch_300308.py --until=15:00:00
"""
import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parents[2]
LOGDIR = BASE / "research" / "forward_data" / "logs"
STATE = BASE / "research" / "forward_data" / "level_watch_state.json"
QUOTE_URL = "https://qt.gtimg.cn/q=sz300308"
TZ = ZoneInfo("Asia/Shanghai")

# 关键位：下方支撑 / 上方压力；方向由 level 与触发时价格关系决定
DEFAULT_LEVELS = [
    ("386.75", 386.75, "上方压力/站回转强"),
    ("381.47", 381.47, "减仓/离场确认位"),
    ("375.65", 375.65, "新仓成本/破位警示"),
    ("365.00", 365.00, "硬参考"),
    ("393.00", 393.00, "日高/突破确认"),
    ("400.00", 400.00, "上方整数压力"),
    ("354.51", 354.51, "下方硬参考"),
    ("350.00", 350.00, "下一档支撑"),
]


def fetch():
    req = urllib.request.Request(
        QUOTE_URL,
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
    )
    raw = urllib.request.urlopen(req, timeout=8).read().decode("gbk", "ignore")
    p = raw.split('"')[1].split("~")
    return {
        "name": p[1],
        "price": float(p[3]),
        "prev": float(p[4]),
        "open": float(p[5]),
        "time": p[30],
        "pct": float(p[32]),
        "high": float(p[33]),
        "low": float(p[34]),
        "amount_wan": float(p[37]) if p[37] else 0.0,
    }


def side(price, level):
    """1 = 在关键位上方/站上；-1 = 在下方/跌破；0 = 相等。"""
    if price > level:
        return 1
    if price < level:
        return -1
    return 0


class LevelState:
    """单个关键位的去抖状态：alerted + 首触时间 + confirmed。"""

    def __init__(self, key, level, note, reset_pct=0.5, confirm_sec=900):
        self.key = key
        self.level = level
        self.note = note
        self.reset_pct = reset_pct
        self.confirm_sec = confirm_sec
        self.last_side = None
        self.first_at = None
        self.confirmed = False
        self.last_alert_at = None

    def observe(self, price, now_ts):
        """返回 (alert, confirm)：只在穿越关键位时 alert，同侧持续满15分钟 confirm 一次。"""
        s = side(price, self.level)
        alert = False
        confirm = False
        if s == 0:
            return False, False
        if self.last_side is None:
            # 启动时已在某侧：视为基准，不立刻报；等下一次穿越
            self.last_side = s
        elif s != self.last_side:
            # 穿越：同一侧停留超过 60 秒内不重复报
            if self.last_alert_at is None or now_ts - self.last_alert_at >= 60:
                alert = True
                self.last_alert_at = now_ts
            self.first_at = now_ts
            self.confirmed = False
            self.last_side = s
        if self.first_at is not None and not self.confirmed and s == self.last_side:
            if now_ts - self.first_at >= self.confirm_sec:
                confirm = True
                self.confirmed = True
        return alert, confirm


def evaluate(levels, price, now_ts):
    out = []
    for st in levels:
        alert, confirm = st.observe(price, now_ts)
        if alert:
            out.append(("ALERT", st, price))
        if confirm:
            out.append(("CONFIRM", st, price))
    return out


def selftest():
    """纯本地自测：触达/去抖/15 分钟确认/重新 arm；不联网。"""
    ls = [
        LevelState("386.75", 386.75, "p"),
        LevelState("375.65", 375.65, "s"),
        LevelState("365.00", 365.00, "h"),
    ]
    now = 1000
    # 初始在区间内：只建立基准，不报警
    assert not evaluate(ls, 380.0, now)
    # 下破 375.65 → 立即 alert，只一次
    out = evaluate(ls, 375.60, now + 1)
    assert [(k, s.key) for k, s, _ in out] == [("ALERT", "375.65")]
    assert not evaluate(ls, 375.50, now + 2)
    assert not evaluate(ls, 375.40, now + 899)
    out = evaluate(ls, 375.30, now + 901)
    assert [(k, s.key) for k, s, _ in out] == [("CONFIRM", "375.65")]
    assert not evaluate(ls, 375.20, now + 1000)
    # 回到内侧：回收也算一次穿越（提示修复），随后再下破还会报
    out = evaluate(ls, 378.0, now + 1100)
    assert ("ALERT", "375.65") in [(k, s.key) for k, s, _ in out]
    out = evaluate(ls, 375.60, now + 1200)
    assert [(k, s.key) for k, s, _ in out] == [("ALERT", "375.65")]
    # 上破 386.75 同理
    out = evaluate(ls, 387.0, now + 1300)
    assert ("ALERT", "386.75") in [(k, s.key) for k, s, _ in out]
    # 365 首次触达即 ALERT，满 900 秒 CONFIRM
    out = evaluate(ls, 364.9, now + 2000)
    assert ("ALERT", "365.00") in [(k, s.key) for k, s, _ in out]
    out = evaluate(ls, 364.8, now + 2901)
    assert ("CONFIRM", "365.00") in [(k, s.key) for k, s, _ in out]
    print("SELFTEST_OK 6 cases")
    return 0


def load_state(levels):
    for st in levels:
        st.last_side = None
    try:
        if STATE.exists():
            d = json.loads(STATE.read_text(encoding="utf-8"))
            # 只加载当天状态；跨日基线重置，避免隔夜跳空把旧 side 当成“穿越”
            if d.get("date") != datetime.now(TZ).strftime("%Y%m%d"):
                return
            for st in levels:
                saved = d.get(st.key) or {}
                st.last_side = saved.get("last_side")
                st.first_at = saved.get("first_at")
                st.confirmed = bool(saved.get("confirmed", False))
                st.last_alert_at = saved.get("last_alert_at")
    except Exception:
        pass


def save_state(levels, price):
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        d = {"date": datetime.now(TZ).strftime("%Y%m%d")}
        for st in levels:
            d[st.key] = {"last_side": st.last_side, "first_at": st.first_at,
                         "confirmed": st.confirmed, "last_alert_at": st.last_alert_at,
                         "price": price}
        STATE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print("STATE_ERR", repr(e), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=3.0)
    ap.add_argument("--until", default="15:00:00")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--reset-pct", type=float, default=0.5)
    ap.add_argument("--confirm-sec", type=int, default=15 * 60)
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    levels = [LevelState(k, v, n, args.reset_pct, args.confirm_sec) for k, v, n in DEFAULT_LEVELS]
    if not args.dry_run:
        load_state(levels)

    if args.once:
        try:
            q = fetch()
        except Exception as e:
            print("FETCH_ERR", repr(e), flush=True)
            return 1
        now = time.time()
        out = evaluate(levels, q["price"], now)
        print(json.dumps({
            "t": datetime.now(TZ).strftime("%H:%M:%S"), "price": q["price"],
            "pct": q["pct"], "high": q["high"], "low": q["low"],
            "alerts": [{"kind": k, "level": s.level, "key": s.key, "note": s.note} for k, s, _ in out],
        }, ensure_ascii=False), flush=True)
        if not args.dry_run:
            save_state(levels, q["price"])
        return 0

    LOGDIR.mkdir(parents=True, exist_ok=True)
    log = LOGDIR / ("level_watch_%s.log" % datetime.now(TZ).strftime("%Y%m%d"))
    start = datetime.now(TZ).strftime("%H:%M:%S")
    with log.open("a", encoding="utf-8") as f:
        f.write("[%s] LEVEL_WATCH_START until=%s interval=%.0fs levels=%s\n" % (
            start, args.until, args.interval, ",".join(k for k, _, _ in DEFAULT_LEVELS)))
        last = None
        while True:
            try:
                q = fetch()
                now = time.time()
                out = evaluate(levels, q["price"], now)
                for kind, st, price in out:
                    line = "[%s] %s %s price=%.2f level=%.2f pct=%.2f high=%.2f low=%.2f note=%s" % (
                        datetime.now(TZ).strftime("%H:%M:%S"), kind, st.key, price,
                        st.level, q["pct"], q["high"], q["low"], st.note)
                    print(line, flush=True)
                    f.write(line + "\n")
                    f.flush()
                # 每 30 秒写一次心跳；不刷屏
                cur = datetime.now(TZ).strftime("%H:%M:%S")
                if last is None or (int(cur[:2]) * 3600 + int(cur[3:5]) * 60 + int(cur[6:8])) % 30 < 3:
                    if cur != last:
                        print("[%s] WATCH price=%.2f high=%.2f low=%.2f" % (cur, q["price"], q["high"], q["low"]), flush=True)
                        f.write("[%s] WATCH price=%.2f high=%.2f low=%.2f\n" % (cur, q["price"], q["high"], q["low"]))
                        f.flush()
                        last = cur
                if not args.dry_run:
                    save_state(levels, q["price"])
            except Exception as e:
                print("FETCH_ERR", repr(e), flush=True)
                f.write("FETCH_ERR %r\n" % (e,))
            now_dt = datetime.now(TZ)
            if now_dt.strftime("%H:%M:%S") >= args.until or now_dt.weekday() >= 5:
                msg = "[%s] LEVEL_WATCH_END price=%s" % (now_dt.strftime("%H:%M:%S"), "n/a")
                print(msg, flush=True)
                f.write(msg + "\n")
                return 2
            time.sleep(max(1.0, args.interval))


if __name__ == "__main__":
    sys.exit(main())
