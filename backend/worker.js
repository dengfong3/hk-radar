/**
 * HK Radar 数据聚合 Worker
 *
 * 目的：把“浏览器最容易失败”的板块数据搬到服务端做：
 *   - 多主机回退（push2 / push2delay / 82.push2）
 *   - 板块列表全量翻页（东财单页最多 100 个）
 *   - 超时/重试
 *   - 边缘缓存（默认 120 秒）
 *   - CORS，让 GitHub Pages 的 PWA 可以直接调用
 *
 * 只使用公开接口，不需要任何 API Key。
 * 部署：
 *   cd backend
 *   npx wrangler login
 *   npx wrangler deploy
 *
 * 部署后把 workers.dev 地址通过 PWA 的 ?proxy= 参数设置一次即可。
 */

const CORS_HEADERS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, OPTIONS",
  "access-control-allow-headers": "content-type",
  "cache-control": "no-store"
};

const BOARD_UT = "bd1d9ddb04089700cf9c27f6f7426281";
const HOSTS = ["push2.eastmoney.com", "push2delay.eastmoney.com", "82.push2.eastmoney.com"];

function json(data, status = 200, extra = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...CORS_HEADERS, "content-type": "application/json; charset=utf-8", ...extra }
  });
}

function withTimeout(promise, ms, label) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error((label || "请求") + "超时")), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

async function fetchJson(url, timeoutMs = 8000, retries = 1) {
  let lastErr;
  for (let i = 0; i <= retries; i++) {
    try {
      return await withTimeout(fetch(url, {
        headers: {
          "user-agent": "Mozilla/5.0 (compatible; HKRadarData/1.0)",
          "referer": "https://quote.eastmoney.com/"
        },
        cf: { cacheTtl: 0 }
      }).then(async (r) => {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }), timeoutMs, "上游");
    } catch (e) {
      lastErr = e;
      if (i < retries) await new Promise((r) => setTimeout(r, 250));
    }
  }
  throw lastErr;
}

function secidOf(code) {
  const c = String(code || "").toLowerCase();
  if (/^hk\d+$/.test(c)) return "116." + c.slice(2);
  if (/^sh\d+$/.test(c)) return "1." + c.slice(2);
  if (/^sz\d+$/.test(c)) return "0." + c.slice(2);
  if (/^bj\d+$/.test(c)) return "0." + c.slice(2);
  if (/^\d{6}$/.test(c)) {
    if (/^(6|5|9|11)/.test(c)) return "1." + c;
    return "0." + c;
  }
  return "";
}

function boardUrl(host, fs, fields, page) {
  return "https://" + host + "/api/qt/clist/get?pn=" + (page || 1) +
    "&pz=100&po=1&np=1&fltt=2&invt=2&fid=f3&fs=" + fs +
    "&fields=" + fields + "&ut=" + BOARD_UT;
}

async function fetchBoardRows(host, fs, fields, maxPages) {
  const first = await fetchJson(boardUrl(host, fs, fields, 1));
  const d = (first && first.data) || {};
  const rows = (d.diff || []).slice();
  const total = Number(d.total) || rows.length;
  const pages = Math.min(maxPages, Math.ceil(total / 100));
  for (let p = 2; p <= pages; p++) {
    try {
      const x = await fetchJson(boardUrl(host, fs, fields, p));
      if (x && x.data && x.data.diff) rows.push(...x.data.diff);
    } catch (_) {
      // 单页失败可接受；归一化后仍可能用已取到的页。
    }
  }
  return { rows, total };
}

async function fetchStockIndustry(secid) {
  let lastErr;
  for (const host of HOSTS) {
    try {
      const j = await fetchJson(
        "https://" + host + "/api/qt/stock/get?secid=" + secid + "&fields=f57,f58,f127,f129",
        7000
      );
      const d = (j && j.data) || {};
      if (!d.f127) throw new Error("无行业字段");
      return {
        host,
        industry: d.f127 || "",
        concepts: String(d.f129 || "").split(",").filter(Boolean).slice(0, 12)
      };
    } catch (e) {
      lastErr = e;
    }
  }
  throw lastErr || new Error("行业字段获取失败");
}

function themeNoise(name) {
  return /(昨日|涨停|跌停|融资融券|沪股通|深股通|标普|富时|MSCI|转债|ST板块|次新股|破净|高送转|股权转让|参股|预盈|预亏)/.test(String(name || ""));
}

