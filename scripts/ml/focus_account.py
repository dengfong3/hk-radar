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
from datetime import date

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


def actual_lines(price, a):
    """User-reported actual position (from 2026-12-21), separate from the 12/17 plan basis.

    FIFO is assumed: the 100 shares bought on 12/21 were T+1 locked that day,
    so both sales were old shares. On a later date the remaining 100 new
    shares are unlocked unless account.json was updated again today.
    """
    ac = a.get("actual") or {}
    if not ac:
        return []
    px = float(price)
    shares = int(ac.get("shares", 200))
    old_sh = int(ac.get("old_shares", 100))
    new_sh = int(ac.get("new_shares", 100))
    cost_old = float(ac.get("cost_old", 393.5876))
    cost_new = float(ac.get("cost_new", 454.99))
    cost_fifo = float(ac.get("cost_fifo", 424.2876))
    total_cost = float(ac.get("total_cost", cost_fifo * shares))
    # T+1 lock only applies on the day account.json was last updated. On
    # 2026-12-22 the 100 shares bought on 12/21 become sellable.
    ac_date = str(ac.get("updated_at", ""))[:10]
    today = date.today().isoformat()
    locked = int(ac.get("new_locked_today", 100)) if ac_date == today else 0
    sale_price = ac.get("sale_price")
    sales = ac.get("sales") or []
    buys = ac.get("buys") or []
    cash = ac.get("cash")
    if cash is None and sale_price is not None:
        cash = 80000.0 - 100.0 * cost_new + 100.0 * float(sale_price)
    realized = ac.get("realized")
    if realized is None and sale_price is not None:
        realized = 100.0 * (float(sale_price) - cost_old)
    floating = (px - cost_fifo) * shares
    mkt = px * shares
    lock_note = "今日 T+1 锁定，下一交易日可卖" if locked > 0 else "今日已 T+1 解锁、可卖"
    pending = sale_price is None
    if sales:
        sale_txt = "已确认 " + " / ".join("%.2f" % float(s["price"]) for s in sales)
    elif pending:
        sale_txt = "待确认"
    else:
        sale_txt = "已确认 %.2f" % float(sale_price)
    first_time = sales[0].get("time", "10:43") if sales else "10:43"
    last_time = sales[-1].get("time", "14:54") if sales else "14:54"
    heading = "## 实际持仓（%s 用户确认；今日未卖出）" % ac_date if (ac_date == today and old_sh > 0 and new_sh > 0) else "## 实际持仓（%s 用户自述；卖出价%s）" % (ac_date or "2026-12-21", sale_txt)
    L = [heading, ""]
    if pending:
        L.append("> 与上表 12/17 基准口径分开：用户早上 454.99 加 100 股，%s 后减 100 股；按 FIFO 卖出的是老仓。新买 100 股 T+1 锁定，今天不能卖。卖出价 P 尚未确认，现金/已实现/账户权益标“待确认”。" % first_time)
    elif old_sh > 0 and new_sh > 0 and buys:
        b = buys[-1]
        lock_word = "今日 T+1 锁定、下一交易日可卖" if locked > 0 else "已过 T+1、可卖"
        L.append("> 与上表 12/17 基准口径分开：用户 %s %s 以 **%.2f 元买入 %d 股**，现总持仓 **%d 股**（老仓 %d@%.2f + 新仓 %d@%.2f）；新仓 %d 股%s，老仓 %d 股可卖；%s。现金 %s 元；已实现累计 **+%.2f 元**（历史卖出 %d 股）。" % (
            b.get("date", ac_date), b.get("time", ""), float(b.get("price", cost_new)), int(b.get("shares", new_sh)),
            shares, old_sh, cost_old, new_sh, cost_new, new_sh, lock_word, old_sh,
            "今日未卖出" if ac_date == today else "按用户最新确认未卖出",
            format(float(cash or 0), ",.0f"), float(realized or 0), sum(int(s.get("shares", 100)) for s in sales)))
    elif shares == 0:
        L.append("> 与上表 12/17 基准口径分开：12/22 10:28 用户确认卖出最后 100 股（12/21 新买）@440.65，**已清仓**；累计卖出 300 股（447.58 / 445.22 / 440.65）；现金 167,846 元；累计已实现 +9,128.48 元；当前 0 股、100% 现金。")
    elif old_sh == 0 and shares == new_sh and buys:
        b = buys[-1]
        L.append("> 与上表 12/17 基准口径分开：用户在此前清仓后，%s %s 回报以 **%.2f 元买入 %d 股**（当前唯一持仓，%s）；现金 %s 元；已实现累计 +%.2f 元。原计划“200 股 + 80,000 现金/成本 393.5876”仅是 12/17 基准记录，不是当前实盘；新仓以止盈止损纪律管理，不补仓、不自动下单。" % (
            ac_date or "2026-12-23", b.get("time", ""), float(b.get("price", cost_new)), int(b.get("shares", shares)), lock_note, format(float(cash or 0), ",.0f"), float(realized or 0)))
    elif sales and len(sales) > 1:
        if locked > 0:
            L.append("> 与上表 12/17 基准口径分开：用户早上 454.99 加 100 股，%s 后减 100 股（@%.2f），%s 再减 100 股（@%.2f）；T+1 锁定今日新买 100 股，故两次卖出的都是老仓。当前剩 100 股今日新买，锁定至 12/22。" % (first_time, float(sales[0]["price"]), last_time, float(sales[-1]["price"])))
        else:
            L.append("> 与上表 12/17 基准口径分开：用户早上 454.99 加 100 股，%s 后减 100 股（@%.2f），%s 再减 100 股（@%.2f）；两次卖出的都是老仓。剩余 100 股为 12/21 新买，今日已 T+1 解锁，可卖。" % (first_time, float(sales[0]["price"]), last_time, float(sales[-1]["price"])))
    elif old_sh > 0 and new_sh > 0:
        lv = ac.get("new_pos_levels") or {}
        sp = ac.get("stop_plan") or {}
        rebound = lv.get("rebound") or [375.83, 378.18, 381.47, 384.90]
        reb_text = " / ".join("%.2f" % float(x) for x in rebound)
        warn = float(sp.get("warn", lv.get("warn", 365.0)))
        hard = float(sp.get("hard", lv.get("hard", 354.51)))
        L.append("- 原计划 450.50 / 439.46 / 435.09 已于 12/22 清仓后结束，不再用于当前 %d 股；当前实盘：老仓 %d@%.2f（可卖）+ 新仓 %d@%.2f（%s），FIFO 成本 %.4f，现金 %s，已实现 +%.2f（历史卖出，非今日）。" % (
            shares, old_sh, cost_old, new_sh, cost_new, "今日 T+1 锁定、下一交易日可卖" if locked > 0 else "已过 T+1、可卖", cost_fifo, format(float(cash or 0), ",.0f"), float(realized or 0)))
        L.append("- 当前风控位：**%.2f 警示 / %.2f 硬参考 / 350 下一支撑**；反弹观察 **%s**；不补仓、不摊薄、不自动下单；%s。" % (warn, hard, reb_text, "今日新仓 T+1 锁定，仅老仓可卖" if locked > 0 else "两笔均已过 T+1、均可卖"))
    else:
        L.append("> 与上表 12/17 基准口径分开：用户早上 454.99 加 100 股，%s 后减 100 股，卖出价 %.2f 已确认；按 FIFO 卖出的是老仓。新买 100 股 T+1 锁定，今天不能卖。" % (first_time, float(sale_price)))
    L.append("")
    L.append("| 项目 | 数值 |")
    L.append("|---|---:|")
    L.append("| 当前总持仓 | **%d 股**（老仓 %d + 新仓 %d） |" % (shares, old_sh, new_sh))
    if shares == 0:
        lock_txt = "已清仓"
    elif locked > 0:
        lock_txt = "新仓 %d 锁定（T+1，下一交易日可卖）" % locked
    else:
        lock_txt = "新仓 %d 已解锁（T+1 可卖）" % new_sh
    L.append("| 今日可卖 / 锁定 | **%d 股 / %d 股**（%s） |" % (shares - locked, locked, lock_txt))
    L.append("| FIFO 持仓成本 | **%.4f 元/股**（总成本 %s 元） |" % (cost_fifo, format(total_cost, ",.2f")))
    L.append("| 老仓 / 新仓成本 | %.4f / %.2f |" % (cost_old, cost_new))
    if sales:
        for i, s in enumerate(sales, 1):
            L.append("| 卖出 %d 股成交价 #%d | **%.2f 元/股** |" % (int(s.get("shares", 100)), i, float(s["price"])))
    elif sale_price is None:
        L.append("| 卖出 100 股成交价 P | **待确认** |")
    else:
        L.append("| 卖出 100 股成交价 P | **%.2f 元/股** |" % float(sale_price))
    if cash is None:
        L.append("| 现金 | **待确认**（80,000 - 45,499 + 100P） |")
    else:
        L.append("| 现金 | **%s 元** |" % format(float(cash), ",.0f"))
    sold_sh = sum(int(s.get("shares", 100)) for s in sales) if sales else (100 if sale_price is not None else 0)
    if realized is None:
        L.append("| 已实现盈亏（卖老仓 %d 股） | **待确认**（100×(P-393.5876)） |" % sold_sh)
    else:
        L.append("| 已实现盈亏（累计卖出 %d 股） | **%+.2f 元** |" % (sold_sh, float(realized)))
    L.append("| 当前价 / 剩余 %d 股市值 | %.2f / **%s 元** |" % (shares, px, format(mkt, ",.0f")))
    L.append("| 剩余 %d 股浮动盈亏（按 FIFO 成本） | **%+.2f 元**（老仓约 %+.2f；新仓约 %+.2f） |" % (
        shares,
        floating, old_sh * (px - cost_old), new_sh * (px - cost_new)))
    if cash is None:
        L.append("| 账户权益 / 较 12-17 基准 | **待确认**（现金未知） |")
    else:
        eq = mkt + float(cash)
        base_eq = float(a["base_equity"])
        L.append("| 账户权益 / 较 12-17 基准 | **%s 元 / %+.2f%%** |" % (
            format(eq, ",.0f"), (eq / base_eq - 1.0) * 100.0 if base_eq else 0.0))
    L.append("")
    if shares == 0:
        L.append("- 已于 2026-12-22 10:28 按纪律清仓 100 股 @440.65；当前 **0 股、100% 现金（167,846 元）**。原计划“200 股 + 80,000 现金”和“成本 393.5876”仅是 12/17 基准记录，不是当前实盘。")
        L.append("- 10:52 已跌破 435.09 硬线，**取消回补**；空仓不接刀。只有重新站回 441/444 以上并止跌，才重新评估；不自动下单。")
    elif buys and old_sh == 0 and shares == new_sh:
        b = buys[-1]
        sp = ac.get("stop_plan") or {}
        lv = ac.get("new_pos_levels") or {}
        rebound = lv.get("rebound") or [375.83, 378.18, 381.47, 384.90]
        reb_text = " / ".join("%.2f" % float(x) for x in rebound)
        L.append("- 新仓 %d 股、成本 %.2f（%s %s 成交回报）；%s。新仓纪律：跌破 **%.2f** 为破位警示，**%.2f** 为硬止损参考；反弹 **%s** 为减仓/落袋观察位（当日关键位，以盘前/开盘报告为准）；不补仓、不摊薄、不自动下单。" % (
            int(b.get("shares", shares)), float(b.get("price", cost_new)), ac_date or "2026-12-23", b.get("time", ""), lock_note, float(sp.get("warn", 370.0)), float(sp.get("hard", 365.0)), reb_text))
        L.append("- 原计划“450.50 下方连续 15 分钟减 100 / 439.46 / 435.09”已于 12/22 清仓后结束，不再用于新仓；新仓风控以 %.2f/%.2f 与 %s 为准。" % (float(sp.get("warn", 370.0)), float(sp.get("hard", 365.0)), reb_text))
    elif old_sh == 0 and shares == new_sh:
        if locked > 0:
            L.append("- 原计划是“200 股 + 80,000 现金”；今日两次按规则减仓后实际剩 **100 股**，全部为今日新买（成本 454.99、T+1 锁定至 12/22），现金 123,781。上表的“200 股/全部可卖/现金 80,000/历史成本 393.5876”是 **12/17 基准记录**，不是当前实盘，风险判断以后文实际持仓为准。")
            L.append("- 今日已按“450.50 下方连续 15 分钟”规则两次减老仓：100 股 @447.58、100 股 @445.22；剩余 100 股今日不能卖，明日才可卖。若明日跌破 435.09 仍需按硬止损纪律处理；不补仓、不追买、不自动下单。")
        else:
            L.append("- 原计划是“200 股 + 80,000 现金”；上一交易日（12/21）两次按规则减仓后实际剩 **100 股**（老仓 0），全部为 12/21 新买（成本 454.99，今日已 T+1 解锁），现金 123,781。上表的“200 股/全部可卖/现金 80,000/历史成本 393.5876”是 **12/17 基准记录**，不是当前实盘，风险判断以后文实际持仓为准。")
            L.append("- 上一交易日（12/21）已按“450.50 下方连续 15 分钟”规则两次减老仓：100 股 @447.58、100 股 @445.22；今日剩余 **100 股全部可卖**。若跌破 435.09 按硬止损纪律处理；不补仓、不追买、不自动下单。")
    elif old_sh > 0 and new_sh > 0:
        lv = ac.get("new_pos_levels") or {}
        sp = ac.get("stop_plan") or {}
        rebound = lv.get("rebound") or [375.83, 378.18, 381.47, 384.90]
        reb_text = " / ".join("%.2f" % float(x) for x in rebound)
        warn = float(sp.get("warn", lv.get("warn", 365.0)))
        hard = float(sp.get("hard", lv.get("hard", 354.51)))
        L.append("- 原计划 450.50 / 439.46 / 435.09 已于 12/22 清仓后结束，不再用于当前 %d 股；当前实盘：老仓 %d@%.2f（可卖）+ 新仓 %d@%.2f（%s），FIFO 成本 %.4f，现金 %s，已实现 +%.2f（历史卖出，非今日）。" % (
            shares, old_sh, cost_old, new_sh, cost_new, "今日 T+1 锁定、下一交易日可卖" if locked > 0 else "已过 T+1、可卖", cost_fifo, format(float(cash or 0), ",.0f"), float(realized or 0)))
        L.append("- 当前风控位：**%.2f 警示 / %.2f 硬参考 / 350 下一支撑**；反弹观察 **%s**；不补仓、不摊薄、不自动下单；%s。当前以每日盘前/盘中/收盘报告的关键位与纪律为准。" % (warn, hard, reb_text, "今日新仓 T+1 锁定，仅老仓可卖" if locked > 0 else "老仓已过 T+1、可卖"))
    else:
        L.append("- 原计划是“200 股 + 80,000 现金”；实盘后仍是 200 股，但其中 100 股为今日新买、锁定至 12/22；成本由 393.5876 抬到 424.2876（FIFO），现金不再足额 80,000。上表的“全部可卖/现金 80,000/历史成本 393.5876”是 **12/17 基准记录**，不是当前实盘，风险判断以后文实际持仓为准。")
        L.append("- 今日 450.50 已触发减 100；用户已减 100。若今日跌破 439.46/435.09，200 股方案下今日最多再卖 100 老仓，新买 100 无法当日卖出，隔夜风险更大；若按原计划风险口径降到总仓 100，还需再卖 100 老仓（剩 100 新仓锁定到明天）。")
    L.append("- 不补仓、不追买、不自动下单；卖出价/成交时间以用户券商回报为准。")
    return L


