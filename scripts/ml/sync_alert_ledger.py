#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sync the newest PWA alert-outcome ledger export from Downloads.

The PWA exports `hk-radar-alert-ledger-*.json` from the 弹窗结果台账 card.
This script copies the newest valid export into
research/forward_data/alert_ledger/ledger.json so focus_review can include
actual popup outcomes without opening the browser profile.
"""
import argparse
import glob
import io
import json
import os
import shutil
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(BASE, "research", "forward_data", "alert_ledger")
OUT_FILE = os.path.join(OUT_DIR, "ledger.json")


def default_downloads():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        v, _ = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")
        return os.path.expandvars(v)
    except Exception:
        return os.path.join(os.path.expanduser("~"), "Downloads")


def find_newest(downloads):
    pats = [os.path.join(downloads, "hk-radar-alert-ledger-*.json")]
    cands = []
    for p in pats:
        cands.extend(glob.glob(p))
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    for p in cands:
        try:
            with io.open(p, encoding="utf-8-sig") as f:
                obj = json.load(f)
            if obj.get("kind") != "alert-outcome-ledger" or not isinstance(obj.get("entries"), list):
                print("skip invalid:", p)
                continue
            return p, obj
        except Exception as e:
            print("skip unreadable:", p, e)
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--downloads", default=default_downloads())
    ap.add_argument("--out", default=OUT_FILE)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    src, obj = find_newest(a.downloads)
    if not src:
        print("no alert ledger export in", a.downloads)
        return 2
    shutil.copyfile(src, a.out)
    meta = {
        "source": src,
        "exportedAt": obj.get("exportedAt"),
        "count": obj.get("count", len(obj.get("entries") or [])),
        "syncedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "out": a.out,
    }
    with io.open(os.path.join(os.path.dirname(a.out), "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("synced", src, "->", a.out, "entries", meta["count"], "exportedAt", meta["exportedAt"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
