#!/usr/bin/env python3
"""W1: full-A 5m rule replay on a deterministic sample.

Purpose: 454-day daily-level cross-check already showed MA30/prior-low have no
sell edge. This adds an intraday (5m) sample across the full A-share universe,
using the same rule definitions and forward-return windows as the 300308 D2
replay. It is a sample, not a replacement for all 5,581 names.
"""
from __future__ import annotations

import json
import math
import random
import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from replay_focus_rules import RULES, evaluate_one, baseline, STOCKS, load_index

BASE = Path(__file__).resolve().parent.parent.parent
TDX = BASE / "research" / "data_tdx"
OUT = BASE / "research" / "focus" / "w1_full_a_5m_sample.json"
SAMPLE_N = 80
SEED = 20261217


def wilson(k, n, z=1.96):
    if not n:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return [round((c - h) * 100, 1), round((c + h) * 100, 1)]


def one(path: str):
    p = Path(path)
    d = json.loads(p.read_text(encoding="utf-8"))
    bars = d["bars5"]
    daily = d["daily"]
    if len(daily) < 100 or len(bars) < 1000:
        return None
    by_day = {}
    for i, b in enumerate(bars):
        by_day.setdefault(b["day"][:10], []).append(i)
    if len(by_day) < 100:
        return None
    code = p.stem[-6:]
    name = ""
    try:
        res = evaluate_one(code, bars, daily, by_day)
        base = baseline(bars, by_day, daily)
    except Exception as e:
        return None
    return code, name, res, base, len(bars), len(by_day)


def main():
    global SAMPLE_N, OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=SAMPLE_N, help="sample size; 0 = all eligible files")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    SAMPLE_N = args.n
    OUT = Path(args.out)
    files = sorted(f for f in TDX.glob("*.json") if not f.name.startswith("IDX_") and "899" not in f.name[:8])
    # Keep only files with enough data by looking at size as a cheap prefilter.
    files = [f for f in files if f.stat().st_size > 500_000]
    rnd = random.Random(SEED)
    sample = files if SAMPLE_N <= 0 else rnd.sample(files, min(SAMPLE_N, len(files)))
    print(f"files={len(files)} sample={len(sample)} seed={SEED}", flush=True)
    t0 = time.time()
    agg = {k: {"n": 0, "hit": 0, "false": 0, "s15": 0.0, "s30": 0.0, "sNext": 0.0, "nNext": 0, "maxRise": 0.0} for k in RULES}
    base = {"n": 0, "hit": 0, "false": 0, "s15": 0.0, "s30": 0.0}
    ok = 0
    with ProcessPoolExecutor(max_workers=4) as ex:
        for i, r in enumerate(ex.map(one, [str(f) for f in sample]), 1):
            if not r:
                continue
            ok += 1
            code, name, res, b, nb, nd = r
            for k in ("VWAP3", "VWAP2", "DD3", "VOLBREAK", "MA30", "PRIORLOW"):
                rr = res.get(k) or {}
                if not rr.get("n"):
                    continue
                a = agg[k]
                a["n"] += rr["n"]
                a["hit"] += rr.get("hit15", 0)
                a["false"] += rr.get("false30", 0)
                a["s15"] += (rr.get("avgR15") or 0) * rr["n"]
                a["s30"] += (rr.get("avgR30") or 0) * rr["n"]
                a["sNext"] += (rr.get("avgNextClose") or 0) * rr["n"]
                a["nNext"] += rr["n"]
                a["maxRise"] += ((rr.get("maxRise30") or {}).get("mean") or 0) * rr["n"]
            if b:
                base["n"] += b["n"]
                base["hit"] += round(b["hit15Pct"] / 100 * b["n"])
                base["false"] += round(b["false30Pct"] / 100 * b["n"])
                base["s15"] += b["avgR15"] * b["n"]
                base["s30"] += b["avgR30"] * b["n"]
            if i % 10 == 0:
                print(f"progress {i}/{len(sample)} elapsed={time.time()-t0:.0f}s", flush=True)
    out = {
        "method": ("all eligible full-A files" if SAMPLE_N <= 0 else f"deterministic sample of {SAMPLE_N} full-A files") + "; TDX 454d 5m; same rule definitions as 300308 D2; forward windows 15m/30m/next close; costs 0.25%",
        "sample_requested": len(sample), "sample_ok": ok, "seed": SEED,
        "baseline": {
            "n": base["n"],
            "hit15Pct": round(base["hit"] / base["n"] * 100, 2) if base["n"] else 0,
            "false30Pct": round(base["false"] / base["n"] * 100, 2) if base["n"] else 0,
            "avgR15": round(base["s15"] / base["n"], 3) if base["n"] else None,
            "avgR30": round(base["s30"] / base["n"], 3) if base["n"] else None,
        },
        "rules": {},
    }
    for k, a in agg.items():
        if not a["n"]:
            continue
        out["rules"][k] = {
            "n": a["n"],
            "hit15Pct": round(a["hit"] / a["n"] * 100, 2),
            "hit15CI": wilson(a["hit"], a["n"]),
            "false30Pct": round(a["false"] / a["n"] * 100, 2) if a["n"] else 0,
            "avgR15": round(a["s15"] / a["n"], 3),
            "avgR30": round(a["s30"] / a["n"], 3),
            "avgNextClose": round(a["sNext"] / a["nNext"], 3) if a["nNext"] else None,
            "net30": round(-a["s30"] / a["n"] - 0.25, 3),
            "maxRise30": round(a["maxRise"] / a["n"], 3),
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print("JSON:", OUT)


if __name__ == "__main__":
    main()
