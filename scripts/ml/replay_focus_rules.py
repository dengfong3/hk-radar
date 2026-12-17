#!/usr/bin/env python3
"""300308 基准股 / CPO 同类的 5 分钟卖点与风险规则回放（D2-D3）。

不是实盘信号：用 TDX 454 日 5 分钟 K 线，按“当日已发生”的 VWAP、日高回撤、
放量、MA30/昨低”重放规则；只做规则评估，不改 PWA 阈值。

口径：
- 信号在 5 分钟 bar 收盘确认；同一规则同一交易日只取第一次触发；
- 未来收益按全局 5 分钟 bar 序列计算 5/15/30 分钟、当日收盘、次日开盘/收盘；
- 卖出/风险提示：未来下跌为“有效”，未来上涨为“误报/追悔”；
- 成本按 0.25% 双边粗略扣除；VWAP 用 5 分钟 close×volume 估算，非逐笔。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

BASE = Path(__file__).resolve().parent.parent.parent
RESEARCH = BASE / "research"
TDX = RESEARCH / "data_tdx"
OUT_DIR = RESEARCH / "focus"

STOCKS = {
    "300308": ("中际旭创", "szsz300308.json"),
    "300620": ("光库科技", "szsz300620.json"),
    "300502": ("新易盛", "szsz300502.json"),
    "300394": ("天孚通信", "szsz300394.json"),
    "600183": ("生益科技", "shsh600183.json"),
    "000988": ("华工科技", "szsz000988.json"),
}

RULES = {
    "VWAP3": "跌破 VWAP 3%（强风险）",
    "VWAP2": "跌破 VWAP 2%（风险预警）",
    "DD3": "日高回撤≥3% 且低于 VWAP 1.2%",
    "VOLBREAK": "5m 量≥前3根1.5倍、收跌且低于 VWAP",
    "MA30": "跌破日线 MA30 的 0.3%",
    "PRIORLOW": "跌破昨日低点 0.3%",
}


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return (round((c - h) * 100, 1), round((c + h) * 100, 1))


def load_stock(code: str):
    name, fname = STOCKS[code]
    d = json.loads((TDX / fname).read_text(encoding="utf-8"))
    bars = d["bars5"]
    daily = d["daily"]
    # 以 date 聚合 bar 索引
    by_day: dict[str, list[int]] = {}
    for i, b in enumerate(bars):
        day = b["day"][:10]
        by_day.setdefault(day, []).append(i)
    return name, bars, daily, by_day


def load_index():
    d = json.loads((TDX / "IDX_sz399006.json").read_text(encoding="utf-8"))
    return d.get("daily") or []


def pct(a: float, b: float):
    if not a or not b:
        return None
    return (b / a - 1.0) * 100.0


def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0}
    return {
        "n": len(vals),
        "mean": round(mean(vals), 3),
        "median": round(median(vals), 3),
        "min": round(min(vals), 3),
        "max": round(max(vals), 3),
    }


def evaluate_one(code: str, bars: list[dict], daily: list[dict], by_day: dict[str, list[int]], all_rows: bool = False):
    # 日线索引：day -> (ma30, prev_low, prev_close, idx5, idx_ma20)
    idx = {r["day"]: r for r in load_index()}
    idx_days = sorted(idx)
    idx_pos = {d: i for i, d in enumerate(idx_days)}
    daily_by_day = {r["day"]: r for r in daily}
    days = sorted(by_day)
    out = {}
    for rule in RULES:
        rows = []
        for day in days:
            inds = by_day[day]
            if len(inds) < 6:
                continue
            drow = daily_by_day.get(day)
            if not drow:
                continue
            # 前 30 日 MA30（不含当日）；前一日低点
            pos = None
            try:
                pos = days.index(day)
            except ValueError:
                pass
            ma30 = None
            if pos is not None and pos >= 30:
                prev_closes = [daily_by_day[x]["close"] for x in days[pos - 30:pos]]
                ma30 = sum(prev_closes) / len(prev_closes)
            prev_low = daily_by_day[days[pos - 1]]["low"] if pos and pos >= 1 else None
            # 市场环境（用前一日已收盘的创业板指判断，避免未来函数）
            regime = "unknown"
            if pos is not None and pos >= 21 and day in idx_pos:
                ipos = idx_pos[day]
                if ipos >= 21:
                    ic = [idx[dn]["close"] for dn in idx_days[ipos - 20:ipos]]
                    ima20 = sum(ic) / len(ic)
                    iprev = idx[idx_days[ipos - 1]]["close"]
                    i5base = idx[idx_days[ipos - 6]]["close"]
                    ret5 = pct(i5base, iprev)
                    regime = "weak" if (iprev < ima20 or (ret5 is not None and ret5 < 0)) else "strong"
            first = None
            cum_amt = 0.0
            cum_vol = 0.0
            day_high = -1e18
            for j, gi in enumerate(inds):
                b = bars[gi]
                vol = float(b.get("volume") or 0)
                c = float(b["close"])
                h = float(b["high"])
                o = float(b["open"])
                if vol > 0:
                    cum_amt += c * vol
                    cum_vol += vol
                    day_high = max(day_high, h)
                if cum_vol <= 0 or j < 1:
                    continue
                vwap = cum_amt / cum_vol
                vwap_dev = pct(vwap, c)
                dd = pct(day_high, c) if day_high > 0 else None
                prev3 = [float(bars[x].get("volume") or 0) for x in inds[max(0, j - 3):j]]
                vr = (vol / (sum(prev3) / len(prev3))) if prev3 and sum(prev3) > 0 else None
                hit = False
                if rule == "VWAP3":
                    hit = vwap_dev is not None and vwap_dev <= -3.0
                elif rule == "VWAP2":
                    hit = vwap_dev is not None and vwap_dev <= -2.0
                elif rule == "DD3":
                    hit = dd is not None and vwap_dev is not None and dd <= -3.0 and vwap_dev <= -1.2
                elif rule == "VOLBREAK":
                    hit = (vr is not None and vr >= 1.5 and vwap_dev is not None and vwap_dev < 0
                           and (c < o or (j > 0 and c < float(bars[inds[j - 1]]["close"]))))
                elif rule == "MA30":
                    hit = ma30 is not None and c < ma30 * 0.997
                elif rule == "PRIORLOW":
                    hit = prev_low is not None and c < prev_low * 0.997
                if hit and first is None:
                    first = (gi, b, j, vwap, vwap_dev, dd, vr)
            if first is None:
                continue
            gi, b, j, vwap, vwap_dev, dd, vr = first
            alert = float(b["close"])

            def fwd(n):
                if gi + n >= len(bars):
                    return None
                return pct(alert, float(bars[gi + n]["close"]))

            def fwd_high(n):
                if gi + n >= len(bars):
                    return None
                return pct(alert, max(float(bars[k]["high"]) for k in range(gi + 1, gi + n + 1)))

            def fwd_low(n):
                if gi + n >= len(bars):
                    return None
                return pct(alert, min(float(bars[k]["low"]) for k in range(gi + 1, gi + n + 1)))

            day_last = inds[-1]
            close = pct(alert, float(bars[day_last]["close"]))
            next_open = next_close = None
            if pos is not None and pos + 1 < len(days):
                ninds = by_day[days[pos + 1]]
                if ninds:
                    next_open = pct(alert, float(bars[ninds[0]]["open"]))
                    next_close = pct(alert, float(bars[ninds[-1]]["close"]))
            r5, r15, r30 = fwd(1), fwd(3), fwd(6)
            hi30, lo30 = fwd_high(6), fwd_low(6)
            rows.append({
                "date": day, "time": b["day"][11:16], "price": round(alert, 2),
                "vwapDev": round(vwap_dev, 2) if vwap_dev is not None else None,
                "dd": round(dd, 2) if dd is not None else None,
                "volRatio": round(vr, 2) if vr is not None else None,
                "regime": regime,
                "r5": r5, "r15": r15, "r30": r30,
                "rClose": close, "rNextOpen": next_open, "rNextClose": next_close,
                "maxRise30": hi30, "maxFall30": lo30,
            })

        if not rows:
            out[rule] = {"n": 0, "label": RULES[rule]}
            continue
        r15 = [r["r15"] for r in rows]
        r30 = [r["r30"] for r in rows]
        rnext = [r["rNextClose"] for r in rows]
        rclose = [r["rClose"] for r in rows]
        hit15 = sum(1 for r in rows if r["r15"] is not None and r["r15"] <= -0.5)
        false30 = sum(1 for r in rows if r["r30"] is not None and r["r30"] >= 1.0)
        hit_ci = wilson(hit15, len(rows))
        out[rule] = {
            "label": RULES[rule],
            "n": len(rows),
            "hit15": hit15, "hit15Pct": round(hit15 / len(rows) * 100, 1) if rows else 0,
            "hit15CI": hit_ci,
            "false30": false30, "false30Pct": round(false30 / len(rows) * 100, 1) if rows else 0,
            "r15": stats(r15), "r30": stats(r30), "rClose": stats(rclose),
            "rNextOpen": stats([r["rNextOpen"] for r in rows]),
            "rNextClose": stats(rnext),
            "maxRise30": stats([r["maxRise30"] for r in rows]),
            "maxFall30": stats([r["maxFall30"] for r in rows]),
            "avgR15": round(mean([x for x in r15 if x is not None]), 3) if r15 else None,
            "avgR30": round(mean([x for x in r30 if x is not None]), 3) if r30 else None,
            "avgNextClose": round(mean([x for x in rnext if x is not None]), 3) if rnext else None,
            "netBenefit30": round(-mean([x for x in r30 if x is not None]) - 0.25, 3) if r30 else None,
            "netNextClose": round(-mean([x for x in rnext if x is not None]) - 0.25, 3) if rnext else None,
            "examples": rows[:5],
            "byRegime": {
                rg: {
                    "n": len([r for r in rows if r["regime"] == rg]),
                    "hit15Pct": round(
                        sum(1 for r in rows if r["regime"] == rg and r["r15"] is not None and r["r15"] <= -0.5)
                        / max(1, len([r for r in rows if r["regime"] == rg])) * 100, 1),
                    "avgR15": round(mean([r["r15"] for r in rows if r["regime"] == rg and r["r15"] is not None]), 3)
                    if any(r["regime"] == rg and r["r15"] is not None for r in rows) else None,
                    "avgR30": round(mean([r["r30"] for r in rows if r["regime"] == rg and r["r30"] is not None]), 3)
                    if any(r["regime"] == rg and r["r30"] is not None for r in rows) else None,
                    "avgNextClose": round(mean([r["rNextClose"] for r in rows if r["regime"] == rg and r["rNextClose"] is not None]), 3)
                    if any(r["regime"] == rg and r["rNextClose"] is not None for r in rows) else None,
                }
                for rg in ("weak", "strong")
            },
        }
        if all_rows:
            out[rule]["allRows"] = rows
    return out


def baseline(bars, by_day, daily):
    """同日所有 5 分钟 bar 的无条件结果（同口径，仅作参照）。"""
    days = sorted(by_day)
    rows = []
    for day in days:
        inds = by_day[day]
        if len(inds) < 7:
            continue
        for j, gi in enumerate(inds[:-6]):
            alert = float(bars[gi]["close"])
            r15 = pct(alert, float(bars[gi + 3]["close"]))
            r30 = pct(alert, float(bars[gi + 6]["close"]))
            rows.append((r15, r30))
    if not rows:
        return {}
    r15 = [x[0] for x in rows]
    r30 = [x[1] for x in rows]
    hit = sum(1 for x in r15 if x <= -0.5)
    false = sum(1 for x in r30 if x >= 1.0)
    return {
        "n": len(rows), "hit15Pct": round(hit / len(rows) * 100, 1),
        "false30Pct": round(false / len(rows) * 100, 1),
        "avgR15": round(mean(r15), 3), "avgR30": round(mean(r30), 3),
    }


def fmt_table(results: dict, base: dict):
    lines = [
        "| 规则 | n | 15m有效% (Wilson) | 30m误报% | 均15m | 均30m | 均次日收盘 | 均最大反弹30m | 30m净收益(扣0.25) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k in ["VWAP3", "VWAP2", "DD3", "VOLBREAK", "MA30", "PRIORLOW"]:
        r = results.get(k) or {}
        if not r.get("n"):
            lines.append(f"| {k} | 0 | - | - | - | - | - | - | - |")
            continue
        ci = r["hit15CI"]
        lines.append(
            f"| {k} | {r['n']} | {r['hit15Pct']}% ({ci[0]}–{ci[1]}%) | {r['false30Pct']}% | "
            f"{r['avgR15']} | {r['avgR30']} | {r['avgNextClose']} | {r['maxRise30'].get('mean')} | {r['netBenefit30']} |"
        )
    if base:
        lines.append("| 无条件基准 | {n} | {hit}% | {false}% | {r15} | {r30} | - | - | {net} |".format(
            n=base["n"], hit=base["hit15Pct"], false=base["false30Pct"],
            r15=base["avgR15"], r30=base["avgR30"],
            net=round(-base["avgR30"] - 0.25, 3)))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="300308")
    ap.add_argument("--out", default="")
    ap.add_argument("--all-rows", action="store_true", help="include all trigger rows for downstream flow/sector joins")
    args = ap.parse_args()
    codes = [c.strip().zfill(6) for c in args.codes.split(",") if c.strip()]
    all_res = {}
    for code in codes:
        name, bars, daily, by_day = load_stock(code)
        res = evaluate_one(code, bars, daily, by_day, all_rows=args.all_rows)
        base = baseline(bars, by_day, daily)
        all_res[code] = {"name": name, "bars": len(bars), "days": len(by_day), "rules": res, "baseline": base}
        print(f"\n## {code} {name} ({len(by_day)} days, {len(bars)} bars)\n")
        print(fmt_table(res, base))
    if args.out:
        out = Path(args.out)
    elif len(codes) == 1:
        out = OUT_DIR / "300308" / "rule_replay.json"
    else:
        out = OUT_DIR / "peers" / "rule_replay_peers.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(all_res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nJSON:", out)


if __name__ == "__main__":
    main()
