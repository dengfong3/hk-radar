#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""15:00 收盘快报（300308）——只读、只写文件、不下单。

输出 research/focus/300308/close_YYYYMMDD.md，供 15:02 前主动汇报使用；
不依赖 PWA/东财页面，不修改规则/模型。
"""
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parents[2]
OUT = BASE / "research" / "focus" / "300308"
TZ = ZoneInfo("Asia/Shanghai")


def fetch():
    req = urllib.request.Request(
        "https://qt.gtimg.cn/q=sz300308",
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
    )
    p = urllib.request.urlopen(req, timeout=10).read().decode("gbk", "ignore").split('"')[1].split("~")
    return {
        "price": float(p[3]), "prev": float(p[4]), "open": float(p[5]),
        "high": float(p[33]), "low": float(p[34]), "pct": float(p[32]),
        "time": p[30], "amount_wan": float(p[37]) if p[37] else 0.0,
        "volume": float(p[36]) if p[36] else 0.0,
    }


def sellable_for_date(act, day=None):
    """T+1 只锁定买入当日；account.json 的 updated_at 不是今天时，全部解锁。

    返回 (今日可卖股数, 今日锁定股数)。避免 12/31 仍按 12/30 的
    new_locked_today=100 把已解锁的新仓算成锁定。
    """
    act = act or {}
    today = day or datetime.now(TZ).strftime("%Y-%m-%d")
    updated = str(act.get("updated_at") or "")[:10]
    locked = int(act.get("new_locked_today") or 0) if updated == today else 0
    return max(0, int(act.get("shares") or 0) - locked), locked


def main():
    q = fetch()
    now = datetime.now(TZ)
    day = now.strftime("%Y%m%d")
    acct = {}
    ap = BASE / "research" / "focus" / "300308" / "account.json"
    try:
        acct = json.loads(ap.read_text(encoding="utf-8"))
    except Exception:
        pass
    act = acct.get("actual") or {}
    pos = act.get("positions") or acct.get("positions") or []
    locked_today = 0
    if not pos and act.get("shares"):
        shares = int(act.get("shares") or 0)
        sellable, locked_today = sellable_for_date(act, now.strftime("%Y-%m-%d"))
        pos = [{
            "code": "300308",
            "shares": shares,
            "cost": act.get("cost_fifo") or acct.get("cost") or 0,
            "sellable_today": sellable,
        }]
    cash = act.get("cash") if act.get("cash") is not None else acct.get("cash")
    realized = act.get("realized")
    lines = [
        "# 300308 收盘快报（%s）" % day,
        "",
        "> 生成时间：%s；腾讯行情时间：%s；仅供研究，不构成投资建议；不自动下单。" % (now.strftime("%H:%M:%S"), q["time"]),
        "",
        "## 收盘",
        "- 现价 **%.2f（%+.2f%%）**；开 %.2f、高 **%.2f**、低 **%.2f**；昨收 %.2f；成交额 %.2f 亿。" % (
            q["price"], q["pct"], q["open"], q["high"], q["low"], q["prev"], q["amount_wan"] / 10000.0),
        "- 关键位：386.75 / 381.47 / 375.65 / 365.00 / 354.51 / 350.00；393.00 / 400.00。",
        "",
        "## 账户（以 account.json 为准）",
    ]
    if pos:
        for p in pos:
            lines.append("- %s：%s 股，成本 %.4f，今日可卖 %s" % (
                p.get("code"), p.get("shares"), float(p.get("cost") or 0), p.get("sellable_today")))
    else:
        lines.append("- 无持仓记录")
    if cash is not None:
        lines.append("- 现金：%.2f 元" % float(cash))
    if realized is not None:
        lines.append("- 已实现盈亏（累计）：%+.2f 元" % float(realized))
    if locked_today:
        lines.append("- 今日锁定：%s 股（T+1，下一交易日可卖）" % locked_today)
    lines += [
        "",
        "## 15:15 复盘需补",
        "- 生产/影子弹窗 5/15/30 分钟结果；L2/TickData 归档；是否触发 365/375.65/386.75；实际成交（如有）；明日计划。",
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / ("close_%s.md" % day)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
