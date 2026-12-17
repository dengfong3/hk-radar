# -*- coding: utf-8 -*-
"""Confirmed 300308 account / target lines for focus reports.

Target and hard-stop equities are fixed from the 2026-12-17 confirmation and
do not roll with price. This module only formats; it never trades.
"""
import io
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ACCOUNT_FILE = os.path.join(BASE, "research", "focus", "300308", "account.json")


def load_account():
    d = {
        "shares": 200,
        "cost": 393.5876,
        "cash": 80000.0,
        "base_equity": 171598.0,
        "target_equity": 205917.60,
        "stop_equity": 163018.10,
        "updated_at": "2026-12-17",
    }
    try:
        with io.open(ACCOUNT_FILE, encoding="utf-8") as f:
            d.update(json.load(f))
    except Exception:
        pass
    return d


def account_lines(price, title="账户与目标（按 2026-12-17 确认口径）"):
    a = load_account()
    shares = int(a["shares"])
    cost = float(a["cost"])
    cash = float(a["cash"])
    target_eq = float(a["target_equity"])
    stop_eq = float(a["stop_equity"])
    target_px = (target_eq - cash) / shares if shares else None
    stop_px = (stop_eq - cash) / shares if shares else None
    L = ["## " + title, ""]
    if price is None:
        L.append("- 现价缺失，账户浮盈与目标价暂不计算。")
        return L
    px = float(price)
    mkt = shares * px
    unreal = (px - cost) * shares
    unreal_pct = (px / cost - 1.0) * 100.0 if cost else 0.0
    L.append("| 项目 | 数值 |")
    L.append("|---|---:|")
    L.append("| 300308 持仓 | **%d 股**（全部可卖） |" % shares)
    L.append("| 用户确认成本 | **%.4f 元/股**（成本金额 %.2f） |" % (cost, cost * shares))
    L.append("| 可用现金 | **%s 元**（全部可用） |" % format(cash, ",.0f"))
    L.append("| 当前价 / 持股市值 | %.2f / **%s 元** |" % (px, format(mkt, ",.0f")))
    L.append("| 未实现盈亏 | **%+.2f 元（%+.2f%%）** |" % (unreal, unreal_pct))
    L.append("| 基准权益（12-17 确认） | **%s 元** |" % format(float(a["base_equity"]), ",.0f"))
    L.append("| +20%% 目标权益 / 需股价 | **%s 元 / %.2f**（当前 %d 股口径） |" % (
        format(target_eq, ",.2f"), target_px, shares))
    L.append("| -5%% 硬止损权益 / 需股价 | **%s 元 / %.2f** |" % (
        format(stop_eq, ",.2f"), stop_px))
    L.append("")
    L.append("- **-5%% 是账户回撤硬线，不是成本止损**：%.2f 仍高于成本 %.4f；跌破即按纪律降仓/清仓，不等“回本”。" % (
        stop_px, cost))
    L.append("- 目标/止损权益固定按 12-17 基数，不随每日价格滚动重置；加仓后按总股数与剩余现金重算所需股价。")
    L.append("- 数据来自用户确认的非交易口径；系统不自动下单。不构成投资建议。")
    return L
