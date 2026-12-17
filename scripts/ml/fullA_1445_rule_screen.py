#!/usr/bin/env python3
"""全 A 14:45 截面：价格/位置/量能/同行/市场条件的卖点筛选（W1 第一轮）。

数据：research/samples_tdx.jsonl（TDX 454 日、全 A 抽样；只读流式）。
目的：不是训练模型，而是检验“纯价格规则”在全 A 上是否值得进入下一轮。
输出：research/focus/fullA_1445_rule_screen.json / .md
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import mean

BASE = Path(__file__).resolve().parent.parent.parent
SAMPLES = BASE / "research" / "samples_tdx.jsonl"
OUT = BASE / "research" / "focus"

RULES = {
    "VWAP2": lambda f: f["vwapDev"] <= -2,
    "VWAP3": lambda f: f["vwapDev"] <= -3,
    "VWAP2_LOW": lambda f: f["vwapDev"] <= -2 and f["dayPos"] <= 0.2,
    "VWAP2_VOL": lambda f: f["vwapDev"] <= -2 and f["volRatio"] >= 1.5,
    "VWAP2_PEER": lambda f: f["vwapDev"] <= -2 and f["relPeer"] <= -1,
    "VWAP2_WEAK": lambda f: f["vwapDev"] <= -2 and f["mktRet"] < 0,
    "VWAP2_LOW_PEER": lambda f: f["vwapDev"] <= -2 and f["dayPos"] <= 0.2 and f["relPeer"] <= -1,
    "VWAP2_LOW_WEAK": lambda f: f["vwapDev"] <= -2 and f["dayPos"] <= 0.2 and f["mktRet"] < 0,
    "VWAP2_VOL_PEER": lambda f: f["vwapDev"] <= -2 and f["volRatio"] >= 1.5 and f["relPeer"] <= -1,
    "DAYLOW": lambda f: f["dayPos"] <= 0.1,
}


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return (round((c - h) * 100, 1), round((c + h) * 100, 1))


def blank():
    return {"n": 0, "openSum": 0.0, "openDown": 0, "closeDown": 0, "exitSum": 0.0, "exitDown": 0}


def add(acc, s):
    acc["n"] += 1
    no = float(s.get("nextOpenRet") or 0)
    ex = float(s.get("exitRet") or 0)
    acc["openSum"] += no
    acc["openDown"] += 1 if no < 0 else 0
    acc["closeDown"] += 1 if int(s.get("winClose") or 0) == 0 else 0
    acc["exitSum"] += ex
    acc["exitDown"] += 1 if ex < 0 else 0


def finalize(acc):
    n = acc["n"]
    if not n:
        return {"n": 0}
    avg_open = acc["openSum"] / n
    avg_exit = acc["exitSum"] / n
    od = acc["openDown"]
    cd = acc["closeDown"]
    ed = acc["exitDown"]
    return {
        "n": n,
        "avgNextOpen": round(avg_open, 3),
        "openDownPct": round(od / n * 100, 2),
        "openDownCI": wilson(od, n),
        "closeDownPct": round(cd / n * 100, 2),
        "closeDownCI": wilson(cd, n),
        "avgExitRet": round(avg_exit, 3),
        "exitDownPct": round(ed / n * 100, 2),
        "sellNetOpen": round(-avg_open - 0.25, 3),
        "sellNetExit": round(-avg_exit - 0.25, 3),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", default=str(SAMPLES))
    ap.add_argument("--cut", default="14:45:00")
    ap.add_argument("--out", default=str(OUT / "fullA_1445_rule_screen"))
    args = ap.parse_args()
    path = Path(args.samples)
    base = blank()
    accs = {k: blank() for k in RULES}
    total = 0
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                s = json.loads(line)
            except Exception:
                continue
            if s.get("cut") != args.cut:
                continue
            total += 1
            add(base, s)
            fts = s.get("f") or {}
            for name, fn in RULES.items():
                try:
                    if fn(fts):
                        add(accs[name], s)
                except Exception:
                    pass
    out = {"total_raw": total, "cut": args.cut, "baseline": finalize(base),
           "rules": {k: finalize(v) for k, v in accs.items()}}
    outp = Path(args.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 全 A 14:45 卖点条件筛选（W1 第一轮）",
        "",
        f"样本：`{path.name}`，cut=`{args.cut}`；总样本 {total:,}。",
        "口径：卖点提示在 14:45 收盘价；次日开盘/收盘结果。`openDown`=次日开盘低于提示价；`closeDown`=次日收盘低于提示价；`sellNetOpen`=`-均次日开盘收益-0.25%`。",
        "该筛选只检验条件是否值得进入下一轮，不是上线 gate，也不是模型结果。",
        "",
        "| 规则 | n | 次日开盘下跌% (Wilson) | 次日收盘下跌% (Wilson) | 均次日开盘 | 均 exitRet | 卖出净收益(开盘,扣0.25) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in ([("ALL", out["baseline"])] + list(out["rules"].items())):
        if not v.get("n"):
            lines.append(f"| {k} | 0 | - | - | - | - | - |")
            continue
        lines.append(
            f"| {k} | {v['n']:,} | {v['openDownPct']}% ({v['openDownCI'][0]}–{v['openDownCI'][1]}) | "
            f"{v['closeDownPct']}% ({v['closeDownCI'][0]}–{v['closeDownCI'][1]}) | {v['avgNextOpen']}% | "
            f"{v['avgExitRet']}% | {v['sellNetOpen']}% |"
        )
    outp.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print("\nWROTE", outp.with_suffix(".md"))


if __name__ == "__main__":
    main()
