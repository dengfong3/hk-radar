# -*- coding: utf-8 -*-
"""Confirmed 300308 target lines for focus reports.

Primary basis follows the user's literal instruction: stock price from the
2026-12-17 close (457.99 -> +20% 549.59 / -5% 435.09). Account equity is shown
as a reference because 80,000 cash is not invested. The module only formats;
it never trades.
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
        "base_price": 457.99,
        "target_price": 549.59,
        "stop_price": 435.09,
        "primary": "price",
        "basis": "2026-12-17 close; price primary; cost historical only",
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


def account_lines(price, title="考核基准与目标（股价主口径 + 账户参考）"):
    a = load_account()
    shares = int(a["shares"])
    cost = float(a["cost"])
    cash = float(a["cash"])
    base_price = float(a.get("base_price", 457.99))
    target_price = float(a.get("target_price", 549.59))
    stop_price = float(a.get("stop_price", 435.09))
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
    equity = mkt + cash
    base_eq = float(a["base_equity"])
    perf_pct = (equity / base_eq - 1.0) * 100.0 if base_eq else 0.0
    price_ret_pct = (px / base_price - 1.0) * 100.0 if base_price else 0.0
    unreal = (px - cost) * shares
    unreal_pct = (px / cost - 1.0) * 100.0 if cost else 0.0
    L.append("| 项目 | 数值 |")
    L.append("|---|---:|")
    L.append("| 300308 持仓 | **%d 股**（全部可卖） |" % shares)
    L.append("| **考核基准（12-17 收盘）** | **%.2f 元/股** |" % base_price)
    L.append("| **考核基准权益**（200 股 + 80,000 现金） | **%s 元** |" % format(float(a["base_equity"]), ",.0f"))
    L.append("| **主考核：股价 +20%%** | **%.2f 元/股** |" % target_price)
    L.append("| **主考核：股价 -5%% 硬线** | **%.2f 元/股** |" % stop_price)
    L.append("| **账户参考 +20%% 目标权益 / 需股价** | **%s 元 / %.2f**（当前 %d 股口径） |" % (
        format(target_eq, ",.2f"), target_px, shares))
    L.append("| **账户参考 -5%% 硬线权益 / 需股价** | **%s 元 / %.2f** |" % (
        format(stop_eq, ",.2f"), stop_px))
    L.append("| 可用现金 | **%s 元**（全部可用） |" % format(cash, ",.0f"))
    L.append("| 当前价 / 持股市值 | %.2f / **%s 元** |" % (px, format(mkt, ",.0f")))
    L.append("| **本轮账户收益**（12-17 收盘起算） | **%+.2f%%** / 权益 **%s 元** |" % (
        perf_pct, format(equity, ",.0f")))
    L.append("| **本轮股价涨跌**（12-17 收盘起算） | **%+.2f%%** |" % price_ret_pct)
    L.append("| 距 +20%% 股价目标 / 距 -5%% 股价线 | 还差 **%.2f 元/股** / 缓冲 **%.2f 元/股** |" % (
        max(0.0, target_price - px), max(0.0, px - stop_price)))
    L.append("| 距 +20%% 账户目标 / 距 -5%% 账户硬线 | 还差 **%s 元** / 缓冲 **%s 元** |" % (
        format(max(0.0, target_eq - equity), ",.0f"), format(max(0.0, equity - stop_eq), ",.0f")))
    L.append("| 历史成本（仅记录，**不作考核**） | **%.4f 元/股**（成本金额 %.2f） |" % (cost, cost * shares))
    L.append("| 历史浮盈（**不计入本轮考核**） | %+.2f 元（%+.2f%%） |" % (unreal, unreal_pct))
    L.append("")
    L.append("- **主考核=股价**：从 12/17 收盘 %.2f 起算，+20%% = **%.2f**，-5%% = **%.2f**；成本 %.4f 和今天之前的浮盈只是用户自己的历史成果，不作为系统成绩。" % (
        base_price, target_price, stop_price, cost))
    L.append("- **账户参考**（200 股 + 8 万现金）：股价到 %.2f 时账户约 %+.2f%%；账户 +20%%（%s）需 %.2f，账户 -5%%（%s）需 %.2f。这只是参考，不替代股价主目标。" % (
        target_price, ((shares * target_price + cash) / base_eq - 1.0) * 100.0,
        format(target_eq, ",.2f"), target_px,
        format(stop_eq, ",.2f"), stop_px))
    L.append("- 目标/止损价格固定按 12-17 基数，不随每日价格滚动重置；加仓后按总股数与剩余现金重算所需股价。")
    L.append("- 数据来自用户确认的非交易口径；系统不自动下单。不构成投资建议。")
    return L
