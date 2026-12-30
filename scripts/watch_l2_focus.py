#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""每 15 秒把 300308 的 L2 实时缓存复制到当日归档目录。

背景：东财客户端的 DealL2File/TickData 是临时缓存，打开/切换/刷新 L2 页面后可能被清空。
本脚本只读取并复制 0_300308.dat，不改客户端、不删除源文件；文件消失后保留最后一份归档。
"""
import argparse
import datetime
import os
import shutil
import time

ROOT = r"E:\12-1-good\hk-radar-pwa"
LIVE = {
    "DealL2File": r"D:\eastmoney\swc8\data\Stock\DealL2File\0_300308.dat",
    "TickData": r"D:\eastmoney\swc8\data\Stock\TickData\0_300308.dat",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.date.today().strftime("%Y%m%d"))
    ap.add_argument("--until", default="15:05:30")
    ap.add_argument("--interval", type=int, default=15)
    args = ap.parse_args()
    arch = os.path.join(ROOT, "research", "forward_data", "l2_raw", args.date)
    logp = os.path.join(ROOT, "research", "forward_data", "logs", "l2_watch_%s.log" % args.date)
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    copied = {}
    stale_logged = set()

    def log(msg):
        line = "%s %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg)
        print(line, flush=True)
        with open(logp, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    log("WATCH_START until=%s interval=%s" % (args.until, args.interval))
    while True:
        now = datetime.datetime.now()
        if now.strftime("%H:%M:%S") > args.until:
            log("WATCH_END")
            break
        for name, src in LIVE.items():
            try:
                if not os.path.exists(src):
                    continue
                st = os.stat(src)
                if st.st_size <= 0:
                    continue
                # 2026-12-30 修正：收盘后东财常把昨日 0_300308.dat 留在目录里；
                # 次日开盘若直接复制，会把昨天的逐笔冒名归档成今天。只接受当日 mtime。
                src_day = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y%m%d")
                if src_day != args.date:
                    if name not in stale_logged:
                        log("STALE_SKIP %s mtime=%s (not today %s)" % (
                            name, datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"), args.date))
                        stale_logged.add(name)
                    continue
                stale_logged.discard(name)
                key = (st.st_size, int(st.st_mtime))
                if copied.get(name) == key:
                    continue
                dst = os.path.join(arch, name, "0_300308.dat")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".tmp"
                shutil.copy2(src, tmp)
                os.replace(tmp, dst)
                copied[name] = key
                log("COPIED %s %s bytes=%d mtime=%s" % (
                    name, now.strftime("%H:%M:%S"), st.st_size,
                    datetime.datetime.fromtimestamp(st.st_mtime).strftime("%H:%M:%S")))
            except Exception as e:
                log("ERR %s %s" % (name, str(e)[:100]))
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