def account_lines(price, title="考核基准与目标（股价主口径 + 账户参考）"):
    a = load_account()
    shares = int(a["shares"])
    cost = float(a["cost"])
    # top-level cash 是实际现金；基准口径用 base_cash（12/17 基准 80,000）。
    # 保留兼容：旧 account.json 没有 base_cash 时退回 cash。
    cash = float(a.get("base_cash", a["cash"]))
    base_price = float(a.get("base_price", 457.99))
    target_price = float(a.get("target_price", 549.59))
    stop_price = float(a.get("stop_price", 435.09))
    target_eq = float(a["target_equity"])
    stop_eq = float(a["stop_equity"])
    target_px = (target_eq - cash) / shares if shares else None
    stop_px = (stop_eq - cash) / shares if shares else None
    L = ["## " + title, ""]
    if a.get("actual"):
        L.append("> 下表为 **12/17 基准口径**（200 股 + 80,000 现金、历史成本 393.5876），不是当前实盘；当前实际持仓见后文“实际持仓”一节。")
        L.append("")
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
    actual = a.get("actual") or {}
    if actual:
        L.append("| 300308 持仓（基准口径） | **%d 股** |" % shares)
    else:
        L.append("| 300308 持仓 | **%d 股**（全部可卖） |" % shares)
    L.append("| **考核基准（12-17 收盘）** | **%.2f 元/股** |" % base_price)
    L.append("| **考核基准权益**（200 股 + 80,000 现金） | **%s 元** |" % format(float(a["base_equity"]), ",.0f"))
    L.append("| **主考核：股价 +20%%** | **%.2f 元/股** |" % target_price)
    L.append("| **主考核：股价 -5%% 硬线** | **%.2f 元/股** |" % stop_price)
    L.append("| **账户参考 +20%% 目标权益 / 需股价** | **%s 元 / %.2f**（当前 %d 股口径） |" % (
        format(target_eq, ",.2f"), target_px, shares))
    L.append("| **账户参考 -5%% 硬线权益 / 需股价** | **%s 元 / %.2f** |" % (
        format(stop_eq, ",.2f"), stop_px))
    if actual:
        L.append("| 可用现金（基准口径） | **%s 元** |" % format(cash, ",.0f"))
    else:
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
    L.append("- 历史成本/现金/全部可卖为 12/17 基准口径；如已发生实盘变动，以后文“实际持仓”为准。")
    L.append("- 数据来自用户确认的非交易口径；系统不自动下单。不构成投资建议。")
    if a.get("actual"):
        L.append("")
    L.extend(actual_lines(price, a))
    return L
