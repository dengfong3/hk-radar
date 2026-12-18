"""Tonghuashun financial-api connectivity probe.

Key is read from HITHINK_FINANCE_API_KEY or the local key file; never print/write it.
Usage: python scripts/ml/hithink_probe.py
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://fuyao.aicubes.cn"
DEFAULT_KEY_FILE = r"D:\Users\11341\Desktop\同花顺key.txt"


def read_key():
    key = os.environ.get("HITHINK_FINANCE_API_KEY", "").strip()
    if key:
        return key
    path = os.environ.get("HITHINK_KEY_FILE", DEFAULT_KEY_FILE)
    try:
        raw = open(path, "rb").read()
    except OSError:
        return ""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gbk", "ignore")
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if ":" in s or "：" in s:
            v = re.split(r"[:：]", s, maxsplit=1)[1].strip().strip("\"'")
        else:
            v = s.strip("\"'")
        if v:
            key = v
    return key


def fetch(key, path, params=None, timeout=20):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={
            "X-api-key": key,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json",
        },
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode("utf-8", "ignore")
            try:
                obj = json.loads(body)
            except Exception:
                obj = None
            return {
                "path": path,
                "http": r.status,
                "seconds": round(time.time() - t0, 2),
                "code": obj.get("code") if isinstance(obj, dict) else None,
                "message": obj.get("message") if isinstance(obj, dict) else body[:160],
                "ok": bool(isinstance(obj, dict) and obj.get("code") == 0),
            }
    except Exception as e:
        body = ""
        if hasattr(e, "read"):
            try:
                body = e.read().decode("utf-8", "ignore")[:160]
            except Exception:
                pass
        return {
            "path": path,
            "http": getattr(e, "code", None),
            "seconds": round(time.time() - t0, 2),
            "code": None,
            "message": (str(e) + " " + body).replace(key, "***")[:240],
            "ok": False,
        }


def main():
    key = read_key()
    if not key:
        print(json.dumps({"ok": False, "error": "HITHINK_FINANCE_API_KEY not set and local key file unreadable"}, ensure_ascii=False))
        return 2
    print("key: loaded len=%d (not printed)" % len(key))
    tests = [
        ("/api/a-share/prices/snapshot", {"thscodes": "300308.SZ,300620.SZ"}),
        ("/api/a-share/calendar/trading-days", {"start": "2026-12-01", "end": "2026-12-31"}),
        ("/api/meta/tickers/search", {"keyword": "中际旭创"}),
    ]
    rows = []
    for path, params in tests:
        row = fetch(key, path, params)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
    ok = any(r["ok"] for r in rows)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       "research", "ext_data", "hithink_status.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": ok, "tests": rows}, f, ensure_ascii=False, indent=2)
    print("saved", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
