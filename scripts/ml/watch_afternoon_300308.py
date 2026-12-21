"""300308 午后关键位守护（只输出提醒，不自动下单）。

每 15 秒读腾讯行情，跟踪 450.50 下方连续时长与 439.46 / 435.09 风险位。
用于 13:00-15:00 的盘中提醒；与 plan_watch_300308.py 的状态文件独立。
"""
import argparse
import datetime as dt
import json
import sys
import time
import urllib.request


def fetch_quote(code):
    url = "https://qt.gtimg.cn/q=" + code
    raw = urllib.request.urlopen(url, timeout=10).read().decode("gbk", "ignore")
    return raw.split("~")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="sz300308")
    ap.add_argument("--level", type=float, default=450.50)
    ap.add_argument("--support", type=float, default=439.46)
    ap.add_argument("--hard", type=float, default=435.09)
    ap.add_argument("--until", default="15:00:00")
    ap.add_argument("--interval", type=float, default=15.0)
    args = ap.parse_args()

    until = dt.datetime.strptime(args.until, "%H:%M:%S").time()
    below_since = None
    rebreak = {300: False, 900: False, 1800: False}
    support_hit = False
    hard_hit = False

    def emit(msg):
        print("[" + dt.datetime.now().strftime("%H:%M:%S") + "] " + msg, flush=True)

    emit("WATCH_START until=%s level=%.2f support=%.2f hard=%.2f interval=%.0fs"
         % (args.until, args.level, args.support, args.hard, args.interval))
    last = None
    while True:
        now = dt.datetime.now()
        if now.time() >= until:
            break
        try:
            f = fetch_quote(args.code)
            price = float(f[3])
            pct = f[32]
            high = f[33]
            low = f[34]
            vol = f[36] if len(f) > 36 else ""
            amount = f[37] if len(f) > 37 else ""
        except Exception as e:
            emit("QUOTE_ERR " + str(e)[:80])
            time.sleep(args.interval)
            continue
        t = now.strftime("%H:%M:%S")
        below = price < args.level
        if below and below_since is None:
            below_since = now
            for k in rebreak:
                rebreak[k] = False
            emit("BELOW_START price=%.2f pct=%s high=%s low=%s" % (price, pct, high, low))
        if (not below) and below_since is not None:
            secs = int((now - below_since).total_seconds())
            emit("RECLAIM price=%.2f below_for=%ds" % (price, secs))
            below_since = None
            for k in rebreak:
                rebreak[k] = False
        if below and below_since is not None:
            secs = int((now - below_since).total_seconds())
            for k in sorted(rebreak):
                if secs >= k and not rebreak[k]:
                    rebreak[k] = True
                    emit("REBREAK_%dM price=%.2f since=%s pct=%s"
                         % (k // 60, price, below_since.strftime("%H:%M:%S"), pct))
        if price <= args.support and not support_hit:
            support_hit = True
            emit("LEVEL_SUPPORT price=%.2f pct=%s (%.2f)" % (price, pct, args.support))
        if price <= args.hard and not hard_hit:
            hard_hit = True
            emit("LEVEL_HARD price=%.2f pct=%s (%.2f)" % (price, pct, args.hard))
        # 仅每 5 分钟输出一次普通心跳，避免刷屏；状态不变不重复。
        if last is None or (now - last).total_seconds() >= 300:
            last = now
            emit("HEARTBEAT price=%.2f pct=%s high=%s low=%s below_since=%s vol=%s amount=%s"
                 % (price, pct, high, low,
                    below_since.strftime("%H:%M:%S") if below_since else "-", vol, amount))
        time.sleep(args.interval)

    try:
        f = fetch_quote(args.code)
        emit("WATCH_END price=%s pct=%s high=%s low=%s" % (f[3], f[32], f[33], f[34]))
    except Exception as e:
        emit("WATCH_END_ERR " + str(e)[:80])


if __name__ == "__main__":
    main()
