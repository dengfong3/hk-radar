#!/usr/bin/env python3
"""每日数据与运行体检（08:25 定时；也可手动运行）。

目标：在用户打开盘前报告之前，先发现「任务没跑 / 行情没到 / 数据过期 / 报告缺失 /
线上版本不一致」等问题。只读检查，不修改任何业务数据。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RESEARCH = BASE / "research"
LOG_DIR = RESEARCH / "forward_data" / "logs"
PWA_URL = "https://dengfong3.github.io/hk-radar/index.html"

FOCUS_CODES = ["300308", "300620", "300502", "300394", "600183", "000988"]
LIVE_DEAL_DIR = Path(r"D:\eastmoney\swc8\data\Stock\DealL2File")
LIVE_TICK_DIR = Path(r"D:\eastmoney\swc8\data\Stock\TickData")
EXPECTED_TASKS = [
    "HKRadar-OpenEastmoney",
    "HKRadar-DataHealth",
    "HKRadar-Intraday",
    "HKRadar-OpenPWA",
    "HKRadar-OpenPWA-Pre",
    "HKRadar-OpenPWA-Pool",
    "HKRadar-TicksAuto",
    "HKRadar-Announcements",
    "HKRadar-L2Daily",
    "HKRadar-HistoryDaily",
    "HKRadar-Weekly",
    "HKRadar-WatchlistWatcher",
    "HKRadar-FocusMidday",
    "HKRadar-FocusReview",
    "HKRadar-FocusWeekly",
    "HKRadar-FocusPremarket",
    "HKRadar-FocusAuction",
]

checks: list[dict] = []


def add(cid: str, name: str, status: str, detail: str, value: object = None) -> None:
    checks.append({"id": cid, "name": name, "status": status, "detail": detail, "value": value})


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def parse_dt(s: str):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt)
        except Exception:
            continue
    return None


def check_tasks() -> None:
    ps = (
        "Get-ScheduledTask -TaskName 'HKRadar-*' | "
        "Select-Object TaskName,State | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        ).strip()
        data = json.loads(out) if out else []
        if isinstance(data, dict):
            data = [data]
        states = {str(x.get("TaskName")): str(x.get("State")) for x in data}
    except Exception as e:
        add("tasks", "Windows 计划任务", "warn", f"无法读取任务状态：{e}")
        return
    missing = [n for n in EXPECTED_TASKS if n not in states]
    disabled = [n for n, s in states.items() if s.lower() in ("disabled", "已禁用")]
    if missing or disabled:
        add("tasks", "Windows 计划任务", "fail", f"缺失={missing or '无'}；禁用={disabled or '无'}", states)
    else:
        add("tasks", "Windows 计划任务", "ok", f"{len(states)} 个 HKRadar 任务存在", states)


def check_ticks(now: datetime, trading: bool) -> None:
    day = now.strftime("%Y%m%d")
    path = RESEARCH / "forward_data" / "ticks_auto" / day / "summary_latest.json"
    if not path.exists():
        live = trading and (now.hour, now.minute) >= (9, 35)
        add("ticks", "3 秒分笔自动采集", "fail" if live else "info",
            f"今日尚无 summary_latest.json（{path.name}）；09:35 后若仍无则异常")
        return
    data = load_json(path) or {}
    rows = data.get("rows") or []
    codes = {str(r.get("code")) for r in rows}
    missing = [c for c in FOCUS_CODES if c not in codes]
    updated = parse_dt(str(data.get("updated", "")))
    age = int((now - updated).total_seconds()) if updated else None
    detail = f"{len(rows)} 只，更新 {(data.get('updated') or '?')}"
    if updated is None:
        detail += "；无法解析更新时间"
    elif age is not None:
        detail += f"（{age}s 前）"
    if missing:
        add("ticks", "3 秒分笔自动采集", "fail", detail + f"；缺少重点股：{missing}", sorted(codes))
    elif trading and 9 * 60 + 30 <= now.hour * 60 + now.minute <= 15 * 60 and (age is None or age > 180):
        add("ticks", "3 秒分笔自动采集", "fail", detail + "；盘中超过 180 秒未更新", sorted(codes))
    elif trading and now.hour * 60 + now.minute >= 15 * 60 + 7 and updated is not None \
            and updated.strftime("%H%M") >= "1500" and age is not None and age < 7200:
        add("ticks", "3 秒分笔自动采集", "ok", detail + "；已收盘（最后更新≥15:00）", sorted(codes))
    elif trading and age is not None and age > 600:
        add("ticks", "3 秒分笔自动采集", "warn", detail + "；超过 10 分钟未更新", sorted(codes))
    else:
        add("ticks", "3 秒分笔自动采集", "ok", detail, sorted(codes))


def check_focus(now: datetime, trading: bool) -> None:
    day = now.strftime("%Y%m%d")
    fdir = RESEARCH / "focus" / "300308"
    report = fdir / f"review_{day}.md"
    midday = fdir / f"mid_{day}.md"
    legacy = fdir / f"{day}.md"
    files = sorted(fdir.glob("*.md")) if fdir.exists() else []
    latest = files[-1].name if files else "无"
    if not report.exists():
        # 早盘 08:25 时今天的 15:10 复盘尚未生成是正常状态；应检查最近一份收盘终稿是否已存在，
        # 而不是把“今日未生成”误报成专项报告异常。
        prev = [f for f in files if f.name.startswith("review_") and f.name < report.name]
        prev_txt = ""
        if prev:
            try:
                prev_txt = prev[-1].read_text(encoding="utf-8", errors="ignore")
            except Exception:
                prev_txt = ""
        if prev and "非收盘终稿" not in prev_txt:
            add("focus", "300308 专项报告", "ok",
                f"今日 15:10 终稿待生成；最近收盘终稿 {prev[-1].name} 已存在；目录最新={latest}")
            return
        live = trading and (now.hour, now.minute) >= (15, 20)
        add("focus", "300308 专项报告", "warn" if live else "info",
            f"今日 review_{day}.md 未生成；午间={'有' if midday.exists() else '无'}；目录最新={latest}")
    else:
        txt = ""
        try:
            txt = report.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass
        trial = "非收盘终稿" in txt
        is_today = day == now.strftime("%Y%m%d")
        if trial:
            live = is_today and (now.hour, now.minute) >= (15, 20)
            add("focus", "300308 专项报告", "warn" if live else "info",
                f"{report.name} 仍是盘中试跑稿（非收盘终稿）；需等 15:10 终稿覆盖；午间={'有' if midday.exists() else '未生成'}", latest)
        else:
            add("focus", "300308 专项报告", "ok",
                f"{report.name} 已生成；午间={'有' if midday.exists() else '未生成'}；旧基线={'有' if legacy.exists() else '无'}", latest)


def check_focus_aux(now: datetime, trading: bool) -> None:
    """盘前/竞价文件：08:30 premarket、09:26 auction；同时检查上一交易日。"""
    fdir = RESEARCH / "focus" / "300308"
    day = now.strftime("%Y%m%d")
    pre = fdir / f"{day}_premarket.md"
    auc = fdir / f"{day}_auction.md"
    prev = now.date() - timedelta(days=1)
    while prev.weekday() >= 5:
        prev -= timedelta(days=1)
    pday = prev.strftime("%Y%m%d")
    ppre = fdir / f"{pday}_premarket.md"
    pauc = fdir / f"{pday}_auction.md"
    mins = now.hour * 60 + now.minute
    issues = []
    if not pre.exists() and trading and mins >= 8 * 60 + 35:
        issues.append("今日盘前缺失")
    if not auc.exists() and trading and mins >= 9 * 60 + 31:
        issues.append("今日竞价缺失")
    if trading and not ppre.exists():
        issues.append(f"上一交易日({pday})盘前缺失")
    if trading and not pauc.exists():
        issues.append(f"上一交易日({pday})竞价缺失")
    if not issues:
        add("focusaux", "盘前/竞价文件", "ok",
            f"今日盘前={'有' if pre.exists() else '待生成'}；今日竞价={'有' if auc.exists() else '待生成'}；"
            f"上一交易日({pday})盘前={'有' if ppre.exists() else '缺'}、竞价={'有' if pauc.exists() else '缺'}")
    else:
        add("focusaux", "盘前/竞价文件", "warn",
            "；".join(issues) + "（检查 HKRadar-FocusPremarket 08:20 / HKRadar-FocusAuction 09:26）")


def check_l2(now: datetime, trading: bool) -> None:
    root = RESEARCH / "forward_data" / "l2_raw"
    dirs = sorted([p for p in root.glob("20*") if p.is_dir()]) if root.exists() else []
    if not dirs:
        add("l2", "本地 L2 归档", "warn", "无 l2_raw 归档目录")
        return
    latest = dirs[-1]
    day = latest.name
    deals = list((latest / "DealL2File").glob("*.dat")) if (latest / "DealL2File").exists() else []
    ticks = list((latest / "TickData").glob("*.dat")) if (latest / "TickData").exists() else []
    has_focus = any(p.name == "0_300308.dat" for p in deals)
    has_focus_tick = any(p.name == "0_300308.dat" for p in ticks)
    latest_dt = parse_dt(day)
    gap = (now - latest_dt).days if latest_dt else None
    l2f = RESEARCH / "forward_data" / "l2_features" / f"l2_features_{day}.jsonl"
    snap = RESEARCH / "forward_data" / "l2_snapshot" / f"l2_snapshot_{day}.jsonl"
    snap_focus = None
    try:
        if snap.exists():
            for ln in snap.read_text(encoding="utf-8", errors="ignore").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    obj = json.loads(ln)
                    if str(obj.get("code", "")).endswith("300308"):
                        snap_focus = obj
                        break
                except Exception:
                    continue
    except Exception:
        pass
    cutoffs = []
    try:
        if l2f.exists():
            for ln in l2f.read_text(encoding="utf-8", errors="ignore").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    obj = json.loads(ln)
                    # 只看基准股 300308；其他股票有 14:45 不能证明 300308 有 14:45。
                    if str(obj.get("code", "")).endswith("300308"):
                        cutoffs.append(str(obj.get("cutoff", "")))
                except Exception:
                    continue
    except Exception:
        pass
    last_cut = max(cutoffs) if cutoffs else "无"
    # 15:05 归档、15:10 复盘后才把缺口当告警；盘前/盘中不因“昨日归档缺”提前报警。
    final_due = (now.hour, now.minute) >= (15, 10)
    # 2026-12-21：区分“历史归档有”和“今日实际采集到”。只看最新归档会把 12/18 的
    # TickData 当成今天有，盘中误报 INFO；今日 300308 未采集到任何 L2 时按 WARN 提醒。
    today_day = now.strftime("%Y%m%d")
    today_dir = root / today_day
    today_deals = list((today_dir / "DealL2File").glob("*.dat")) if (today_dir / "DealL2File").exists() else []
    today_ticks = list((today_dir / "TickData").glob("*.dat")) if (today_dir / "TickData").exists() else []
    live_deal = LIVE_DEAL_DIR / "0_300308.dat"
    live_tick = LIVE_TICK_DIR / "0_300308.dat"
    # 2026-12-30 修正：实时缓存文件可能是昨日遗留（例如 12/29 20:51 的 3.4MB 文件）。
    # 只看“存在且非空”会把昨日缓存误报成今日已采集；必须同时要求 mtime 是今天。
    def live_today(p: Path) -> bool:
        try:
            return (p.exists() and p.stat().st_size > 0
                    and datetime.fromtimestamp(p.stat().st_mtime).date() == now.date())
        except OSError:
            return False

    today_deal = live_today(live_deal) or any(p.name == "0_300308.dat" for p in today_deals)
    today_tick = live_today(live_tick) or any(p.name == "0_300308.dat" for p in today_ticks)
    if not (today_deal or today_tick):
        if final_due or (now.hour, now.minute) >= (9, 45):
            status = "warn"
        today_note = "；今日 300308 DealL2=无、TickData=无（客户端 L2 缓存未落盘/已清理，或未归档；不等于用户未打开）"
    elif not today_deal:
        today_note = "；今日 300308 DealL2=无、TickData=有（仅快照、无方向）"
    else:
        today_note = "；今日 300308 DealL2=有、TickData=%s" % ("有" if today_tick else "无")
    if not has_focus:
        if has_focus_tick:
            status = "warn" if final_due else "info"
            snap_note = "；快照特征已生成（无方向）" if snap_focus else ""
            suffix = "300308 逐笔成交缺失；逐笔快照 TickData 可用（仅价量、无方向）" + snap_note
        else:
            status = "warn" if final_due else "info"
            suffix = "300308 逐笔成交/逐笔快照均缺（需盘中打开其 L2 页或自动采集）"
    elif last_cut >= "14:45":
        status = "ok"
        suffix = f"300308 L2 特征最新时点 {last_cut}"
    else:
        status = "warn" if final_due else "info"
        if final_due:
            suffix = f"300308 L2 仅盘中部分（特征最新 {last_cut}，缺 14:45）；检查 L2 页面是否持续到收盘"
        else:
            suffix = f"300308 L2 特征最新时点 {last_cut}；15:05 归档后复算"
    # 上面的分支基于“最新归档”，若今日实际未采集到 300308 L2，必须覆盖为 WARN，
    # 避免把 12/18 归档当成今天有（2026-12-21 修正）。
    if not (today_deal or today_tick) and (final_due or (now.hour, now.minute) >= (9, 45)):
        status = "warn"
    detail = (f"最新归档 {day}（距今 {gap} 天）：DealL2 {len(deals)} 只、TickData {len(ticks)} 只；"
              f"300308 逐笔成交={'有' if has_focus else '无'}、逐笔快照={'有' if has_focus_tick else '无'}；{suffix}{today_note}")
    add("l2", "本地 L2 归档", status, detail)


def check_tdx(now: datetime) -> None:
    meta = load_json(RESEARCH / "tdx_5m_meta.json") or {}
    days = meta.get("days")
    rng = meta.get("date_range") or []
    latest = parse_dt(str(rng[-1])) if rng else None
    if not meta:
        add("tdx", "通达信 5 分钟数据", "fail", "缺少 research/tdx_5m_meta.json")
        return
    gap = (now - latest).days if latest else None
    status = "ok"
    if latest is None or (gap is not None and gap > 5):
        status = "warn"
    add("tdx", "通达信 5 分钟数据", status,
        f"{meta.get('stocks_parsed')} 只 / {days} 日 / {rng[0] if rng else '?'}–{rng[-1] if rng else '?'}；最新距今 {gap} 天")


def check_ext() -> None:
    meta = load_json(RESEARCH / "ext_data" / "download_meta.json") or {}
    ff = meta.get("fundflow") or {}
    lhb = meta.get("lhb") or {}
    # 2026-12-17: download_meta 只记录“最近一次运行”的 codes（上次中断时=6），
    # 但 fundflow/ 目录已有 451 个股票文件。健康检查以磁盘实际文件为准，
    # 同时单独检查重点 5 只是否覆盖，避免再把“6 只”误报给用户。
    ff_dir = RESEARCH / "ext_data" / "fundflow"
    ff_files = sorted(ff_dir.glob("*.json")) if ff_dir.exists() else []
    ff_codes = len(ff_files)
    ff_rows = 0
    for p in ff_files:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            ff_rows += len(obj.get("rows") or [])
        except Exception:
            continue
    focus_ff = ["sz300308", "sz300620", "sz300502", "sz300394", "sh600183"]
    focus_missing = [c for c in focus_ff if not (ff_dir / f"{c}.json").exists()]
    tdx_meta = load_json(RESEARCH / "tdx_5m_meta.json") or {}
    all_stocks = int(tdx_meta.get("stocks_parsed") or 0) or 5581
    cov = (100.0 * ff_codes / all_stocks) if all_stocks else 0.0
    if focus_missing:
        add("ext_fflow", "资金流数据", "warn",
            f"重点资金流缺失 {len(focus_missing)} 只：{'、'.join(focus_missing)}；全 A {ff_codes}/{all_stocks}（{cov:.1f}%），{ff_rows} 行")
    elif ff_codes >= all_stocks * 0.9:
        add("ext_fflow", "资金流数据", "ok",
            f"重点 {len(focus_ff)} 只全覆盖；全 A {ff_codes}/{all_stocks}，{ff_rows} 行；meta 记录 {meta.get('at', '?')}")
    else:
        add("ext_fflow", "资金流数据", "warn",
            f"重点 {len(focus_ff)} 只全覆盖；全 A 仅 {ff_codes}/{all_stocks}（{cov:.1f}%），{ff_rows} 行（尚未补齐；meta 运行 {meta.get('at', '?')}）")
    lhb_n = int(lhb.get("count") or 0)
    if lhb_n > 1000:
        add("ext_lhb", "龙虎榜历史", "ok", f"{lhb_n} 行 / {lhb.get('start', '?')}–{lhb.get('end', '?')}")
    else:
        add("ext_lhb", "龙虎榜历史", "warn", f"仅 {lhb_n} 行")


def check_announcements(now: datetime, trading: bool) -> None:
    adir = RESEARCH / "forward_data" / "announcements"
    files = sorted(adir.glob("announcements_*.json")) if adir.exists() else []
    if not files:
        add("ann", "公告采集", "warn", "无公告输出文件")
        return
    latest = files[-1].name.replace("announcements_", "").replace(".json", "")
    latest_dt = parse_dt(latest)
    gap = (now - latest_dt).days if latest_dt else None
    status = "ok" if gap is not None and gap <= 3 else "warn"
    add("ann", "公告采集", status, f"最新 {latest}；距今 {gap} 天；今天是否已跑需看 18:30 后")


def check_ledger(now: datetime) -> None:
    p = RESEARCH / "forward_data" / "alert_ledger" / "ledger.json"
    meta = load_json(RESEARCH / "forward_data" / "alert_ledger" / "meta.json") or {}
    if not p.exists():
        add("ledger", "弹窗结果台账", "info",
            "尚未同步；在 PWA「弹窗结果台账」点导出后，15:10/11:35 复盘任务会自动同步 Downloads 最新导出文件")
        return
    try:
        obj = json.loads(p.read_text(encoding="utf-8-sig"))
        entries = obj.get("entries") or []
        dash = now.strftime("%Y-%m-%d")
        today = [e for e in entries if str(e.get("date", "")) == dash]
        exported = str(obj.get("exportedAt", ""))
        add("ledger", "弹窗结果台账", "ok" if today else "info",
            f"已同步 {len(entries)} 条（今日 {len(today)} 条）；导出时间 {exported or meta.get('exportedAt', '?')}；"
            f"源文件 {meta.get('source', '?')}")
    except Exception as e:
        add("ledger", "弹窗结果台账", "warn", f"台账文件无法读取：{e}")


def check_pwa_version() -> None:
    local = "?"
    try:
        html = (BASE / "index.html").read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'var APP_VERSION\s*=\s*"([^"]+)"', html)
        local = m.group(1) if m else "?"
    except Exception:
        pass
    try:
        req = urllib.request.Request(PWA_URL, headers={"User-Agent": "hk-radar-health/1.0"})
        live = urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore")
        m = re.search(r'var APP_VERSION\s*=\s*"([^"]+)"', live)
        remote = m.group(1) if m else "?"
        if remote != local:
            add("pwa_version", "PWA 线上版本", "warn", f"本地={local}；线上={remote}（未发布或缓存）")
        else:
            add("pwa_version", "PWA 线上版本", "ok", f"{local}")
    except Exception as e:
        add("pwa_version", "PWA 线上版本", "warn", f"本地={local}；线上检查失败：{e}")


def check_mcp(now: datetime) -> None:
    """同花顺数据：REST 在本机曾 504，但 MCP 路由可用；作为独立数据源体检。"""
    try:
        sys.path.insert(0, str(BASE / "scripts" / "ml"))
        from hithink_mcp import HithinkMCP
        codes = "300308.SZ,300620.SZ,300502.SZ,300394.SZ,600183.SH"
        data = HithinkMCP(timeout=15).call_tool(
            "get_a_share_prices_snapshot", {"thscodes": codes}
        )
        items = (data.get("data") or {}).get("item") or []
        by = {x.get("ticker"): x for x in items}
        zj = by.get("300308") or {}
        if not items or not zj:
            add("mcp", "同花顺 MCP 数据", "warn", "MCP 返回空快照")
            return
        ts = (data.get("data") or {}).get("timestamp")
        when = datetime.fromtimestamp(ts / 1000).strftime("%H:%M:%S") if ts else "?"
        add(
            "mcp",
            "同花顺 MCP 数据",
            "ok",
            f"{len(items)} 只快照成功；300308 {zj.get('last_price')} "
            f"({float(zj.get('price_change_ratio_pct') or 0):+.2f}%)；快照 {when}",
            {"codes": sorted(by), "timestamp": ts},
        )
    except Exception as e:
        add("mcp", "同花顺 MCP 数据", "warn", f"不可用：{type(e).__name__}: {str(e)[:120]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-live", action="store_true", help="跳过线上版本检查")
    args = ap.parse_args()
    now = datetime.now()
    trading = now.weekday() < 5
    check_tasks()
    check_ticks(now, trading)
    check_focus(now, trading)
    check_focus_aux(now, trading)
    check_l2(now, trading)
    check_tdx(now)
    check_ext()
    check_announcements(now, trading)
    check_ledger(now)
    check_mcp(now)
    if not args.no_live:
        check_pwa_version()

    counts = {"ok": 0, "warn": 0, "fail": 0, "info": 0}
    for c in checks:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    icon = {"ok": "OK", "warn": "WARN", "fail": "FAIL", "info": "INFO"}
    day = now.strftime("%Y%m%d")
    lines = [
        f"# 数据体检 {now.strftime('%Y-%m-%d %H:%M')}",
        "",
        f"**结果：{counts['ok']} OK / {counts['warn']} WARN / {counts['fail']} FAIL / {counts['info']} INFO**",
        "",
        "| 检查 | 状态 | 详情 |",
        "|---|---|---|",
    ]
    for c in checks:
        lines.append(f"| {c['name']} | {icon.get(c['status'], c['status'])} | {c['detail']} |")
    md = "\n".join(lines) + "\n"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / f"data_health_{day}.md").write_text(md, encoding="utf-8")
    (LOG_DIR / f"data_health_{day}.json").write_text(
        json.dumps({"at": now.strftime("%Y-%m-%d %H:%M:%S"), "trading": trading, "counts": counts, "checks": checks},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(md)
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
