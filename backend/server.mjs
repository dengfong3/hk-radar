/**
 * HK Radar 国内后端聚合服务（Node.js，>=18）
 *
 * 用途：在国内云服务器/轻量服务器上提供 /health 与 /api/sector，
 * 复用 worker.js 的翻页、多主机回退、重试逻辑，并加进程内缓存。
 *
 * 启动：
 *   cd backend
 *   node server.mjs
 *
 * 环境变量：
 *   PORT=8787
 *   ALLOW_ORIGIN=https://dengfong3.github.io   # 可逗号分隔；默认允许 GitHub Pages 与本地
 *   ACCESS_TOKEN=                               # 可选；设置后 /api/sector 需要 ?token=
 *
 * 生产环境建议用 Caddy/Nginx 反向代理并配 HTTPS：
 *   https://data.example.com -> http://127.0.0.1:8787
 */

import http from "node:http";
import { loadSector, secidOf } from "./worker.js";

const PORT = Number(process.env.PORT || 8787);
const HOST = process.env.HOST || "0.0.0.0";
const ACCESS_TOKEN = String(process.env.ACCESS_TOKEN || "");
const ALLOW_ORIGINS = String(
  process.env.ALLOW_ORIGIN || "https://dengfong3.github.io,http://localhost:8080,http://127.0.0.1:8080,null"
).split(",").map((x) => x.trim()).filter(Boolean);

const CACHE_TTL_MS = 120 * 1000;
const CACHE_MAX = 300;
const cache = new Map();

function now() {
  return Date.now();
}

function corsHeaders(origin) {
  const allowed = !origin || ALLOW_ORIGINS.includes("*") || ALLOW_ORIGINS.includes(origin) || ALLOW_ORIGINS.includes("null") && origin === "null";
  return {
    "access-control-allow-origin": allowed ? (origin || "*") : "null",
    "access-control-allow-methods": "GET, OPTIONS",
    "access-control-allow-headers": "content-type",
    "access-control-max-age": "86400",
    "vary": "Origin"
  };
}

function sendJson(res, status, body, origin) {
  const data = Buffer.from(JSON.stringify(body), "utf8");
  res.writeHead(status, {
    ...corsHeaders(origin),
    "content-type": "application/json; charset=utf-8",
    "content-length": data.length,
    "cache-control": "no-store"
  });
  res.end(data);
}

function getCache(code) {
  const hit = cache.get(code);
  if (!hit) return null;
  if (now() - hit.at > CACHE_TTL_MS) {
    cache.delete(code);
    return null;
  }
  return hit.data;
}

function setCache(code, data) {
  if (cache.size >= CACHE_MAX) {
    const first = cache.keys().next().value;
    if (first) cache.delete(first);
  }
  cache.set(code, { at: now(), data });
}

const server = http.createServer(async (req, res) => {
  const origin = req.headers.origin || "";
  const url = new URL(req.url || "/", "http://localhost");
  const path = url.pathname;

  if (req.method === "OPTIONS") {
    res.writeHead(204, corsHeaders(origin));
    res.end();
    return;
  }

  if (req.method !== "GET") {
    sendJson(res, 405, { ok: false, error: "method not allowed" }, origin);
    return;
  }

  if (path === "/" || path === "/health") {
    sendJson(res, 200, {
      ok: true,
      service: "hk-radar-data",
      node: process.version,
      now: new Date().toISOString()
    }, origin);
    return;
  }

  if (path === "/api/sector") {
    const code = String(url.searchParams.get("code") || "").trim();
    if (!secidOf(code)) {
      sendJson(res, 400, { ok: false, error: "代码不合法" }, origin);
      return;
    }
    if (ACCESS_TOKEN && url.searchParams.get("token") !== ACCESS_TOKEN) {
      sendJson(res, 401, { ok: false, error: "unauthorized" }, origin);
      return;
    }

    const cached = getCache(code);
    if (cached) {
      sendJson(res, 200, { ok: true, code, cache: "hit", data: cached }, origin);
      return;
    }

    try {
      const data = await loadSector(code);
      setCache(code, data);
      console.log(new Date().toISOString(), "sector", code, "ok", data.industry || "", data.board ? data.board.rank : "-");
      sendJson(res, 200, { ok: true, code, cache: "miss", data }, origin);
    } catch (e) {
      console.error(new Date().toISOString(), "sector", code, "ERR", e && e.message || e);
      sendJson(res, 502, { ok: false, error: String(e && e.message || e) }, origin);
    }
    return;
  }

  sendJson(res, 404, { ok: false, error: "not found" }, origin);
});

server.listen(PORT, HOST, () => {
  console.log("hk-radar backend listening on http://" + HOST + ":" + PORT);
  console.log("health: http://127.0.0.1:" + PORT + "/health");
  console.log("sector: http://127.0.0.1:" + PORT + "/api/sector?code=sz300308");
  console.log("allow origins:", ALLOW_ORIGINS.join(", "));
});
