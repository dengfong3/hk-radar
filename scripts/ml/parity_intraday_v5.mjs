// M1 intraday-37 feature parity: replay PWA core indicator formulas against
// the frozen training samples (research/samples_v2.json) and raw 5-min bars.
//
// Scope: base 8 (dayRet/gap/dayPos/vwapDev/ret30/ret60/volRatio/amp),
// 7 indicators x 4 periods, multi. Daily 12, tod and idxRet are covered by
// scripts/ml/parity_v5.py.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const ROOT = process.cwd();
const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
const core = (html.match(/<script id="core">([\s\S]*?)<\/script>/) || [])[1];
if (!core) throw new Error("core script not found");
const ctx = { window: {}, console };
vm.createContext(ctx);
vm.runInContext(core, ctx);
const C = ctx.window.RADAR_CORE;
if (!C || !C.periodStats || !C.macdCalc || !C.kdjCalc) throw new Error("RADAR_CORE missing");

const args = process.argv.slice(2);
const arg = (name, def) => {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : def;
};
const SAMPLE_LIMIT = +arg("--samples", 800);
const TOL = +arg("--tol", 1e-6);
const DATA = path.join(ROOT, "research", "data");
const OUT = path.join(ROOT, "research", "ml_v5", "intraday_parity_result.json");
const samples = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "samples_v2.json"), "utf8")).samples;

const files = {};
for (const f of fs.readdirSync(DATA)) {
  if (f.startsWith("IDX_") || !f.endsWith(".json")) continue;
  const m = f.match(/(\d{6})\.json$/);
  if (m) files[m[1]] = f;
}
const dataCache = {};
function load(code) {
  if (!dataCache[code]) dataCache[code] = JSON.parse(fs.readFileSync(path.join(DATA, files[code]), "utf8"));
  return dataCache[code];
}
function agg(bars, k) {
  const out = [];
  for (let i = 0; i < bars.length; i += k) {
    const g = bars.slice(i, i + k);
    if (!g.length) break;
    out.push({
      o: g[0].o, h: Math.max(...g.map((x) => x.h)), l: Math.min(...g.map((x) => x.l)),
      c: g[g.length - 1].c, v: g.reduce((a, x) => a + x.v, 0),
    });
  }
  return out;
}
function pwaPeriod(bars, mm) {
  const closes = bars.map((b) => b.c);
  const ps = C.periodStats(bars, String(mm), mm) || null;
  const macd = C.macdCalc(closes);
  const kdj = C.kdjCalc(bars);
  const rsi = C.rsiCalc(closes, 14);
  const boll = C.bollCalc(bars, 20, 2);
  const obv = C.obvCalc(bars);
  const div = C.volPriceDivergence(bars);
  const last = bars[bars.length - 1];
  return {
    t: ps && ps.trend === "up" ? 1 : ps && ps.trend === "down" ? -1 : 0,
    m: macd ? ((macd.hist || 0) / last.c) * 100 : 0,
    k: kdj ? (kdj.k - kdj.d) / 100 : 0,
    r: rsi == null ? 0.5 : rsi / 100,
    b: boll && boll.pos != null ? boll.pos : 0.5,
    o: obv ? (obv.trend === "up" ? 1 : obv.trend === "down" ? -1 : 0) : 0,
    d: div === "top" ? 1 : div === "bottom" ? -1 : 0,
  };
}

const step = Math.max(1, Math.floor(samples.length / SAMPLE_LIMIT));
const pick = samples.filter((_, i) => i % step === 0).slice(0, SAMPLE_LIMIT);
const keys = ["dayRet", "gap", "dayPos", "vwapDev", "ret30", "ret60", "volRatio", "amp"];
for (const p of [5, 15, 30, 60]) for (const f of ["t", "m", "k", "r", "b", "o", "d"]) keys.push(f + p);
keys.push("multi");
const stats = { checked: 0, skipped: 0, max_abs_diff: 0, mismatches: {}, bad: [] };
for (const k of keys) stats.mismatches[k] = 0;

for (const s of pick) {
  const code = String(s.code).padStart(6, "0");
  if (!files[code]) { stats.skipped++; continue; }
  const d = load(code);
  const day = s.date;
  const barsDay = (d.bars5 || []).filter((b) => b.day.slice(0, 10) === day)
    .map((b) => ({ t: b.day, o: +b.open, h: +b.high, l: +b.low, c: +b.close, v: +b.volume }));
  const bars = barsDay.filter((b) => b.t.slice(11) <= s.cut);
  const daily = (d.daily || []).map((x) => ({ day: x.day, close: +x.close }));
  const di = daily.findIndex((x) => x.day === day);
  if (bars.length < 6 || di < 1) { stats.skipped++; continue; }
  const prevClose = daily[di - 1].close;
  const n = bars.length, last = bars[n - 1], price = last.c;
  const high = Math.max(...bars.map((b) => b.h)), low = Math.min(...bars.map((b) => b.l));
  const vwap = (() => { let pv = 0, vv = 0; for (const b of bars) { pv += b.c * b.v; vv += b.v; } return vv > 0 ? pv / vv : null; })();
  const retK = (k) => n > k ? (price / bars[n - 1 - k].c - 1) * 100 : 0;
  const vols = bars.slice(-3).map((b) => b.v);
  const baseV = bars.slice(Math.max(0, n - 15), n - 3).map((b) => b.v);
  const volRatio = baseV.length && baseV.reduce((a, b) => a + b, 0) > 0
    ? vols.reduce((a, b) => a + b, 0) / vols.length / (baseV.reduce((a, b) => a + b, 0) / baseV.length) : 1;
  const got = {
    dayRet: (price / prevClose - 1) * 100,
    gap: (bars[0].o / prevClose - 1) * 100,
    dayPos: high > low ? (price - low) / (high - low) : 0.5,
    vwapDev: vwap ? (price / vwap - 1) * 100 : 0,
    ret30: retK(6), ret60: retK(12), volRatio,
    amp: high > low ? (high - low) / price * 100 : 0,
  };
  const per = {};
  for (const [mm, k] of [[5, 1], [15, 3], [30, 6], [60, 12]]) {
    const bs = k === 1 ? bars : agg(bars, k);
    const p = pwaPeriod(bs, mm);
    per[mm] = p;
    for (const f of ["t", "m", "k", "r", "b", "o", "d"]) got[f + mm] = p[f];
  }
  got.multi = per[5].t + per[15].t + per[30].t + per[60].t;
  stats.checked++;
  for (const k of keys) {
    const a = +got[k], b = +s.f[k];
    const diff = Math.abs(a - b);
    if (diff > TOL) {
      stats.mismatches[k]++;
      if (stats.bad.length < 12) stats.bad.push({ code, date: day, cut: s.cut, key: k, pwa: a, training: b, diff });
    }
    if (diff > stats.max_abs_diff) stats.max_abs_diff = diff;
  }
}
const badTotal = Object.values(stats.mismatches).reduce((a, b) => a + b, 0);
const out = {
  scope: "M1 intraday-37 parity: PWA core formulas vs frozen samples_v2 (base8 + 7x4 periods + multi)",
  sample_requested: SAMPLE_LIMIT, checked: stats.checked, skipped: stats.skipped, tol: TOL,
  keys: keys.length, max_abs_diff: stats.max_abs_diff,
  mismatches: Object.fromEntries(Object.entries(stats.mismatches).filter(([, v]) => v > 0)),
  bad: stats.bad,
  ok: badTotal === 0,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(out, null, 2));
console.log(JSON.stringify(out, null, 2));
process.exit(out.ok ? 0 : 1);
