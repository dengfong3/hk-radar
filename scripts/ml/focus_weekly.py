# -*- coding: utf-8 -*-
"""CPO 重点监控每周自动复盘（周五 15:30）。
汇总本周每个交易日 3 秒分笔 summary、6 只重点股、日度资金流；只做复盘，不给买卖建议。
"""
import argparse, io, json, os, sys
from datetime import datetime, date, timedelta

BASE = r"E:\12-1-good\hk-radar-pwa"
FOCUS = [("300308", "中际旭创"), ("300620", "光库科技"), ("300502", "新易盛"),
         ("300394", "天孚通信"), ("600183", "生益科技"), ("000988", "华工科技")]
FF_DIR = os.path.join(BASE, "research", "ext_data", "fundflow")
OUT_DIR = os.path.join(BASE, "research", "focus", "weekly")
TICK_ROOT = os.path.join(BASE, "research", "forward_data", "ticks_auto")
L2F_ROOT = os.path.join(BASE, "research", "forward_data", "l2_features")
LEDGER = os.path.join(BASE, "research", "forward_data", "alert_ledger", "ledger.json")


def load_json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def fmt_money(v):
    if v is None:
        return "-"
    x = float(v)
    if abs(x) >= 1e8:
        return "%+.2f亿" % (x / 1e8)
    if abs(x) >= 1e4:
        return "%+.0f万" % (x / 1e4)
    return "%+.0f" % x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="周五日期 YYYYMMDD；默认今天")
    args = ap.parse_args()
    today = args.date or date.today().strftime("%Y%m%d")
    d0 = datetime.strptime(today, "%Y%m%d").date()
    monday = d0 - timedelta(days=d0.weekday())
    days = [(monday + timedelta(days=i)).strftime("%Y%m%d") for i in range(5)]
    available = []
    summaries = {}
    for day in days:
        p = os.path.join(TICK_ROOT, day, "summary_latest.json")
        if not os.path.exists(p):
            continue
        try:
            d = load_json(p)
            if d.get("rows"):
                available.append(day)
                summaries[day] = {r.get("code"): r for r in d.get("rows", [])}
        except Exception:
            pass

    os.makedirs(OUT_DIR, exist_ok=True)
    lines = []
    lines.append("# CPO 重点监控周报（%s ~ %s）" % (days[0], days[-1]))
    lines.append("")
    lines.append("> 自动生成：%s；数据来源：腾讯 3 秒分笔日终摘要、东财日度资金流。" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    lines.append("> 只做复盘与数据核对，不构成投资建议；本周可用交易日 %d 天。" % len(available))
    lines.append("")

    lines.append("## 1. 300308 本周日线（3 秒分笔摘要）")
    lines.append("")
    lines.append("| 日期 | 现价 | 涨跌 | 最高 | 最低 | VWAP | 当日大单净额 | 主动买占比 | 分笔最后时间 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    ok_days = []
    for day in available:
        r = summaries[day].get("300308")
        if not r:
            continue
        ok_days.append((day, r))
        lines.append("| %s | %.2f | %+.2f%% | %.2f | %.2f | %.2f | %s | %.1f%% | %s |" % (
            day, r.get("price", 0), r.get("chgPct", 0), r.get("high", 0), r.get("low", 0),
            r.get("vwap", 0), fmt_money(r.get("bigNet")),
            (r.get("activeBuyRatio") or 0) * 100, r.get("lastTime", "-")))
    if not ok_days:
        lines.append("| - | 缺失 | - | - | - | - | - | - | - |")
    else:
        first, last = ok_days[0][1], ok_days[-1][1]
        wk_ret = (float(last.get("price", 0)) / float(first.get("prevClose", 1)) - 1) * 100 if first.get("prevClose") else 0
        sum_big = sum(float(r.get("bigNet") or 0) for _, r in ok_days)
        hi = max(float(r.get("high") or 0) for _, r in ok_days)
        lo = min(float(r.get("low") or 0) for _, r in ok_days)
        lines.append("")
        lines.append("- 周涨跌（首日昨收→末日现价）：**%+.2f%%**；周内高/低：%.2f / %.2f；本周大单净额合计 **%s**。" % (
            wk_ret, hi, lo, fmt_money(sum_big)))
        if str(last.get("lastTime", "")) < "15:00":
            lines.append("- ⚠️ 末日分笔最后时间 %s，早于 15:00；本报告为**盘中/周中试跑，不是周终稿**，周五 15:30 会重算。" % last.get("lastTime"))
    lines.append("")

    lines.append("## 2. 六只重点股周度对比")
    lines.append("")
    lines.append("| 股票 | 周涨跌(首日昨收→末日现价) | 周大单净额合计 | 末日涨跌 | 末日主动买占比 | 相对300308 |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    base_ret = None
    if ok_days:
        base_ret = (float(ok_days[-1][1].get("price", 0)) / float(ok_days[0][1].get("prevClose", 1)) - 1) * 100 if ok_days[0][1].get("prevClose") else None
    for code, name in FOCUS:
        seq = []
        for day in available:
            r = summaries[day].get(code)
            if r:
                seq.append((day, r))
        if not seq:
            lines.append("| %s %s | - | - | - | - | - |" % (code, name))
            continue
        first, last = seq[0][1], seq[-1][1]
        ret = (float(last.get("price", 0)) / float(first.get("prevClose", 1)) - 1) * 100 if first.get("prevClose") else 0
        sbig = sum(float(r.get("bigNet") or 0) for _, r in seq)
        rel = (ret - base_ret) if base_ret is not None else None
        lines.append("| %s %s | %+.2f%% | %s | %+.2f%% | %.1f%% | %s |" % (
            code, name, ret, fmt_money(sbig), last.get("chgPct", 0), (last.get("activeBuyRatio") or 0) * 100,
            ("%+.2fpp" % rel) if rel is not None else "-"))
    lines.append("")

    lines.append("## 3. 日度资金流（最新收盘日 / 近5日）")
    lines.append("")
    lines.append("| 股票 | 最新日主力净额 | 近5日主力净额 | 数据日期 |")
    lines.append("|---|---:|---:|---|")
    for code, name in FOCUS:
        fn = None
        for pre in ("sz", "sh", "bj"):
            p = os.path.join(FF_DIR, pre + code + ".json")
            if os.path.exists(p):
                fn = p
                break
        if not fn:
            lines.append("| %s %s | - | - | 缺失 |" % (code, name))
            continue
        try:
            fd = load_json(fn)
            fr = fd.get("rows") or []
            if not fr:
                lines.append("| %s %s | - | - | 空 |" % (code, name))
                continue
            s5 = sum(float(x[1]) for x in fr[-5:])
            lines.append("| %s %s | %s | %s | %s |" % (code, name, fmt_money(fr[-1][1]), fmt_money(s5), fr[-1][0]))
        except Exception as e:
            lines.append("| %s %s | 读取失败 | - | %s |" % (code, name, e))
    lines.append("")

    lines.append("## 4. L2 与数据完整性")
    lines.append("")
    lines.append("| 日期 | 3 秒分笔 | L2 特征条数 | 300308 L2 时点 | 4 时点齐全 |")
    lines.append("|---|---:|---:|---|---|")
    l2_ok_days = 0
    for day in available:
        l2p = os.path.join(L2F_ROOT, "l2_features_%s.jsonl" % day)
        n = 0
        cuts = []
        if os.path.exists(l2p):
            try:
                with io.open(l2p, encoding="utf-8") as f:
                    for ln in f:
                        ln = ln.strip()
                        if not ln:
                            continue
                        try:
                            obj = json.loads(ln)
                        except Exception:
                            continue
                        n += 1
                        if str(obj.get("code", "")).endswith("300308"):
                            cuts.append(str(obj.get("cutoff", "")))
            except Exception:
                pass
        cuts = sorted(set(cuts))
        full = all(x in cuts for x in ("10:30", "11:20", "13:30", "14:45"))
        if full:
            l2_ok_days += 1
        lines.append("| %s | %s | %d | %s | %s |" % (
            day, "有" if day in available else "无", n, ",".join(cuts) if cuts else "无", "是" if full else "否"))
    lines.append("")
    lines.append("- 本周 300308 L2 四时点齐全天数：**%d / %d**。L2 只在盘中打开过该股 L2 页面时才有本地文件；缺失日不能补造。" % (l2_ok_days, len(available)))
    lines.append("")
    lines.append("## 5. 本周观察与下周动作")
    lines.append("")
    if ok_days:
        lines.append("- 300308 周内大单净额方向与价格方向是否同步：%s。" % (
            "同步（资金净流入且周涨）" if sum_big > 0 and wk_ret > 0 else
            "资金净流入但价格未涨（分歧）" if sum_big > 0 and wk_ret <= 0 else
            "资金净流出且价格下跌" if sum_big < 0 and wk_ret < 0 else "资金净流出但价格上涨（背离）"))
        lines.append("- 周内重点：%s。" % "、".join(
            "%s(%+.2f%%)" % (n, (float(summaries[ok_days[-1][0]].get(c, {}).get("price", 0)) / float(summaries[ok_days[0][0]].get(c, {}).get("prevClose", 1)) - 1) * 100 if summaries[ok_days[0][0]].get(c, {}).get("prevClose") else 0)
            for c, n in FOCUS))
    lines.append("- 下周观察：300308 相对 CPO 同类的资金强弱延续性；日度资金流与 3 秒大单方向是否一致；数据缺失/异常。")
    lines.append("- **规则/阈值不因周报直接改动**；候选规则必须经过 D2/D3 回放 + W1 同类/全 A 验证 + W2 shadow，不达 gate 不上线。")
    lines.append("- 数据核对：L2 本地归档、东财客户端 L2 页面是否保持；3 秒分笔是否覆盖完整交易日。")
    lines.append("- 本周已有证据：D2 规则回放、D3 首轮资金流条件化、W1 全 A 5m/日线均未产出 60%–70% 可部署候选；报告见 `research/focus/300308/rule_replay.md`、`docs/CPO_W1_fullA_5m_report.md`、`docs/CPO_D3_flow_daily_condition.md`。")
    lines.append("")
    lines.append("## 6. 弹窗结果台账（本周）")
    lines.append("")
    try:
        led = json.load(io.open(LEDGER, encoding="utf-8-sig")) if os.path.exists(LEDGER) else None
    except Exception:
        led = None
    if led and isinstance(led.get("entries"), list):
        day_set = set(available)
        wk = [e for e in led["entries"] if str(e.get("date", "")).replace("-", "") in day_set]
        by_src, cov = {}, {"ret5": 0, "ret15": 0, "ret30": 0, "retClose": 0, "retNextClose": 0}
        for e in wk:
            k = e.get("source", "规则")
            by_src[k] = by_src.get(k, 0) + 1
            o = e.get("out") or {}
            for kk in cov:
                if o.get(kk) is not None:
                    cov[kk] += 1
        lines.append("- 本周台账 **%d** 条；来源：%s；回填覆盖：5m %d、15m %d、30m %d、收盘 %d、次日收 %d。" % (
            len(wk), "、".join("%s %d" % (k, v) for k, v in sorted(by_src.items())) or "无",
            cov["ret5"], cov["ret15"], cov["ret30"], cov["retClose"], cov["retNextClose"]))
        if wk:
            lines.append("")
            lines.append("| 时间 | 股票 | 来源/标签 | 弹窗价 | 5m | 15m | 30m | 收盘 |")
            lines.append("|---|---|---|---:|---:|---:|---:|---:|")
            f2 = lambda v: "--" if v is None else ("%+.2f%%" % float(v))
            for e in wk[-15:]:
                o = e.get("out") or {}
                lines.append("| %s %s | %s %s | %s/%s | %.2f | %s | %s | %s | %s |" % (
                    e.get("date", ""), str(e.get("hhmm", ""))[:5], e.get("code", ""), e.get("name", ""),
                    e.get("source", ""), e.get("label", ""), float(e.get("price") or 0),
                    f2(o.get("ret5")), f2(o.get("ret15")), f2(o.get("ret30")), f2(o.get("retClose"))))
            lines.append("")
            lines.append("- 原始涨跌幅未扣成本、未人工核对；卖点看跌/买点看涨；样本少时只作观察，不据此改阈值。")
    else:
        lines.append("- 尚未同步弹窗台账（PWA 导出后 15:10/11:35 自动同步）；本周不补造。")
    lines.append("")

    out = os.path.join(OUT_DIR, "week_%s.md" % today)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    with io.open(os.path.join(OUT_DIR, "latest_weekly.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("saved", out, "days", available)
    return 0


if __name__ == "__main__":
    sys.exit(main())
