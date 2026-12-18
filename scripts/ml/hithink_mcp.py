"""Minimal Tonghuashun (Hithink) MCP client.

REST on fuyao.aicubes.cn returned HTTP 504 from this machine on 2026-12-18,
while the MCP route works.  This client only uses the public MCP endpoint and
reads the API key from HITHINK_API_KEY or the local key file; it never prints
the key.

Usage:
  python scripts/ml/hithink_mcp.py --list-tools
  python scripts/ml/hithink_mcp.py --snapshot 300308.SZ,300620.SZ
  python scripts/ml/hithink_mcp.py --tool get_a_share_prices_historical --args '{"thscode":"300308.SZ","start":...,"end":...}'
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = "https://fuyao.aicubes.cn"
MCP_A_SHARE = BASE + "/mcp/a-share"
DEFAULT_KEY_FILE = r"D:\Users\11341\Desktop\同花顺key.txt"


def read_key() -> str:
    """Read key from env, then key file.  Never log its value."""
    env = (os.environ.get("HITHINK_API_KEY") or "").strip()
    if env:
        return env
    path = os.environ.get("HITHINK_KEY_FILE") or DEFAULT_KEY_FILE
    if not os.path.exists(path):
        raise SystemExit("Hithink key not found; set HITHINK_API_KEY or HITHINK_KEY_FILE")
    text = open(path, "r", encoding="utf-8-sig", errors="ignore").read()
    candidates = []
    for line in text.splitlines():
        parts = re.split(r"[:：]", line, maxsplit=1)
        if len(parts) == 2:
            v = parts[1].strip().strip("\"'")
            if v:
                candidates.append(v)
    if not candidates:
        raise SystemExit("No key found in key file")
    # The file has a short label line and the real sk- key line.
    sk = [x for x in candidates if x.startswith("sk-")]
    return (sk or sorted(candidates, key=len, reverse=True))[0]


class HithinkMCP:
    def __init__(self, endpoint: str = MCP_A_SHARE, timeout: int = 30):
        self.endpoint = endpoint
        self.timeout = timeout
        self.key = read_key()
        self.session = None
        self.ident = 0

    def _post(self, method: str, params=None):
        self.ident += 1
        body = {"jsonrpc": "2.0", "id": self.ident, "method": method}
        if params is not None:
            body["params"] = params
        headers = {
            "X-api-key": self.key,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "Mozilla/5.0",
        }
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(
            self.endpoint, data=json.dumps(body).encode("utf-8"), headers=headers
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                sid = r.headers.get("Mcp-Session-Id")
                if sid:
                    self.session = sid
                raw = r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "ignore")[:500]
            except Exception:
                pass
            raise RuntimeError(f"MCP HTTP {e.code}: {detail}") from e
        # Streamable HTTP may return SSE frames or plain JSON.
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    return json.loads(line[5:].strip())
            raise RuntimeError("MCP response is not JSON: " + raw[:300])

    def initialize(self):
        if self.session:
            return
        return self._post(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "hk-radar-mcp", "version": "0.1"},
            },
        )

    def list_tools(self):
        self.initialize()
        return self._post("tools/list", {})

    def call_tool(self, name: str, arguments: dict | None = None):
        self.initialize()
        res = self._post(
            "tools/call", {"name": name, "arguments": arguments or {}}
        )
        result = res.get("result")
        if not isinstance(result, dict):
            raise RuntimeError("MCP tool error: " + json.dumps(res, ensure_ascii=False)[:500])
        if result.get("isError"):
            raise RuntimeError("MCP tool isError: " + json.dumps(result, ensure_ascii=False)[:800])
        if "structuredContent" in result:
            return result["structuredContent"]
        # MCP text content is often a JSON string.
        for item in result.get("content") or []:
            if item.get("type") == "text":
                try:
                    return json.loads(item.get("text", ""))
                except json.JSONDecodeError:
                    return {"text": item.get("text", "")}
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default=MCP_A_SHARE)
    ap.add_argument("--list-tools", action="store_true")
    ap.add_argument("--snapshot", help="comma separated thscodes, e.g. 300308.SZ,300620.SZ")
    ap.add_argument("--tool")
    ap.add_argument("--args", default="{}")
    ap.add_argument("--out")
    args = ap.parse_args()

    cli = HithinkMCP(endpoint=args.endpoint)
    if args.list_tools:
        data = cli.list_tools()
    elif args.snapshot:
        data = cli.call_tool(
            "get_a_share_prices_snapshot", {"thscodes": args.snapshot}
        )
    elif args.tool:
        data = cli.call_tool(args.tool, json.loads(args.args))
    else:
        ap.error("provide --list-tools, --snapshot or --tool")
        return 2
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        open(args.out, "w", encoding="utf-8").write(text + "\n")
        print("wrote", args.out)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
