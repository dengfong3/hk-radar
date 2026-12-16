"""Parse Tongdaxin (通达信) 5-minute .lc5 files and report coverage.

TDX .lc5 record = 32 bytes: <HHfffffII>:
  uint16 date = (year-2004)*2048 + month*100 + day
  uint16 minute = hour*60+minute
  float32 open/high/low/close; float32 amount (yuan); uint32 volume (shares); uint32 reserved

Usage:
  python scripts/ml/parse_tdx_lc5.py [--root D:\\new_tdx] [--start 20250207] [--end 20261216] [--meta research/tdx_5m_meta.json]

This is a coverage/quality check only; full A-share extraction for M1 is a separate step.
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import os
import struct
import time
from datetime import datetime

REC = struct.Struct("<HHfffffII")
A_PREFIXES = {
    "sh": ("600", "601", "603", "605", "688", "689"),
    "sz": ("000", "001", "002", "003", "300", "301"),
    "bj": ("920", "8", "4"),
}
BARS_PER_DAY = 48


def decode_date(d: int) -> str:
    y = 2004 + (d >> 11)
    rem = d & 0x7FF
    m = rem // 100
    day = rem % 100
    if not (1 <= m <= 12 and 1 <= day <= 31):
        return ""
    return f"{y:04d}{m:02d}{day:02d}"


def decode_minute(t: int) -> str:
    return f"{t // 60:02d}:{t % 60:02d}"


def parse_file(path: str, start: str, end: str):
    b = open(path, "rb").read()
    n = len(b) // REC.size
    rows = []
    for i in range(n):
        d, t, o, h, l, c, amt, vol, _ = REC.unpack_from(b, i * REC.size)
        ds = decode_date(d)
        if not ds or ds < start or ds > end:
            continue
        ts = decode_minute(t)
        if not ts:
            continue
        rows.append((ds, ts, o, h, l, c, amt, vol))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"D:\new_tdx")
    ap.add_argument("--start", default="20250207")
    ap.add_argument("--end", default="20261216")
    ap.add_argument("--meta", default=r"research\tdx_5m_meta.json")
    args = ap.parse_args()

    root = args.root
    t0 = time.time()
    files = []
    for mkt in ("sh", "sz", "bj"):
        pat = os.path.join(root, "vipdoc", mkt, "fzline", "*.lc5")
        for p in glob.glob(pat):
            base = os.path.basename(p).lower()
            code = base[:2]
            if code != mkt:
                continue
            if not base[2:].startswith(A_PREFIXES[mkt]):
                continue
            # 北证 899xxx 是指数（899050 北证50、899601 北证50备选等），不是个股
            if mkt == "bj" and base[2:].startswith("899"):
                continue
            files.append((mkt, base[:-4], p))
    files.sort()

    stocks = []
    all_dates = set()
    total_rows = 0
    bad_dates = 0
    missing_bars = 0
    new_files = 0
    for mkt, code, p in files:
        rows = parse_file(p, args.start, args.end)
        if not rows:
            continue
        dates = sorted(set(r[0] for r in rows))
        all_dates.update(dates)
        total_rows += len(rows)
        day_counts = {}
        for r in rows:
            day_counts[r[0]] = day_counts.get(r[0], 0) + 1
        miss = sum(BARS_PER_DAY - c for c in day_counts.values() if c < BARS_PER_DAY)
        missing_bars += max(0, miss)
        # detect invalid date-like values in raw file (should be none)
        if len(rows) < 100:
            new_files += 1
        stocks.append({
            "code": code, "market": mkt, "file": p, "bars": len(rows),
            "first": rows[0][0] + " " + rows[0][1], "last": rows[-1][0] + " " + rows[-1][1],
            "days": len(dates), "missing_bars": miss,
        })

    all_dates = sorted(all_dates)
    per_market = {}
    for mkt in ("sh", "sz", "bj"):
        ss = [s for s in stocks if s["market"] == mkt]
        per_market[mkt] = {"files": len(ss), "bars": sum(s["bars"] for s in ss)}
    meta = {
        "source": root,
        "scan_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "requested_range": [args.start, args.end],
        "a_share_files": len(files),
        "stocks_parsed": len(stocks),
        "bars": total_rows,
        "days": len(all_dates),
        "date_range": [all_dates[0] if all_dates else None, all_dates[-1] if all_dates else None],
        "per_market": per_market,
        "missing_bars_vs_48": missing_bars,
        "short_files_lt100_bars": new_files,
        "elapsed_sec": round(time.time() - t0, 1),
        "note": "lc5 records 32B; amount=yuan, volume=shares; 48 bars/day expected (09:35-11:30, 13:05-15:00); suspensions/new listings cause fewer.",
        "stocks": stocks,
    }
    os.makedirs(os.path.dirname(args.meta), exist_ok=True)
    json.dump(meta, io.open(args.meta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k != "stocks"}, ensure_ascii=False, indent=2))
    # compact per-stock stats
    print("stocks", len(stocks), "bars", total_rows, "days", len(all_dates),
          "range", meta["date_range"], "elapsed", meta["elapsed_sec"], flush=True)


if __name__ == "__main__":
    main()
