#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""09:26 竞价确认：读取今日 forward_data 的第一条 auction 记录，生成 300308 竞价确认。
不猜方向；只把竞价价/缺口/量/买卖盘与盘前关键位对照。缺失时最多等 90 秒（PWA 09:25 打开）。
产出: research/focus/300308/YYYYMMDD_auction.md
"""
import argparse
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FD = os.path.join(BASE, "research", "forward_data")
OUT = os.path.join(BASE, "research", "focus", "300308")
FOCUS = "sz300308"
PEERS = [("sz300620", "光库科技"), ("sz300502", "新易盛"), ("sz300394", "天孚通信"),
         ("sh600183", "生益科技"), ("sz000988", "华工科技")]


def read_auction(day):
    p = os.path.join(FD, "%s.jsonl" % day)
    if not os.path.exists(p):
        return None
    with io.open(p, encoding="utf-8", errors="ignore") as f:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if o.get("type") == "auction" and o.get("stocks"):
                return o
    return None


def tencent_quote(code=FOCUS):
    """09:26 的腾讯首笔/开盘核对；网络失败返回 None，不阻断竞价报告。"""
    try:
        req = urllib.request.Request(
            "https://qt.gtimg.cn/q=" + code,
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
        )
        raw = urllib.request.urlopen(req, timeout=6).read().decode("gbk", "ignore")
        v = raw.split("~")
        if len(v) < 40:
            return None
        return {
            "price": float(v[3]),
            "prev": float(v[4]),
            "open": float(v[5]),
            "high": float(v[33]),
            "low": float(v[34]),
            "time": v[30],
        }
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    ap.add_argument("--wait", type=int, default=90)
    args = ap.parse_args()
    day = args.date
    deadline = time.time() + max(0, args.wait)
    snap = None
    while True:
        snap = read_auction(day)
        if snap or time.time() >= deadline:
            break
        time.sleep(5)
    gen = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = []
    L.append("# 300308 中际旭创 · 09:25 竞价确认（%s）" % day)
    L.append("")
    if not snap:
        L.append("> 生成：%s；**今日 %s 的 auction 记录缺失**（PWA 09:25 未开盘/未落盘）。" % (gen, day))
        L.append("> 竞价确认不能编造；请检查 `research/forward_data/%s.jsonl` 与 `HKRadar-OpenPWA`。" % day)
        L.append("")
        L.append("不构成投资建议。")
        os.makedirs(OUT, exist_ok=True)
        p = os.path.join(OUT, "%s_auction.md" % day)
        with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(L))
        print("saved(no auction)", p)
        return 1
    by = {s.get("code"): s for s in snap.get("stocks", [])}
    f = by.get(FOCUS)
    L.append("> 生成：%s；数据时间：%s；来源：`forward_data/%s.jsonl` 的 auction 记录。" % (gen, snap.get("t"), day))
    L.append("> 只做竞价信息确认，不是买卖指令；不构成投资建议。")
    L.append("")
    if not f:
        L.append("**300308 在 auction 记录中缺失。**")
    else:
        px, pc = f.get("price"), f.get("prev")
        gap = ((px - pc) / pc * 100.0) if (px is not None and pc) else None
        bids = f.get("bids") or []
        asks = f.get("asks") or []
        bids_pos = [x for x in bids if (x.get("vol") or 0) > 0 and (x.get("price") or 0) > 0]
        asks_pos = [x for x in asks if (x.get("vol") or 0) > 0 and (x.get("price") or 0) > 0]
        avol = f.get("vol") or (bids_pos[0].get("vol") if bids_pos else 0)
        L.append("## 1. 300308 竞价数据")
        L.append("")
        L.append("| 项目 | 数值 |")
        L.append("|---|---:|")
        L.append("| 竞价价 | %s |" % px)
        L.append("| 前收 | %s |" % pc)
        L.append("| 缺口 | %s |" % (("%+.2f%%" % gap) if gap is not None else "缺"))
        L.append("| 竞价量（手，vol 或买一量） | %s |" % avol)
        L.append("| 竞价额（万） | %s |" % f.get("amountWan"))
        L.append("| 买一 / 卖一 | %s / %s |" % (
            ("%s×%s" % (bids[0].get("price"), bids[0].get("vol"))) if bids else "缺",
            ("%s×%s" % (asks[0].get("price"), asks[0].get("vol"))) if asks else "缺"))
        L.append("")
        if gap is None:
            L.append("缺口无法计算。")
        elif gap >= 1.5:
            L.append("- 竞价归类：**高开**（≥+1.5%）；仍需看 CPO 同行与开盘承接，不把高开当追买理由。")
        elif gap > 0:
            L.append("- 竞价归类：**小幅高开**（0~+1.5%）；开盘 5–15 分钟看是否放量站稳。")
        elif gap > -1.5:
            L.append("- 竞价归类：**小幅低开/平开偏弱**（-1.5%~0）；先看 450.50 一带承接。")
        else:
            L.append("- 竞价归类：**低开**（≤-1.5%）；先看是否收回关键位，不把低开直接当买点。")
        if bids_pos:
            L.append("- 买盘前五：%s" % " / ".join("%s×%s" % (x.get("price"), x.get("vol")) for x in bids_pos[:5]))
        if asks_pos:
            L.append("- 卖盘前五：%s" % " / ".join("%s×%s" % (x.get("price"), x.get("vol")) for x in asks_pos[:5]))
    tq = tencent_quote(FOCUS)
    if tq:
        L.append("")
        L.append("### 1.1 腾讯 09:26 实盘核对")
        L.append("")
        L.append("| 项目 | 腾讯实时/首笔 | 时间 |")
        L.append("|---|---:|---|")
        L.append("| 现价 / 开盘 | %s / %s | %s |" % (tq.get("price"), tq.get("open"), tq.get("time")))
        L.append("| 前收 / 日高 / 日低 | %s / %s / %s | %s |" % (
            tq.get("prev"), tq.get("high"), tq.get("low"), tq.get("time")))
        if f and f.get("price") is not None and tq.get("price") is not None:
            d = (tq["price"] - f["price"]) / f["price"] * 100.0
            if abs(d) >= 0.2:
                L.append("")
                L.append("> **数据差异提示**：PWA auction=%s，腾讯 09:26=%s（差 %+.2f%%）；以腾讯开盘/首笔为准，PWA 拍卖快照只作 09:25 参考，本差异记入数据异常。" % (
                    f["price"], tq["price"], d))
            else:
                L.append("")
                L.append("- 与 PWA auction 价差 %+.2f%%，在 0.2%% 容差内。" % d)
    L.append("")
    L.append("## 2. CPO 同行竞价")
    L.append("")
    L.append("| 代码 | 名称 | 竞价 | 前收 | 缺口 |")
    L.append("|---|---|---:|---:|---:|")
    for code, name in PEERS:
        s = by.get(code)
        if not s:
            L.append("| %s | %s | 缺 | 缺 | 缺 |" % (code, name))
            continue
        pc = s.get("prev")
        gap = ((s.get("price") - pc) / pc * 100.0) if (s.get("price") is not None and pc) else None
        L.append("| %s | %s | %s | %s | %s |" % (
            code, name, s.get("price"), pc, ("%+.2f%%" % gap) if gap is not None else "缺"))
    L.append("")
    L.append("## 3. 与盘前文件对照")
    L.append("")
    p = os.path.join(OUT, "%s_premarket.md" % day)
    if os.path.exists(p):
        L.append("- 已有盘前文件：`%s`；请对照第 3 节三种情景与关键位。" % p)
        L.append("- 若竞价否定盘前情景（例如高开无量/低开破位），以竞价与开盘后真实走势为准，不硬套。")
    else:
        L.append("- **今日盘前文件缺失**；竞价只能做事实记录，不能声称“符合/不符合盘前情景”。")
    L.append("")
    L.append("## 4. 数据缺口")
    L.append("")
    L.append("- 竞价记录只有 09:25 一次快照；09:20–09:25 的竞价变化、撤单/挂单变化不完整。")
    L.append("- 没有 3 秒分笔/逐笔竞价明细时，不能从竞价推断全天走势；9:30 后以自动分笔与资金流为准。")
    L.append("")
    L.append("不构成投资建议。")
    L.append("")
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "%s_auction.md" % day)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("saved", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
