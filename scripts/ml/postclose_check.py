#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘后验收：15:10 终稿、L2 14:45、3 秒分笔 15:00、台账与任务日志。

用途：15:20 后运行，回答“今天的自动复盘链路到底有没有真的跑完”。
只做审计，不改 PWA、不改报告、不改台账。
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
RESEARCH = BASE / "research"


def read_text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def read_json(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now().strftime("%Y%m%d"))
    args = ap.parse_args()
    day = args.date
    focus = RESEARCH / "focus" / "300308"
    review = focus / f"review_{day}.md"
    txt = read_text(review)
    rows = []

    def row(name, ok, detail):
        rows.append((name, ok, detail))

    row("300308 收盘终稿", bool(txt) and "非收盘终稿" not in txt,
        f"{review.name}；非收盘终稿={'有' if '非收盘终稿' in txt else '无'}；L2 14:45={'有' if '14:45' in txt else '无'}")

    tick_root = RESEARCH / "forward_data" / "ticks_auto" / day
    last_summary = None
    last_ts = ""
    if (tick_root / "summary.jsonl").exists():
        for ln in read_text(tick_root / "summary.jsonl").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                o = json.loads(ln)
            except Exception:
                continue
            last_summary = o
            last_ts = str(o.get("lastTime") or o.get("time") or o.get("ts") or "")
    row("3 秒分笔覆盖", bool(last_summary) and ("15:00" in last_ts or "14:59" in last_ts or "15:0" in last_ts),
        f"summary 最新={last_ts or '无'}；最新代码={(last_summary or {}).get('code', '?') if isinstance(last_summary, dict) else '?'}")

    l2p = RESEARCH / "forward_data" / "l2_features" / f"l2_features_{day}.jsonl"
    cuts = []
    if l2p.exists():
        for ln in read_text(l2p).splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                o = json.loads(ln)
            except Exception:
                continue
            if str(o.get("code", "")).endswith("300308"):
                cuts.append(str(o.get("cutoff", "")))
    cuts = sorted(set(cuts))
    row("L2 300308 四时点", all(x in cuts for x in ("10:30", "11:20", "13:30", "14:45")),
        "时点=" + (",".join(cuts) if cuts else "无"))

    ledger = read_json(RESEARCH / "forward_data" / "alert_ledger" / "ledger.json", {}) or {}
    entries = ledger.get("entries") or []
    meta = read_json(RESEARCH / "forward_data" / "alert_ledger" / "meta.json", {}) or {}
    today = [e for e in entries if str(e.get("at", ""))[:10] == f"{day[:4]}-{day[4:6]}-{day[6:]}"]
    row("弹窗结果台账", True,
        f"来源={meta.get('source', '?')}；导出={meta.get('exportedAt', '?')}；总={len(entries)}；今日={len(today)}（0 条也是合法结果）")

    logs = sorted((RESEARCH / "forward_data" / "logs").glob(f"focusreview_{day}_*.log")) if (RESEARCH / "forward_data" / "logs").exists() else []
    last_log = logs[-1] if logs else None
    logtxt = read_text(last_log) if last_log else ""
    row("15:10 复盘任务日志", bool(last_log) and "TASK=focusreview done" in logtxt,
        f"{last_log.name if last_log else '无'}；done={'有' if 'TASK=focusreview done' in logtxt else '无'}")

    l2logs = sorted((RESEARCH / "forward_data" / "logs").glob(f"l2_{day}_*.log")) if (RESEARCH / "forward_data" / "logs").exists() else []
    l2log = read_text(l2logs[-1]) if l2logs else ""
    row("15:05 L2 归档日志", bool(l2logs) and "TASK=l2 done" in l2log,
        f"{l2logs[-1].name if l2logs else '无'}；done={'有' if 'TASK=l2 done' in l2log else '无'}")

    ok_n = sum(1 for _, ok, _ in rows if ok)
    out = focus / f"postclose_{day}.md"
    lines = [f"# 盘后验收 {day}", "", f"生成时间：{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "",
             f"**结果：{ok_n}/{len(rows)} 通过**", "", "| 检查 | 结果 | 说明 |", "|---|---|---|"]
    for name, ok, detail in rows:
        lines.append(f"| {name} | {'PASS' if ok else 'WARN'} | {detail} |")
    lines += ["", "> 审计只读；未通过项应保留，不得用补造数据消除。"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"saved {out} pass {ok_n}/{len(rows)}")
    for name, ok, detail in rows:
        print(("PASS" if ok else "WARN"), name, "|", detail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
