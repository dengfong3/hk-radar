#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""08:30 CPO/300308 盘前决策文件（只用上一交易日已落盘数据，不抓网络、不预测）。
产出: research/focus/300308/YYYYMMDD_premarket.md
数据源: research/forward_data/<prev>.jsonl 的最后一条 close/quote；缺失时明确写数据缺口并退出 2。
"""
import argparse
import datetime as dt
import io
import json
import os
import sys
from focus_account import account_lines

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FD = os.path.join(BASE, "research", "forward_data")
TICKS = os.path.join(FD, "ticks_auto")
OUT = os.path.join(BASE, "research", "focus", "300308")
FOCUS = "sz300308"
PEERS = [("sz300620", "光库科技"), ("sz300502", "新易盛"), ("sz300394", "天孚通信"),
         ("sh600183", "生益科技"), ("sz000988", "华工科技")]


def last_snapshot(day):
    p = os.path.join(FD, "%s.jsonl" % day)
    if not os.path.exists(p):
        return None
    snap = None
    with io.open(p, encoding="utf-8", errors="ignore") as f:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if o.get("type") in ("close", "quote") and o.get("stocks"):
                snap = o
    return snap


def prev_day(day):
    files = sorted(x[:-6] for x in os.listdir(FD) if len(x) == 14 and x.endswith(".jsonl"))
    cand = [x for x in files if x < day]
    return cand[-1] if cand else None


def tick_rows(day):
    """3 秒分笔汇总兜底：PWA watchlist 未包含同行时（如 600183）仍可给出昨收/高/低。"""
    p = os.path.join(TICKS, day, "summary_latest.json")
    if not os.path.exists(p):
        return {}
    try:
        obj = json.load(io.open(p, encoding="utf-8"))
        return {str(r.get("code", "")): r for r in obj.get("rows", []) if r.get("code")}
    except Exception:
        return {}


def vwap_of(s):
    v = s.get("vol") or 0
    a = s.get("amountWan") or 0
    return (a * 100.0 / v) if v > 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    ap.add_argument("--prev", default=None)
    ap.add_argument("--force", action="store_true", help="允许覆盖已有盘前文件（仅手动重跑用）")
    args = ap.parse_args()
    day = args.date
    prev = args.prev or prev_day(day)
    if not prev:
        print("premarket: no previous forward_data file", file=sys.stderr)
        return 2
    snap = last_snapshot(prev)
    if not snap:
        print("premarket: previous snapshot missing", prev, file=sys.stderr)
        return 2
    by = {s.get("code"): s for s in snap.get("stocks", [])}
    tick_by = tick_rows(prev)
    f = by.get(FOCUS)
    if not f:
        print("premarket: 300308 missing in", prev, file=sys.stderr)
        return 2
    px = f.get("price")
    hi, lo, pc = f.get("high"), f.get("low"), f.get("prev")
    vw = vwap_of(f)
    daypos = ((px - lo) / (hi - lo) * 100.0) if (px is not None and hi is not None and lo is not None and hi > lo) else None
    gen = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    L = []
    L.append("# 300308 中际旭创 · 盘前决策（%s）" % day)
    L.append("")
    L.append("> 生成：%s；数据截至上一交易日 %s 收盘；只用本地落盘数据，不抓新闻、不预测。" % (gen, prev))
    L.append("> 说明：本文件是盘前情景与关键位，不是买卖指令；不构成投资建议。")
    L.append("")
    L.extend(account_lines(px))
    L.append("")
    L.append("## 1. 上一交易日（%s）" % prev)
    L.append("")
    L.append("| 项目 | 数值 |")
    L.append("|---|---:|")
    L.append("| 收盘 | %s |" % px)
    L.append("| 前收 | %s |" % pc)
    L.append("| 日内高 / 低 | %s / %s |" % (hi, lo))
    L.append("| VWAP | %s |" % (round(vw, 2) if vw else "缺"))
    L.append("| 日位置 | %s |" % (round(daypos, 1) if daypos is not None else "缺"))
    L.append("")
    L.append("## 2. 明日关键位（情景参考，不是买卖建议）")
    L.append("")
    if px is not None and hi is not None and lo is not None:
        L.append("| 位置 | 价位 | 依据 |")
        L.append("|---|---:|---|")
        L.append("| 压力1 | %.2f | 前日高 |" % hi)
        L.append("| 压力2 | %.2f | 前日高 +2%% |" % (hi * 1.02))
        L.append("| 中轴 | %.2f | 前日 VWAP |" % vw if vw else "| 中轴 | 缺 | 前日 VWAP 缺 |")
        L.append("| 现价参考 | %.2f | 前收 |" % px)
        L.append("| 支撑1 | %.2f | 前日低 |" % lo)
        L.append("| 支撑2 | %.2f | 前日低 -2%% |" % (lo * 0.98))
        L.append("| 昨收（次日基准） | %.2f | 缺口参照 |" % px if px else "| 昨收（次日基准） | 缺 | 缺口参照缺 |")
        L.append("")
        L.append("- 缺口：高开 +1.5%% 约 %.2f；低开 -1.5%% 约 %.2f（以 12/17 收盘 %.2f 为基准）。" % (px * 1.015, px * 0.985, px))
    else:
        L.append("关键位数据缺失，不能编造。")
    L.append("")
    L.append("## 3. 三种情景（只做预案，不硬给方向）")
    L.append("")
    L.append("1. **高开/强开**：竞价在昨收上方且 CPO 同行同步；先看前日高附近是否放量突破，不追第一笔。")
    L.append("2. **平开/区间**：在昨收与 VWAP 之间震荡；只观察承接与 3 秒大单方向，不预设单边。")
    L.append("3. **低开/走弱**：跌破前日低；先看是否收回，不能把“低开”直接等同买点；风控优先。")
    L.append("")
    L.append("## 4. CPO 同行上一交易日")
    L.append("")
    L.append("| 代码 | 名称 | 收盘 | 涨跌幅 | 日高/低 |")
    L.append("|---|---|---:|---:|---|")
    for code, name in PEERS:
        s = by.get(code)
        if not s:
            t = tick_by.get(code[-6:])
            if t:
                s = {"price": t.get("price"), "chgPct": t.get("chgPct"),
                     "high": t.get("high"), "low": t.get("low")}
        if not s:
            L.append("| %s | %s | 缺 | 缺 | 缺 |" % (code, name))
            continue
        L.append("| %s | %s | %s | %s%% | %s / %s |" % (
            code, name, s.get("price"), s.get("chgPct"), s.get("high"), s.get("low")))
    L.append("")
    # 妙想 MCP：估值 + 财务指标（只作基本面背景，不是买卖信号）
    L.append("## 4.5 妙想 MCP 基本面/估值（辅助）")
    L.append("")
    try:
        from hithink_mcp import HithinkMCP
        mc = HithinkMCP(timeout=15)
        _val = mc.call_tool(
            "get_a_share_valuations_snapshot",
            {"thscodes": "300308.SZ,300620.SZ,300502.SZ,300394.SZ,600183.SH,000988.SZ"},
        )
        _vitems = (_val.get("data") or {}).get("item") or []
        _vby = {str(x.get("ticker")): x for x in _vitems}
        if _vitems:
            L.append("| 代码 | 名称 | PE(TTM) | PB(MRQ) | PS(TTM) |")
            L.append("|---|---|---:|---:|---:|")
            for _code in ("300308", "300620", "300502", "300394", "600183", "000988"):
                _v = _vby.get(_code)
                if not _v:
                    continue
                L.append("| %s | %s | %s | %s | %s |" % (
                    _code, _v.get("name", ""),
                    ("%.2f" % float(_v["pe_ttm"])) if _v.get("pe_ttm") is not None else "—",
                    ("%.2f" % float(_v["pb_mrq"])) if _v.get("pb_mrq") is not None else "—",
                    ("%.2f" % float(_v["ps_ttm"])) if _v.get("ps_ttm") is not None else "—",
                ))
        _year = int(day[:4])
        _month = int(day[4:6])
        _report = "%d-3" % (_year if _month >= 10 else _year - 1)
        _fin = mc.call_tool(
            "get_a_share_financials_indicators",
            {"thscode": "300308.SZ", "report": _report},
        )
        _ab = {a.get("ability"): {i.get("index_id"): i.get("value")
                                  for i in (a.get("indicators") or [])}
               for a in ((_fin.get("data") or {}).get("abilities") or [])}
        _g = _ab.get("growth", {})
        _p = _ab.get("profitability", {})
        _s = _ab.get("solvency", {})
        if _g or _p:
            def _f(v):
                try:
                    return "%.2f" % float(v)
                except Exception:
                    return "—"
            L.append("")
            L.append("- 300308 %s 财务指标（MCP）：营收同比 %s%%；归母净利同比 %s%%；"
                     "加权 ROE %s%%；毛利率 %s%%；资产负债率 %s%%。" % (
                         _report,
                         _f(_g.get("calculate_operating_income_yoy_growth_ratio")),
                         _f(_g.get("calculate_parent_holder_net_profit_yoy_growth_ratio")),
                         _f(_p.get("index_weighted_avg_roe")),
                         _f(_p.get("sale_gross_margin")),
                         _f(_s.get("assets_debt_ratio")),
                     ))
        L.append("- 只作基本面/估值背景，不改变价格关键位、仓位规则或买卖条件；MCP 不提供美股/新闻。")
    except Exception as _e:
        L.append("- MCP 基本面/估值暂不可用（%s: %s）；不影响价格关键位与情景。" % (
            type(_e).__name__, str(_e)[:100]))
    L.append("")
    L.append("## 5. 数据缺口与待确认")
    L.append("")
    L.append("- 本文件只使用 `research/forward_data/%s.jsonl`；若前一交易日 PWA 未开盘采集，数据缺失。" % prev)
    L.append("- 同行若 PWA 未采到，用 `research/forward_data/ticks_auto/%s/summary_latest.json` 兜底；两者都缺才标“缺”。" % prev)
    L.append("- **未自动抓取隔夜美股/宏观/公告**；08:30 后请结合消息面与 09:25 竞价确认，不把本文当完整信息。")
    L.append("- 没有 L2/3 秒分笔的次日盘前预测；盘前只给关键位与情景，不承诺胜率。")
    L.append("")
    L.append("## 6. 09:25 竞价确认要回答什么")
    L.append("")
    L.append("- 竞价相对昨收的缺口、量能；相对前日高/低的距离；CPO 同行是否同步。")
    L.append("- 竞价高开但无量 → 不追；低开但同行强 → 等开盘承接，不抢第一笔。")
    L.append("- 盘前情景是否被竞价确认/否定；若否定，执行对应情景，不硬套盘前判断。")
    L.append("")
    L.append("不构成投资建议。")
    L.append("")
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "%s_premarket.md" % day)
    if os.path.exists(p) and not args.force:
        print("premarket: existing, skip (use --force to overwrite)", p)
        return 0
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("saved", p, "prev", prev, "snap", snap.get("t"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
