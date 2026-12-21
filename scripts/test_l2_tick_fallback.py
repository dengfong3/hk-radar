# -*- coding: utf-8 -*-
"""TickData 逐笔快照兜底解析的回归测试（不联网、不写业务数据）。"""
import os
import struct
import sys
import tempfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "research"))
from parse_l2_tick import parse_tick_file  # noqa: E402


def rec(h, m, s, tenth, px, vol, flag=0):
    return struct.pack("<4BiiH", h, m, s, tenth, int(round(px * 1000)), vol, flag)


def main():
    raw = struct.pack("<4i", 20261221, 0, 3, 3)
    raw += rec(9, 30, 0, 1, 450.0, 100)
    raw += rec(9, 30, 3, 1, 452.5, 200)
    raw += rec(10, 30, 1, 2, 455.0, 300)
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "0_300308.dat")
        open(p, "wb").write(raw)
        obj = parse_tick_file(p)
        assert obj is not None
        assert obj["records"] == 3, obj
        assert obj["lastTime"] == "10:30:01.2", obj
        assert abs(obj["price"] - 455.0) < 1e-9
        assert abs(obj["vwap"] - (450 * 100 + 452.5 * 200 + 455 * 300) / 600) < 1e-3, obj
        assert obj["source"] == "TickData" and obj["hasOrderFlow"] is False
        c = obj["cutoffs"]["10:30"]
        assert c["stale"] is False and c["records"] == 3
        # 截断文件不应崩溃（解析器会忽略不足 16B 头/14B 记录的残片）
        open(p, "wb").write(raw[:20])
        bad = parse_tick_file(p)
        assert bad is None or bad["records"] == 0, bad
    print("PASS: TickData parser / cutoff / no-order-flow flag")


if __name__ == "__main__":
    main()
