# -*- coding: utf-8 -*-
"""CPO 重点监控每日自动复盘（15:10 任务）。
只做数据汇总与规则观察，不生成买卖建议、不改 PWA 阈值。
数据：3 秒分笔 summary（腾讯）、6 只重点股、东财日度资金流、L2 本地归档状态。
"""
import argparse, io, json, os, sys, urllib.request
from datetime import datetime, date
from focus_account import account_lines

BASE = r"E:\12-1-good\hk-radar-pwa"
FOCUS = [("300308", "中际旭创"), ("300620", "光库科技"), ("300502", "新易盛"),
         ("300394", "天孚通信"), ("600183", "生益科技"), ("000988", "华工科技")]
FF_DIR = os.path.join(BASE, "research", "ext_data", "fundflow")
OUT_DIR = os.path.join(BASE, "research", "focus", "300308")
L2_FILE = r"D:\eastmoney\swc8\data\Stock\DealL2File\0_300308.dat"
TICK_FILE = r"D:\eastmoney\swc8\data\Stock\TickData\0_300308.dat"


def fetch_indices():
    """收盘后抓一次指数快照；失败返回空列表，报告明确写缺失，不补造。"""
    out = []
    try:
        req = urllib.request.Request(
            "https://qt.gtimg.cn/q=sh000001,sz399006,sh000688",
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
        raw = urllib.request.urlopen(req, timeout=6).read().decode("gbk", "ignore")
        for line in raw.split(";"):
            if "=" not in line:
                continue
            code, val = line.strip().split("=", 1)
            v = val.strip().strip('"').split("~")
            if len(v) > 33:
                out.append({"code": code.replace("v_", ""), "name": v[1],
                            "price": float(v[3]), "prev": float(v[4]),
                            "pct": float(v[32]), "time": v[30]})
    except Exception:
        return []
    return out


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


def fmt_p(v):
    try:
        return "%.2f" % float(v)
    except Exception:
        return "--"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="YYYYMMDD；默认今天")
    ap.add_argument("--partial-ok", action="store_true", help="盘中试跑（非终稿）")
    ap.add_argument("--ledger", default=os.path.join(BASE, "research", "forward_data", "alert_ledger", "ledger.json"),
                    help="PWA 弹窗台账导出文件（sync_alert_ledger.py 同步）")
    ap.add_argument("--midday", action="store_true", help="11:35 午间快照；输出 mid_YYYYMMDD.md")
    ap.add_argument("--open", action="store_true", help="09:35 开盘快照；输出 open_YYYYMMDD.md")
    args = ap.parse_args()
    today = args.date or date.today().strftime("%Y%m%d")
    now = datetime.now()
    os.makedirs(OUT_DIR, exist_ok=True)

    tick_dir = os.path.join(BASE, "research", "forward_data", "ticks_auto", today)
    sp = os.path.join(tick_dir, "summary_latest.json")
    lines = []
    ok = True
    rows = {}
    updated = ""
    if os.path.exists(sp):
        try:
            d = load_json(sp)
            updated = d.get("updated", "")
            for r in d.get("rows", []):
                rows[r.get("code")] = r
        except Exception as e:
            lines.append("> ⚠️ 分笔 summary 读取失败：%s" % e)
            ok = False
    else:
        lines.append("> ⚠️ 未找到 3 秒分笔 summary：`%s`" % sp)
        ok = False

    # CPO 重点股分笔
    slot = "开盘快照（09:35）" if args.open else ("午间快照（11:35）" if args.midday else "每日复盘（15:10）")
    lines.append("# 300308 中际旭创 + CPO 重点股 %s（%s）" % (slot, today))
    lines.append("")
    lines.append("> 自动生成：%s；数据口径：腾讯 3 秒逐笔（盘中主动买卖/大单≥100万）、东财日度资金流、本地 L2 归档状态。" % now.strftime("%Y-%m-%d %H:%M"))
    lines.append("> 仅供研究复盘，不构成投资建议；不是买卖信号。")
    lines.append("")
    # 妙想 MCP 快照作为独立交叉核验（REST 在本机曾 504，MCP 可用）。
    lines.append("## 0.5 妙想 MCP 快照交叉核验")
    lines.append("")
    try:
        from hithink_mcp import HithinkMCP
        _mcp_codes = "300308.SZ,300620.SZ,300502.SZ,300394.SZ,600183.SH,000988.SZ"
        _snap = HithinkMCP(timeout=15).call_tool(
            "get_a_share_prices_snapshot", {"thscodes": _mcp_codes}
        )
        _items = (_snap.get("data") or {}).get("item") or []
        _by = {str(x.get("ticker")): x for x in _items}
        if not _items:
            lines.append("- MCP 返回空快照，无法交叉核验。")
        else:
            lines.append("| 代码 | MCP 最新 | MCP 涨跌 | 本地 3 秒价 | 价差 | 日高/低 |")
            lines.append("|---|---:|---:|---:|---:|---|")
            for _code in ("300308", "300620", "300502", "300394", "600183", "000988"):
                _it = _by.get(_code)
                if not _it:
                    continue
                _p = _it.get("last_price")
                _lp = (rows.get(_code) or {}).get("price")
                _diff = "—"
                if _p is not None and _lp is not None:
                    try:
                        _diff = "%+.2f" % (float(_p) - float(_lp))
                    except Exception:
                        pass
                _pct = _it.get("price_change_ratio_pct")
                lines.append("| %s | %s | %s | %s | %s | %s / %s |" % (
                    _code, fmt_p(_p),
                    ("%+.2f%%" % float(_pct)) if _pct is not None else "—",
                    fmt_p(_lp), _diff,
                    fmt_p(_it.get("high_price")), fmt_p(_it.get("low_price")),
                ))
            lines.append("")
            lines.append("- 用途：只做官方快照与本地 3 秒采集的交叉核验；若冲突，先以 MCP 快照校验，不改变交易规则。")
    except Exception as _e:
        lines.append("- MCP 交叉核验失败（%s: %s）；本次报告仍依据本地 3 秒/5 分钟数据。" % (
            type(_e).__name__, str(_e)[:120]))
    lines.append("")
    # 0.6 影子规则：只展示，不参与生产弹窗或操作建议。
    lines.append("## 0.6 影子规则（仅观察，不改生产弹窗）")
    lines.append("")
    _live_p = os.path.join(OUT_DIR, "%s_shadow_live.json" % today)
    if os.path.exists(_live_p):
        try:
            _ld = load_json(_live_p)
            _fh = _ld.get("first_high") or {}
            _sh = _ld.get("second_high") or {}
            _ft = _ld.get("fail_tick") or {}
            lines.append("- 10:06 ShadowLive：**%s**；首高 %s @%s；次高 %s @%s；失败阈值 %s；触发 %s。" % (
                _ld.get("status", "?"),
                fmt_p(_fh.get("price")), _fh.get("time", "—"),
                fmt_p(_sh.get("price")), _sh.get("time", "—"),
                fmt_p(_ld.get("fail_threshold")),
                ("%s @%s" % (fmt_p(_ft.get("price")), _ft.get("time", "—"))) if _ft else "—"))
            if _ld.get("status") == "triggered":
                lines.append("- 影子提示：**早盘二次冲高失败已确认**（仅影子层；不替代生产弹窗，不构成操作建议）。")
            elif _ld.get("status") == "watching_failure":
                lines.append("- 影子提示：二次冲高已完成，仍在观察失败确认。")
            elif _ld.get("status") == "no_double_top":
                lines.append("- 影子提示：两次高点价差超出 0.8%，今日不构成二次冲高模型。")
            else:
                lines.append("- 影子提示：两次冲高尚未完成，暂不判断。")
            _out_p = os.path.join(OUT_DIR, "%s_shadow_outcome.json" % today)
            if os.path.exists(_out_p):
                try:
                    _od = load_json(_out_p)
                    _cp = _od.get("checkpoints") or {}
                    def _c(k):
                        x = _cp.get(k) or {}
                        return "%s @%s" % (fmt_p(x.get("price")), x.get("time", "—")) if x.get("price") is not None else "—"
                    lines.append("- 影子结果跟踪（%s）：触发 %s @%s；+5m %s；+15m %s；+30m %s；+60m %s；最新 %s @%s；盘后最低 %s / 最高 %s。" % (
                        _od.get("status", "?"), fmt_p(_od.get("trigger_price")), _od.get("trigger_time", "—"),
                        _c("5m"), _c("15m"), _c("30m"), _c("60m"),
                        fmt_p((_od.get("last") or {}).get("price")), (_od.get("last") or {}).get("time", "—"),
                        fmt_p((_od.get("min_after") or {}).get("price")), fmt_p((_od.get("max_after") or {}).get("price"))))
                except Exception as _e:
                    lines.append("- 影子结果跟踪读取失败（%s）。" % str(_e)[:100])
            _val_p = os.path.join(OUT_DIR, "shadow_validation_summary.json")
            if os.path.exists(_val_p):
                try:
                    _vs = load_json(_val_p)
                    lines.append("- 影子验证汇总（只观察）：实盘 %s 天、触发 %s 天、完成 %s 天、待完成 %s 天；30 分钟走弱 %s 天 / 收盘走弱 %s 天；需完成 %s 天才评估（当前%s）。" % (
                        _vs.get("live_days", "—"), _vs.get("triggered_days", "—"),
                        _vs.get("complete_days", "—"), _vs.get("pending_days", "—"),
                        _vs.get("down_30m_days", "—"), _vs.get("down_close_days", "—"),
                        _vs.get("min_days_for_decision", 5),
                        "已达" if _vs.get("ready_for_decision") else "未达"))
                except Exception:
                    pass
        except Exception as _e:
            lines.append("- ShadowLive 文件读取失败（%s）。" % str(_e)[:120])
    else:
        lines.append("- 10:06 ShadowLive 结果未生成（可能尚未到 10:30，或任务未运行）；不补造。")
    # 0.7 计划监控：把 450.50 的 15 分钟触发/二次破位状态放进午间与收盘复盘。
    _pl_p = os.path.join(OUT_DIR, "%s_plan_watch.json" % today)
    _newpos = False
    _cur_sh = 0
    _cur_old = 0
    _cur_new = 0
    try:
        _ac = load_json(os.path.join(OUT_DIR, "account.json"))
        _act = _ac.get("actual") or {}
        _cur_sh = int(_act.get("shares", 0) or 0)
        _cur_old = int(_act.get("old_shares", 0) or 0)
        _cur_new = int(_act.get("new_shares", 0) or 0)
        _newpos = _cur_sh > 0 and (_cur_old > 0 or _cur_new > 0)
    except Exception:
        _newpos = False
    if os.path.exists(_pl_p):
        try:
            _pl = load_json(_pl_p)
            if _newpos and _cur_old > 0 and _cur_new > 0:
                lines.append("## 0.7 计划监控（旧计划 450.50 / 439.46 / 435.09，仅历史回放；不适用当前 200 股）")
            elif _newpos:
                lines.append("## 0.7 计划监控（旧计划 450.50 / 439.46 / 435.09，仅历史回放；不适用当前新仓）")
            else:
                lines.append("## 0.7 计划监控（450.50 / 439.46 / 435.09，只观察）")
            lines.append("")
            _tr = _pl.get("triggers") or []
            _tr_txt = "、".join(str(x) for x in _tr) if _tr else "无"
            lines.append("- 状态 **%s**；现价 %s @%s；已触发：%s；当前连续低于 450.50：%s 秒（起点 %s）；区间最长低于：%s 秒。" % (
                _pl.get("status", "?"), fmt_p(_pl.get("price")), _pl.get("lastTick", "—"),
                _tr_txt, _pl.get("current_below_seconds", 0), _pl.get("current_below_start") or "—",
                _pl.get("max_below_seconds", 0)))
            if _newpos and _cur_old > 0 and _cur_new > 0:
                lines.append("- 以上为旧计划（12/17 基准 200 股）回放；**当前实盘 200 股（老 100@375.65 可卖 + 新 100@370.98 今日锁定）**，旧 450.50/439.46/435.09 不再用于当前仓位；当前以 **365 警示 / 354.51 硬参考 / 350 下一支撑**、反弹 375.83/378.18/381.47/384.90 管理；不自动下单，执行由用户决定。")
            elif _newpos:
                lines.append("- 以上为旧计划（12/17 基准 200 股）回放；**当前实盘为 100 股新仓（成本 375.65），旧 435.09 不再用于新仓**，新仓按 370.00 破位警示、365.00 硬参考、反弹 375.83/378.18/381.47/384.90 管理；不自动下单，执行由用户决定。")
            else:
                lines.append("- 仅作计划状态回放，不自动下单；二次破位是否减老仓由用户确认。")
            lines.append("")
        except Exception as _e:
            lines.append("- 计划监控读取失败（%s）。" % str(_e)[:100])
    _close_sh = os.path.join(OUT_DIR, "%s_alert_shadow.json" % today)
    if os.path.exists(_close_sh):
        try:
            _cs = load_json(_close_sh)
            _sm = _cs.get("summary") or {}
            lines.append("- 15:08 影子汇总：原始提示 %s；建议抑制 %s；观察降级 %s；二次冲高失败日 %s。" % (
                _sm.get("original_alerts", "—"), _sm.get("shadow_would_suppress", "—"),
                _sm.get("shadow_observe", "—"), _sm.get("new_second_high_warning", "—")))
        except Exception:
            pass
    lines.append("")
    # 盘前/竞价文件：08:30 premarket、09:26 auction 是否生成；并把关键位与实际收盘对照
    pre_p = os.path.join(OUT_DIR, "%s_premarket.md" % today)
    auc_p = os.path.join(OUT_DIR, "%s_auction.md" % today)
    lines.append("## 0. 盘前/竞价文件")
    lines.append("")
    def _read(p):
        try:
            return io.open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            return ""
    pre_t = _read(pre_p)
    auc_t = _read(auc_p)
    lines.append("- 盘前文件：%s（`%s`）" % ("有" if pre_t else "缺", os.path.basename(pre_p)))
    lines.append("- 竞价文件：%s（`%s`）" % ("有" if auc_t else "缺", os.path.basename(auc_p)))
    pre_levels = {}
    for key, lab in (("压力1", "p1"), ("中轴", "mid"), ("支撑1", "s1")):
        for ln in pre_t.splitlines():
            if ln.strip().startswith("| " + key + " |"):
                parts = [x.strip() for x in ln.strip().strip("|").split("|")]
                if len(parts) >= 2:
                    try:
                        pre_levels[lab] = float(parts[1])
                    except Exception:
                        pass
                break
    if pre_levels:
        lines.append("- 盘前关键位：压力1=%s / 中轴=%s / 支撑1=%s" % (
            fmt_p(pre_levels.get("p1")), fmt_p(pre_levels.get("mid")), fmt_p(pre_levels.get("s1"))))
    m300 = rows.get("300308") or {}
    close_px = m300.get("price")
    if pre_levels and close_px is not None:
        try:
            cp = float(close_px)
            if "p1" in pre_levels and "s1" in pre_levels:
                if cp > pre_levels["p1"]:
                    where = "收在盘前压力1上方"
                elif cp < pre_levels["s1"]:
                    where = "收在盘前支撑1下方"
                else:
                    where = "收在盘前支撑1与压力1之间"
                lines.append("- 实际收盘对照：%s（收盘 %s）" % (where, fmt_p(cp)))
        except Exception:
            pass
    if auc_t:
        gap = None
        cls = ""
        for ln in auc_t.splitlines():
            if "| 缺口 |" in ln:
                try:
                    gap = ln.split("|")[2].strip()
                except Exception:
                    pass
            if "竞价归类：" in ln:
                cls = ln.replace("- 竞价归类：", "").strip()
        lines.append("- 竞价摘要：缺口 %s；%s" % (gap or "缺", cls or "无归类"))
    if not pre_t or not auc_t:
        lines.append("- 缺口说明：盘前/竞价文件缺失时不做“盘前情景匹配”结论；不补造。")
    lines.append("")
    lines.append("## 1. 今日快照")
    lines.append("")
    if rows:
        lines.append("| 代码 | 名称 | 现价 | 涨跌 | 最高/最低 | VWAP | 日位置 | 主动买占比 | 当日大单净额 | 最近5m大单 | 分笔数/最后时间 |")
        lines.append("|---|---|---:|---:|---|---:|---:|---:|---:|---:|---|")
        for code, name in FOCUS:
            r = rows.get(code)
            if not r:
                lines.append("| %s | %s | - | - | - | - | - | - | - | - | 缺失 |" % (code, name))
                continue
            lines.append("| %s | %s | %.2f | %+.2f%% | %.2f / %.2f | %.2f | %.1f%% | %s | %s | %s | %s / %s |" % (
                code, name, r.get("price", 0), r.get("chgPct", 0), r.get("high", 0), r.get("low", 0),
                r.get("vwap", 0), r.get("dayPosPct", 0),
                ("%.1f%%" % (r.get("activeBuyRatio", 0) * 100)) if r.get("activeBuyRatio") is not None else "-",
                fmt_money(r.get("bigNet")), fmt_money(r.get("last5BigNet")),
                r.get("tickCount", 0), r.get("lastTime", "-")))
    else:
        lines.append("缺失分笔数据。")
        ok = False

    lines.append("")
    lines.extend(account_lines(close_px))
    lines.append("")
    lines.append("## 2. 结构观察（自动，不做方向判断）")
    lines.append("")
    r3 = rows.get("300308")
    if r3:
        px, vwap = float(r3.get("price", 0)), float(r3.get("vwap", 0) or 0)
        dev = (px / vwap - 1) * 100 if vwap else 0
        flow = "净流入" if (r3.get("bigNet") or 0) > 0 else "净流出" if (r3.get("bigNet") or 0) < 0 else "平衡"
        l5 = "最近5m大单净流出" if (r3.get("last5BigNet") or 0) < 0 else "最近5m大单净流入"
        lines.append("- 300308：现价 %.2f，VWAP %.2f，偏离 %+.2f%%；当日大单%s（%s），%s（%s）；主动买占比 %s。" % (
            px, vwap, dev, flow, fmt_money(r3.get("bigNet")), l5, fmt_money(r3.get("last5BigNet")),
            ("%.1f%%" % (r3.get("activeBuyRatio", 0) * 100)) if r3.get("activeBuyRatio") is not None else "-"))
        if px < vwap * 0.998 and (r3.get("bigNet") or 0) > 0:
            lines.append("- 价格在均价下方、但当日大单净流入：按 D3 首轮口径属于“价格弱/资金分歧”，**不能直接写成资金出逃或硬止损已破**；以台账/人工复核为准。")
        elif px < vwap * 0.998 and (r3.get("bigNet") or 0) < 0:
            lines.append("- 价格在均价下方且大单净流出：属于“价格弱 + 资金流出”共振，风险等级应高于单纯破 VWAP。")
        if r3.get("lastTime", "") and r3.get("lastTime", "") < "15:00":
            lines.append("- ⚠️ 分笔最后时间 %s，早于 15:00，报告为**盘中进行中**；15:10 任务会生成终稿。" % r3.get("lastTime"))
    else:
        lines.append("- 300308 分笔缺失。")

    lines.append("")
    lines.append("## 3. CPO 同类相对强弱")
    lines.append("")
    if rows:
        norm = []
        for code, name in FOCUS:
            r = rows.get(code)
            if r:
                norm.append((code, name, r.get("chgPct", 0) or 0, r.get("bigNet", 0) or 0, r.get("activeBuyRatio") or 0))
        norm.sort(key=lambda x: x[3], reverse=True)
        lines.append("| 排名(按当日大单净额) | 股票 | 涨跌 | 大单净额 | 主动买占比 |")
        lines.append("|---|---|---:|---:|---:|")
        for i, (code, name, chg, bn, ab) in enumerate(norm, 1):
            lines.append("| %d | %s %s | %+.2f%% | %s | %.1f%% |" % (i, code, name, chg, fmt_money(bn), ab * 100))
        if len(norm) >= 2:
            lines.append("")
            by_chg = sorted(norm, key=lambda x: x[2], reverse=True)
            lines.append("- 涨幅排序：%s；跌幅排序：%s。" % (
                "、".join("%s(%+.2f%%)" % (n, c) for _, n, c, _, _ in by_chg[:3]),
                "、".join("%s(%+.2f%%)" % (n, c) for _, n, c, _, _ in by_chg[-2:])))
            avg_chg = sum(c for _, _, c, _, _ in norm) / len(norm)
            up_n = sum(1 for _, _, c, _, _ in norm if c > 0)
            lines.append("- CPO 同行环境：%d 只中上涨 %d 只、下跌 %d 只；平均涨跌 %+.2f%%。" % (
                len(norm), up_n, len(norm) - up_n, avg_chg))
    else:
        lines.append("缺失。")

    lines.append("")
    lines.append("### 市场环境（15:10 抓取指数快照；失败则写明缺失）")
    lines.append("")
    idx = fetch_indices()
    if idx:
        lines.append("| 指数 | 现价 | 涨跌 | 抓取时间 |")
        lines.append("|---|---:|---:|---|")
        for x in idx:
            lines.append("| %s | %.2f | %+.2f%% | %s |" % (
                x["name"], x["price"], x["pct"], x["time"]))
        lines.append("")
        lines.append("- 说明：指数为脚本运行时抓取；若与 15:00 收盘有差异，以收盘为准；不参与规则触发。")
    else:
        lines.append("- 指数快照抓取失败/无网络；本节缺市场指数，不补造。")

    lines.append("")
    lines.append("## 4. 日度资金流（最近一日 / 近5日）")
    lines.append("")
    lines.append("| 股票 | 最近日主力净额 | 近5日主力净额 | 数据日期 |")
    lines.append("|---|---:|---:|---|")
    for code, name in FOCUS:
        # fundflow 文件名带市场前缀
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
            last = fr[-1]
            s5 = sum(float(x[1]) for x in fr[-5:])
            lines.append("| %s %s | %s | %s | %s |" % (code, name, fmt_money(last[1]), fmt_money(s5), last[0]))
        except Exception as e:
            lines.append("| %s %s | 读取失败 | - | %s |" % (code, name, e))

    lines.append("")
    lines.append("## 5. 本地 L2 分时特征（300308）")
    lines.append("")
    l2f = os.path.join(BASE, "research", "forward_data", "l2_features", "l2_features_%s.jsonl" % today)
    l2rows = []
    if os.path.exists(l2f):
        try:
            with io.open(l2f, encoding="utf-8") as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        obj = json.loads(ln)
                    except Exception:
                        continue
                    if str(obj.get("code", "")).endswith("300308"):
                        l2rows.append(obj)
        except Exception as e:
            lines.append("- L2 特征读取失败：%s" % e)
    if l2rows:
        lines.append("| 时点 | 最新 | 均价偏离 | 主动买占比 | 大单净额 | 特大单净额 | 尾盘大单 | 竞价买占比 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
        for obj in sorted(l2rows, key=lambda x: str(x.get("cutoff", ""))):
            f = obj.get("features") or {}
            lines.append("| %s | %.2f | %+.2f%% | %.1f%% | %s | %s | %s | %s |" % (
                obj.get("cutoff", "-"), float(f.get("last") or 0), float(f.get("devVwapPct") or 0),
                float(f.get("buyRatio") or 0), fmt_money(f.get("largeNet")), fmt_money(f.get("hugeNet")),
                fmt_money(f.get("tailLargeNet")),
                ("%.1f%%" % float(f.get("auctionBuyRatio"))) if f.get("auctionBuyRatio") is not None else "-"))
        lines.append("")
        lines.append("- L2 口径只作盘口/大单结构证据，不单独构成买卖信号；与 3 秒分笔主动买卖、日度资金流交叉看。")
    else:
        snapf = os.path.join(BASE, "research", "forward_data", "l2_snapshot", "l2_snapshot_%s.jsonl" % today)
        snaprow = None
        if os.path.exists(snapf):
            try:
                with io.open(snapf, encoding="utf-8") as f:
                    for ln in f:
                        ln = ln.strip()
                        if not ln:
                            continue
                        try:
                            obj = json.loads(ln)
                        except Exception:
                            continue
                        if str(obj.get("code", "")).endswith("300308"):
                            snaprow = obj
                            break
            except Exception:
                snaprow = None
        if snaprow:
            lines.append("| 时点 | 快照价 | 快照VWAP | 高 | 低 | 成交量 |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            for cut, c in sorted((snaprow.get("cutoffs") or {}).items()):
                lines.append("| %s%s | %.2f | %s | %.2f | %.2f | %s |" % (
                    cut, "（截至 %s）" % c.get("asOf", "-") if c.get("stale") else "",
                    float(c.get("price") or 0),
                    ("%.2f" % float(c["vwap"])) if c.get("vwap") else "-",
                    float(c.get("high") or 0), float(c.get("low") or 0),
                    fmt_money(c.get("volume"))))
            lines.append("")
            lines.append("- 今日 300308 的 **DealL2 逐笔成交**未生成；以上为 **TickData 逐笔快照**兜底（仅价/量/标志，无主动买卖方向，不能算大单净额/主动买占比）。")
            lines.append("- 逐笔快照共 %d 条，%s→%s；与 DealL2 逐笔成交口径不同，只作价格/量能参考。" % (
                int(snaprow.get("records") or 0), snaprow.get("firstTime", "-"), snaprow.get("lastTime", "-")))
        else:
            lines.append("- 今日 300308 的 L2 分时特征未生成，且未找到可用的 TickData 快照兜底。15:05 L2 任务应先归档并解析；15:10 复盘仍缺失时需检查本地 L2 是否在盘中打开过 300308 页面。")
    lines.append("")
    lines.append("## 5b. 3 秒分笔 × L2 × VWAP 交叉证据")
    lines.append("")
    r3x = rows.get("300308")
    if r3x and l2rows:
        latest_l2 = sorted(l2rows, key=lambda x: str(x.get("cutoff", "")))[-1]
        lf = latest_l2.get("features") or {}
        px = float(r3x.get("price") or 0)
        vwap = float(r3x.get("vwap") or 0)
        flow3 = float(r3x.get("bigNet") or 0)
        l2large = float(lf.get("largeNet") or 0)
        if px < vwap * 0.998 and flow3 < 0 and l2large < 0:
            label = "价格弱 + 3 秒大单净流出 + L2 大单净流出：同向偏弱（风险共振）"
        elif px < vwap * 0.998 and flow3 > 0:
            label = "价格弱 + 3 秒大单净流入：价格/资金分歧"
        elif px > vwap and flow3 > 0 and l2large > 0:
            label = "价格强 + 3 秒/L2 大单同向流入：结构性偏强"
        elif px > vwap and flow3 > 0 and l2large <= 0:
            label = "价格强但 L2 大单流出：上涨质量待确认"
        else:
            label = "价格与资金方向不一致：等待确认"
        lines.append("- 3 秒分笔：现价 %.2f，VWAP %.2f（偏离 %+.2f%%），当日大单 %s，最近 5 分钟大单 %s，主动买占比 %s。" % (
            px, vwap, (px / vwap - 1) * 100 if vwap else 0, fmt_money(flow3), fmt_money(r3x.get("last5BigNet")),
            ("%.1f%%" % (float(r3x.get("activeBuyRatio") or 0) * 100)) if r3x.get("activeBuyRatio") is not None else "-"))
        lines.append("- 最新 L2（%s）：大单净额 %s，特大单净额 %s，主动买占比 %s，均价偏离 %+.2f%%。" % (
            latest_l2.get("cutoff", "-"), fmt_money(l2large), fmt_money(lf.get("hugeNet")),
            ("%.1f%%" % float(lf.get("buyRatio") or 0)), float(lf.get("devVwapPct") or 0)))
        if str(latest_l2.get("cutoff", "")) != "14:45":
            lines.append("- ⚠️ L2 最新时点 %s 与当前 3 秒分笔不同步，仅作结构对照，不能当作同刻确认。" % latest_l2.get("cutoff", "-"))
        lines.append("- 自动标签：**%s**。这是证据汇总，不是买卖信号；是否提升提示精度必须经过 D2/D3 回放与 W2 影子验收。" % label)
    else:
        lines.append("- 3 秒分笔或 L2 特征缺失，无法做交叉证据；不补造结论。")
    lines.append("")
    lines.append("## 6. 弹窗结果台账")
    lines.append("")
    dash = today[:4] + "-" + today[4:6] + "-" + today[6:]
    try:
        ledger = json.load(io.open(args.ledger, encoding="utf-8-sig")) if os.path.exists(args.ledger) else None
    except Exception:
        ledger = None
    if ledger and isinstance(ledger.get("entries"), list):
        led = ledger["entries"]
        tod = [e for e in led if str(e.get("date", "")) == dash]
        lines.append("- 台账：`%s`；导出时间 %s；共 **%d** 条，今日 **%d** 条。" % (
            args.ledger, ledger.get("exportedAt", "-"), len(led), len(tod)))
        if tod:
            lines.append("")
            lines.append("| 时间 | 股票 | 来源/标签 | 弹窗价 | 复核 | 5m | 15m | 30m | 收盘 | 次日开/收 |")
            lines.append("|---|---|---|---:|---|---:|---:|---:|---:|---|")
            f2 = lambda v: "--" if v is None else ("%+.2f%%" % float(v))
            for e in tod[-20:]:
                o = e.get("out") or {}
                rv = e.get("review") or {}
                rvs = rv.get("decision") or ""
                if rv.get("confidence"):
                    rvs += "(%s%%)" % rv.get("confidence")
                lines.append("| %s | %s %s | %s/%s | %s | %s | %s | %s | %s | %s | %s |" % (
                    str(e.get("hhmm", ""))[:5], e.get("code", ""), e.get("name", ""),
                    e.get("source", ""), e.get("label", ""), fmt_p(e.get("price")),
                    rvs or "-", f2(o.get("ret5")), f2(o.get("ret15")), f2(o.get("ret30")),
                    f2(o.get("retClose")),
                    (f2(o.get("retNextOpen")) + " / " + f2(o.get("retNextClose"))) if (o.get("retNextOpen") is not None or o.get("retNextClose") is not None) else "--"))
            lines.append("")
            lines.append("- 表中为相对弹窗价的原始涨跌幅；卖点下跌为有利、买点上涨为有利，未扣交易成本、未做人工核对。台账只用于复盘，不改弹窗规则。")
            def led_dir(e):
                t = str(e.get("text", "")) + " " + str(e.get("label", "")) + " " + str(e.get("meta", {}).get("aiAction", ""))
                if any(k in t for k in ("卖出", "减仓", "清仓", "止损")):
                    return "sell"
                if any(k in t for k in ("买入", "建仓", "买点")):
                    return "buy"
                return ""
            stat_rows = []
            for e in tod:
                d = led_dir(e)
                if not d:
                    continue
                o = e.get("out") or {}
                stat_rows.append((d, o))
            if stat_rows:
                parts = []
                for k, name in (("ret5", "5m"), ("ret15", "15m"), ("ret30", "30m"), ("retClose", "收盘")):
                    vals = [(d, o.get(k)) for d, o in stat_rows if o.get(k) is not None]
                    if not vals:
                        continue
                    ok = sum(1 for d, v in vals if (v < 0 if d == "sell" else v > 0))
                    parts.append("%s %d/%d" % (name, ok, len(vals)))
                sells = sum(1 for d, _ in stat_rows if d == "sell")
                buys = len(stat_rows) - sells
                lines.append("- 方向已知记录 %d 条（卖 %d / 买 %d）；有利率：%s。样本很少时只看方向，不据此改阈值。"
                             % (len(stat_rows), sells, buys, "、".join(parts) or "暂无可回填结果"))
            else:
                lines.append("- 今日记录未识别出明确买卖方向（或为观察类），不做有利率统计。")
        else:
            lines.append("- 今日暂无弹窗记录（实际弹出一次后 PWA 自动记录；15:10 自动读取 Edge 本地台账或 Downloads 导出文件）。")
    else:
        lines.append("- 未同步弹窗台账：先在 PWA「弹窗结果台账」点「导出弹窗台账」，再运行 `scripts/ml/sync_alert_ledger.py`（15:10 任务会自动同步 Downloads 中最新的导出文件）；本报告不补造台账。")
    lines.append("")
    lines.append("## 7. 数据完整性")
    lines.append("")
    complete = True
    if rows:
        last_times = [r.get("lastTime", "") for r in rows.values() if r.get("lastTime")]
        lines.append("- 分笔：%d 只，最后时间 %s，更新时间 %s。" % (len(rows), max(last_times) if last_times else "缺失", updated))
        if max(last_times) < "15:00":
            complete = False
            lines.append("- 分笔未到 15:00，非收盘终稿。")
    else:
        complete = False
    l2_arch = os.path.join(BASE, "research", "forward_data", "l2_raw", today, "DealL2File", "0_300308.dat")
    live_ok = (today == date.today().strftime("%Y%m%d"))
    l2_use = l2_arch if os.path.exists(l2_arch) else (L2_FILE if live_ok and os.path.exists(L2_FILE) else "")
    l2_tick_arch = os.path.join(BASE, "research", "forward_data", "l2_raw", today, "TickData", "0_300308.dat")
    l2_tick_use = l2_tick_arch if os.path.exists(l2_tick_arch) else (TICK_FILE if live_ok and os.path.exists(TICK_FILE) else "")
    if l2_use:
        st = os.stat(l2_use)
        lines.append("- 300308 本地 L2：`%s`，%.1f MB，最后写入 %s。" % (l2_use, st.st_size / 1024 / 1024, datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")))
    elif l2_tick_use:
        st = os.stat(l2_tick_use)
        lines.append("- 300308 本地 L2：未发现 `DealL2File\\0_300308.dat`（逐笔成交）；但找到 TickData 逐笔快照 `%s`，%.1f MB，最后写入 %s（仅价量、无方向；见第 5 节兜底）。" % (
            l2_tick_use, st.st_size / 1024 / 1024, datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")))
    else:
        lines.append("- 300308 本地 L2：逐笔成交与 TickData 逐笔快照均未发现（只在东财客户端打开过对应 L2 页面时才有）。")
    lines.append("- 日度资金流为最近收盘日；当日盘中资金以 3 秒分笔大单口径为准。")
    lines.append("- 数据缺口/异常需在 15:10 后复核；弹窗台账见第 6 节（未同步则注明未同步，不补造）。")
    lines.append("")
    lines.append("## 8. 明日观察位")
    lines.append("")
    if r3:
        lines.append("- 参考位：今日高 %.2f / 低 %.2f / VWAP %.2f / 昨收 %.2f。" % (
            r3.get("high", 0), r3.get("low", 0), r3.get("vwap", 0), r3.get("prevClose", 0)))
        lines.append("- 规则回放结论：D2 的 VWAP3/MA30/放量破位/前低均无稳定正收益；D3 首轮 flow 条件不构成硬规则。**不因单日复盘修改规则或阈值。**")
        lines.append("- 重点观察：300308 相对 CPO 同类的大单净额与主动买占比是否延续；光库/新易盛/天孚/生益/华工的资金分化。")
    lines.append("")

    fname = "open_%s.md" % today if args.open else ("mid_%s.md" % today if args.midday else "review_%s.md" % today)
    out = os.path.join(OUT_DIR, fname)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    # 最新指针：午间不覆盖 15:10 终稿指针
    ptr = "latest_open.md" if args.open else ("latest_mid.md" if args.midday else "latest_review.md")
    with io.open(os.path.join(OUT_DIR, ptr), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("saved", out, "complete", complete, "ok", ok)
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