async function loadSector(code) {
  const secid = secidOf(code);
  if (!secid) throw new Error("代码不合法");

  const stock = await fetchStockIndustry(secid);
  const hosts = [stock.host, ...HOSTS.filter((h) => h !== stock.host)];
  let lastErr;
  let industryRes = null;
  let conceptRes = null;

  for (const host of hosts) {
    try {
      const [ind, con] = await Promise.all([
        fetchBoardRows(host, "m:90+t:2", "f3,f12,f14,f62", 5),
        fetchBoardRows(host, "m:90+t:3", "f3,f12,f14,f62", 6)
      ]);
      industryRes = ind;
      conceptRes = con;
      break;
    } catch (e) {
      lastErr = e;
    }
  }
  if (!industryRes || !conceptRes) throw lastErr || new Error("板块列表获取失败");

  const out = {
    industry: stock.industry,
    concepts: stock.concepts,
    board: null,
    leaders: [],
    hotConcepts: [],
    conceptBoards: [],
    boardRank: null,
    boardTotal: industryRes.total,
    note: "",
    source: "cf-worker",
    fetchedAt: new Date().toISOString()
  };

  const indRows = industryRes.rows || [];
  let hit = null;
  let idx = -1;
  for (let k = 0; k < indRows.length; k++) {
    const nm = String(indRows[k].f14 || "");
    if (!nm) continue;
    if (nm === out.industry || out.industry.includes(nm) || nm.includes(out.industry)) {
      hit = indRows[k];
      idx = k;
      break;
    }
  }
  if (hit) {
    out.board = {
      name: hit.f14,
      chgPct: hit.f3,
      mainFlowYi: hit.f62 == null ? null : hit.f62 / 1e8,
      code: hit.f12,
      rank: idx + 1,
      total: industryRes.total
    };
    out.boardRank = idx + 1;
  } else {
    out.note = "行业板块未匹配到：" + out.industry;
  }

  const conRows = conceptRes.rows || [];
  out.hotConcepts = conRows
    .filter((x) => !themeNoise(x.f14))
    .slice(0, 8)
    .map((x) => ({
      name: x.f14,
      chgPct: x.f3,
      mainFlowYi: x.f62 == null ? null : x.f62 / 1e8,
      code: x.f12
    }));

  const used = new Set();
  for (const wanted of out.concepts) {
    if (!wanted || out.conceptBoards.length >= 3) break;
    for (let k = 0; k < conRows.length; k++) {
      const row = conRows[k];
      const rn = String(row.f14 || "");
      if (used.has(row.f12)) continue;
      if (rn === wanted || rn.includes(wanted) || wanted.includes(rn)) {
        used.add(row.f12);
        out.conceptBoards.push({
          name: row.f14,
          chgPct: row.f3,
          mainFlowYi: row.f62 == null ? null : row.f62 / 1e8,
          code: row.f12,
          rank: k + 1
        });
        break;
      }
    }
  }

  return out;
}

async function cachedSector(code, ctx) {
  const cache = typeof caches !== "undefined" && caches.default ? caches.default : null;
  const key = new Request("https://hk-radar-cache.local/sector/" + encodeURIComponent(code));
  if (cache) {
    try {
      const hit = await cache.match(key);
      if (hit) {
        const body = await hit.json();
        body.cache = "hit";
        return body;
      }
    } catch (_) {}
  }
  const data = await loadSector(code);
  data.cache = "miss";
  if (cache) {
    const res = new Response(JSON.stringify(data), {
      headers: { "content-type": "application/json; charset=utf-8", "cache-control": "max-age=120" }
    });
    if (ctx && ctx.waitUntil) ctx.waitUntil(cache.put(key, res.clone()));
    else cache.put(key, res.clone()).catch(() => {});
  }
  return data;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS_HEADERS });
    if (url.pathname === "/" || url.pathname === "/health") {
      return json({ ok: true, service: "hk-radar-data", now: new Date().toISOString() });
    }
    if (url.pathname === "/api/sector") {
      const code = url.searchParams.get("code") || "";
      try {
        const data = await cachedSector(code, ctx);
        return json({ ok: true, code, data });
      } catch (e) {
        return json({ ok: false, error: String(e && e.message || e) }, 502);
      }
    }
    return json({ ok: false, error: "not found" }, 404);
  }
};

// 便于本地 Node 单测直接引用
export { loadSector, secidOf, fetchBoardRows };
