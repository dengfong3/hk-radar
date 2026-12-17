#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sync the newest PWA alert-outcome ledger.

Preferred source: the PWA export `hk-radar-alert-ledger-*.json` in Downloads.
Fallback: read `alertLedger` from a copied Edge profile in a temporary
headless Edge; this avoids requiring a manual export when the user has not
clicked the export button. The browser profile is never modified.
"""
import argparse
import base64
import datetime
import glob
import io
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlparse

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


def edge_profile():
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "User Data")


def _http_json(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=5) as r:
        return json.loads(r.read().decode())


def _ws_connect(url):
    u = urlparse(url)
    s = socket.create_connection((u.hostname, u.port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = ("GET %s%s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nOrigin: http://127.0.0.1\r\n\r\n"
           % (u.path, ("?" + u.query) if u.query else "", u.hostname, u.port, key))
    s.sendall(req.encode())
    data = b""
    while b"\r\n\r\n" not in data:
        data += s.recv(4096)
    if b"101" not in data.split(b"\r\n", 1)[0]:
        raise RuntimeError(data[:200])
    return s


def _send_text(s, text):
    p = text.encode()
    mask = os.urandom(4)
    n = len(p)
    h = bytearray([0x81])
    if n < 126:
        h.append(0x80 | n)
    elif n < 65536:
        h.append(0x80 | 126)
        h += struct.pack(">H", n)
    else:
        h.append(0x80 | 127)
        h += struct.pack(">Q", n)
    h += mask
    s.sendall(bytes(h) + bytes(b ^ mask[i % 4] for i, b in enumerate(p)))


def _recv_text(s):
    b = s.recv(2)
    if len(b) < 2:
        raise EOFError
    b1, b2 = b
    op = b1 & 0xf
    n = b2 & 0x7f
    masked = b2 >> 7
    if n == 126:
        n = struct.unpack(">H", s.recv(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", s.recv(8))[0]
    mask = s.recv(4) if masked else b""
    d = b""
    while len(d) < n:
        c = s.recv(n - len(d))
        if not c:
            raise EOFError
        d += c
    if masked:
        d = bytes(b ^ mask[i % 4] for i, b in enumerate(d))
    if op == 8:
        raise EOFError
    if op == 9:
        return None
    return d.decode("utf-8", "replace")


def _rpc(s, i, method, params=None):
    _send_text(s, json.dumps({"id": i, "method": method, "params": params or {}}))
    while True:
        t = _recv_text(s)
        if not t:
            continue
        o = json.loads(t)
        if o.get("id") == i:
            return o


def read_edge_state():
    """Return the PWA state dict from a copied Edge profile, or None."""
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if not os.path.exists(edge):
        edge = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
    src = edge_profile()
    if not os.path.exists(os.path.join(src, "Default", "Local Storage", "leveldb")):
        print("edge localStorage not found:", src)
        return None
    tmp = tempfile.mkdtemp(prefix="hkradar_edge_")
    proc = None
    port = 9231
    try:
        dst = os.path.join(tmp, "Default", "Local Storage", "leveldb")
        os.makedirs(dst, exist_ok=True)
        srcls = os.path.join(src, "Default", "Local Storage", "leveldb")
        for fn in os.listdir(srcls):
            try:
                shutil.copy2(os.path.join(srcls, fn), os.path.join(dst, fn))
            except Exception:
                pass
        try:
            shutil.copy2(os.path.join(src, "Local State"), os.path.join(tmp, "Local State"))
        except Exception:
            pass
        proc = subprocess.Popen([edge, "--headless=new", "--disable-gpu", "--no-first-run",
                                 "--no-default-browser-check", "--remote-allow-origins=*",
                                 "--user-data-dir=" + tmp, "--remote-debugging-port=%d" % port,
                                 "https://dengfong3.github.io/hk-radar/"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page = None
        for _ in range(30):
            time.sleep(0.5)
            try:
                ts = _http_json(port, "/json")
                page = next((t for t in ts if t.get("type") == "page" and "dengfong3.github.io" in t.get("url", "")), None)
                if page:
                    break
            except Exception:
                pass
        if not page:
            print("edge headless: no PWA page")
            return None
        ws = _ws_connect(page["webSocketDebuggerUrl"])
        _rpc(ws, 1, "Runtime.enable")
        time.sleep(6)
        r = _rpc(ws, 2, "Runtime.evaluate", {
            "expression": "localStorage.getItem('hk-radar-pwa-v1') || ''",
            "returnByValue": True, "awaitPromise": True})
        raw = r.get("result", {}).get("result", {}).get("value", "")
        if not raw:
            print("edge headless: empty localStorage")
            return None
        st = json.loads(raw)
        if not isinstance(st, dict) or "code" not in st or "watch" not in st:
            print("edge headless: unexpected state shape")
            return None
        return st
    except Exception as e:
        print("edge headless failed:", e)
        return None
    finally:
        if proc is not None:
            try:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
            except Exception:
                pass
        time.sleep(1)
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--downloads", default=default_downloads())
    ap.add_argument("--out", default=OUT_FILE)
    ap.add_argument("--no-edge", action="store_true", help="不读取 Edge LocalStorage 兜底")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    src, obj = find_newest(a.downloads)
    if src:
        shutil.copyfile(src, a.out)
        meta = {
            "source": src,
            "exportedAt": obj.get("exportedAt"),
            "count": obj.get("count", len(obj.get("entries") or [])),
            "syncedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "out": a.out,
        }
    else:
        print("no alert ledger export in", a.downloads)
        if a.no_edge:
            return 2
        st = read_edge_state()
        if st is None:
            return 2
        entries = st.get("alertLedger") if isinstance(st.get("alertLedger"), list) else []
        obj = {
            "app": "hk-radar", "kind": "alert-outcome-ledger", "version": "edge-localstorage",
            "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "count": len(entries),
            "note": "自动读取 Edge LocalStorage 的 alertLedger；不是 PWA 手工导出文件。",
            "entries": entries,
        }
        with io.open(a.out, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        meta = {
            "source": "edge-localstorage",
            "exportedAt": obj["exportedAt"],
            "count": len(entries),
            "syncedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "out": a.out,
        }
    with io.open(os.path.join(os.path.dirname(a.out), "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("synced", meta["source"], "->", a.out, "entries", meta["count"], "exportedAt", meta["exportedAt"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
