#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M1 feature-parity harness (first cut).

Verifies the two feature blocks that can be recomputed from the frozen
research files without re-running the Node sample builder:

  1. idxRet: training = sz399006 first 5-min bar open -> cut close
             (research/build_samples.mjs:187);
             front-end now uses the same definition in fetchMarketCtx().
  2. the 12 daily features used by mlDailyFeats() / samples_v2 `d*` keys.
  3. tod: clamp(cut_minutes - 570, 0, 330).

It is a maintenance check, not a performance claim.  Intraday 37 features
are covered by the builder formulas and the PWA static tests; a full
per-feature replay is the next M1 step.
"""
import argparse
import glob
import io
import json
import math
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_SAMPLES = os.path.join(BASE, "research", "samples_v2.json")
DEFAULT_DATA = os.path.join(BASE, "research", "data")
DEFAULT_OUT = os.path.join(BASE, "research", "ml_v5", "parity_result.json")
CUTS = ["10:30:00", "11:20:00", "13:30:00", "14:45:00"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def load_index(data_dir):
    j = json.load(io.open(os.path.join(data_dir, "IDX_sz399006.json"), encoding="utf-8"))
    by_day = {}
    for b in j.get("bars5", []):
        by_day.setdefault(b["day"][:10], []).append(b)
    for k in by_day:
        by_day[k].sort(key=lambda x: x["day"])
    return by_day


def daily_feats(bars):
    c = [float(b["close"]) for b in bars]
    h = [float(b["high"]) for b in bars]
    l = [float(b["low"]) for b in bars]
    v = [float(b["volume"]) for b in bars]
    n = len(c)

    def ma(p):
        k = min(p, n)
        return sum(c[n - k:]) / k

    def ret_d(p):
        return (c[-1] / c[-1 - p] - 1) * 100 if n > p else 0.0

    def ema(x, p):
        k = 2.0 / (p + 1)
        o = [x[0]]
        for i in range(1, len(x)):
            o.append(x[i] * k + o[-1] * (1 - k))
        return o

    gain = loss = 0.0
    for i in range(n - 14, n):
        dd = c[i] - c[i - 1]
        if dd >= 0:
            gain += dd
        else:
            loss -= dd
    rsi = 100.0 if loss == 0 else 100.0 - 100.0 / (1.0 + gain / loss)
    e12 = ema(c, 12)
    e26 = ema(c, 26)
    dif = [e12[i] - e26[i] for i in range(n)]
    dea = ema(dif, 9)
    hist = [(dif[i] - dea[i]) * 2 for i in range(n)]
    macd = hist[-1] / c[-1] * 100
    tr = 0.0
    for t in range(n - 14, n):
        tr += max(h[t] - l[t], abs(h[t] - c[t - 1]), abs(l[t] - c[t - 1]))
    atr = (tr / 14.0) / c[-1] * 100
    hh = max(h[n - 60:])
    ll = min(l[n - 60:])
    pos = (c[-1] - ll) / (hh - ll) if hh > ll else 0.5
    avg = sum(v[n - 21:n - 1]) / 20.0
    volr = v[-1] / avg if avg > 0 else 1.0
    return [ret_d(1), ret_d(5), ret_d(20), (c[-1] / ma(5) - 1) * 100,
            (c[-1] / ma(10) - 1) * 100, (c[-1] / ma(20) - 1) * 100,
            (c[-1] / ma(60) - 1) * 100, rsi, macd, atr, pos, volr]


DAILY_KEYS = ["dRet1", "dRet5", "dRet20", "dMa5", "dMa10", "dMa20", "dMa60",
              "dRsi", "dMacd", "dAtr", "dPos60", "dVolRatio"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", default=DEFAULT_SAMPLES)
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--daily-sample", type=int, default=400)
    ap.add_argument("--tol", type=float, default=1e-6)
    args = ap.parse_args()

    samples = json.load(io.open(args.samples, encoding="utf-8"))["samples"]
    idx = load_index(args.data)

    # 1) idxRet
    idx_n = idx_miss = 0
    idx_max = 0.0
    idx_bad = []
    for s in samples:
        day = s["date"]
        cut = s["cut"]
        b = [x for x in idx.get(day, []) if x["day"][11:19] <= cut]
        if len(b) < 7:
            idx_miss += 1
            continue
        v = (float(b[-1]["close"]) / float(b[0]["open"]) - 1.0) * 100.0
        d = abs(v - float(s["f"]["idxRet"]))
        idx_max = max(idx_max, d)
        idx_n += 1
        if d > args.tol and len(idx_bad) < 5:
            idx_bad.append({"date": day, "cut": cut, "recomputed": v, "stored": s["f"]["idxRet"]})

    # 2) daily features (evenly sampled, deterministic)
    step = max(1, len(samples) // max(1, args.daily_sample))
    pick = samples[::step]
    cache = {}
    d_n = d_skip = 0
    d_max = 0.0
    d_bad = []

    def bars_for(code):
        if code not in cache:
            hits = [h for h in glob.glob(os.path.join(args.data, "*" + str(code).zfill(6) + ".json"))
                    if not os.path.basename(h).startswith("IDX_")]
            hits.sort()
            cache[code] = json.load(io.open(hits[0], encoding="utf-8"))["daily"] if hits else None
        return cache[code]

    for s in pick:
        daily = bars_for(str(s["code"]).zfill(6))
        if not daily:
            d_skip += 1
            continue
        bars = [b for b in daily if b["day"] < s["date"]]
        if len(bars) < 70:
            d_skip += 1
            continue
        rec = daily_feats(bars)
        for k, v in zip(DAILY_KEYS, rec):
            if k not in s["f"]:
                continue
            d = abs(v - float(s["f"][k]))
            d_max = max(d_max, d)
            if d > 1e-5 and len(d_bad) < 5:
                d_bad.append({"code": s["code"], "date": s["date"], "key": k,
                              "recomputed": v, "stored": s["f"][k]})
        d_n += 1

    # 3) tod
    tod_n = 0
    tod_max = 0
    for s in samples:
        hh, mm, ss = [int(x) for x in s["cut"].split(":")]
        tod = clamp(hh * 60 + mm - 570, 0, 330)
        tod_max = max(tod_max, abs(tod - float(s["f"].get("tod", 0))))
        tod_n += 1

    out = {
        "scope": "M1 first cut: idxRet + 12 daily features + tod; 37 intraday features next",
        "samples": len(samples),
        "tol": args.tol,
        "idxRet": {"checked": idx_n, "uncovered_before_bars5": idx_miss,
                   "max_abs_diff": idx_max, "bad": idx_bad},
        "daily": {"checked_samples": d_n, "skipped": d_skip,
                  "features": DAILY_KEYS, "max_abs_diff": d_max, "bad": d_bad},
        "tod": {"checked": tod_n, "max_abs_diff": tod_max},
        "ok": (idx_max <= args.tol and d_max <= 1e-5 and tod_max == 0
               and not idx_bad and not d_bad),
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(out, io.open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
