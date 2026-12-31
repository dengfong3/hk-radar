/**
 * 单文件 PWA 验证：
 *   1) 静态检查：手机 meta / manifest / 免责 / 无内置个人计划 / 所有 id 都存在
 *   2) 场景一：A 股 603083 + 用户自定计划 + 持仓 → 人民币口径 / 用户档位 / 计划摘要
 *   3) 场景二：全新安装（空 localStorage）→ 默认 06166、无计划、无信号崩溃
 * 运行：node test/pwa.mjs
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.join(HERE, "..");
const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
const swSrc = fs.readFileSync(path.join(ROOT, "sw.js"), "utf8");

let pass = 0, fail = 0;
const ok = (n, c, extra) => { c ? (pass++, console.log(`  ✓ ${n}`)) : (fail++, console.log(`  ✗ ${n}${extra !== undefined ? "  -> " + JSON.stringify(extra) : ""}`)); };

/* ---------- 1) 静态检查 ---------- */
console.log("\n[静态检查]");
ok("有 viewport meta（手机适配）", /<meta name="viewport"[^>]*width=device-width/.test(html));
ok("有 apple-mobile-web-app-capable", html.includes("apple-mobile-web-app-capable"));
ok("引用了 manifest", html.includes('rel="manifest"'));
ok("有免责声明（不构成投资建议）", html.includes("不构成") && html.includes("免责声明"));
ok("声明计划由使用者自行设定", html.includes("本工具不提供") || html.includes("你自己"));
ok("未内置个人计划：无 96.7 / 67.45", !/96\.7/.test(html) && !/67\.45/.test(html));
ok("未内置个人计划：无 92–97 / 104–110 / 128–135", !/92[–-]97/.test(html) && !/104[–-]110/.test(html) && !/128[–-]135/.test(html));
ok("标签页标题含『盯盘雷达』", /<title>[^<]*盯盘雷达/.test(html));

const coreSrc = (html.match(/<script id="core">([\s\S]*?)<\/script>/) || [])[1];
const uiSrc = (html.match(/<script id="ui">([\s\S]*?)<\/script>/) || [])[1];
ok("找到 core 脚本", !!coreSrc && coreSrc.length > 2000);
ok("找到 ui 脚本", !!uiSrc && uiSrc.length > 2000);

// 所有 $("id") 引用都必须存在于 HTML（防止拼写错误导致某块永不更新）
const htmlIds = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]));
const usedIds = new Set([...uiSrc.matchAll(/\$\("([^"]+)"\)/g)].map((m) => m[1]));
const missing = [...usedIds].filter((id) => !htmlIds.has(id));
ok(`ui 引用的 ${usedIds.size} 个 id 全部存在于 HTML`, missing.length === 0, missing);
ok("HTML 里没有重复 id", (() => {
  const all = [...html.matchAll(/\bid="([^"]+)"/g)].map((m) => m[1]);
  return new Set(all).size === all.length;
})());

/* ---------- 假 DOM 工具 ---------- */
const CTX = new Proxy({}, { get: (t, k) => (typeof k === "string" && /^(fill|stroke|line|font|global|set|clear|save|restore|begin|move|close|arc|rect)/.test(k) ? (() => {}) : t[k]), set: (t, k, v) => { t[k] = v; return true; } });
class El {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase(); this.children = []; this.style = {}; this.dataset = {};
    this._text = ""; this._cls = ""; this._html = ""; this.value = ""; this.placeholder = "";
    this.width = 0; this.height = 0; this.clientWidth = 360; this.clientHeight = 150;
    this.listeners = {};
    this.attrs = {};
    const s = new Set();
    this.classList = { add: (...c) => c.forEach((x) => s.add(x)), remove: (...c) => c.forEach((x) => s.delete(x)), contains: (x) => s.has(x) };
  }
  set className(v) { this._cls = String(v); } get className() { return this._cls; }
  set textContent(v) { this._text = String(v); this.children = []; } get textContent() { return this._text; }
  set innerHTML(v) { this._html = String(v); this._text = String(v).replace(/<[^>]*>/g, ""); } get innerHTML() { return this._html; }
  appendChild(n) { n.parentNode = this; this.children.push(n); return n; }
  removeChild(n) { const i = this.children.indexOf(n); if (i >= 0) this.children.splice(i, 1); return n; }
  setAttribute(k, v) { this.attrs[String(k)] = String(v); }
  getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, String(k)) ? this.attrs[String(k)] : null; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener() {}
  getContext() { return CTX; }
}

/* 合成 3 天东财分时（用于多周期/3 日背景）：120 点/天，价格缓慢上行 */
function makeEmPayload() {
  const days = ["2026-10-14", "2026-10-15", "2026-10-16"];
  const trends = [];
  let px = 160;
  days.forEach((d, di) => {
    for (let i = 0; i < 120; i++) {
      px += 0.03 + Math.sin((i + di * 30) / 5) * 0.02;
      const o = +(px - 0.02).toFixed(2), c = +px.toFixed(2);
      const vol = 1000 + (i % 5) * 300;
      const hh = 9 + Math.floor((30 + i) / 60), mm = (30 + i) % 60;
      const t = d + " " + String(hh).padStart(2, "0") + ":" + String(mm).padStart(2, "0");
      trends.push(t + "," + o + "," + c + "," + (c + 0.05).toFixed(2) + "," + (o - 0.05).toFixed(2) + "," + vol + "," + (vol * c).toFixed(2) + "," + c);
    }
  });
  return { rc: 0, data: { code: "603083", name: "剑桥科技", preClose: 158.0, trends } };
}

function makeHarness(seedStore, payloadFor, opts) {
  const ids = new Map();
  const byId = (id) => { if (!ids.has(id)) ids.set(id, new El("div")); return ids.get(id); };
  const doc = {
    title: "", hidden: false, listeners: {},
    getElementById: (id) => byId(id),
    createElement: (t) => new El(t),
    addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  };
  doc.body = new El("body");
  const mem = new Map(seedStore ? [["hk-radar-pwa-v1", JSON.stringify(seedStore)]] : []);
  const ls = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
  const fetchShim = async (url) => {
    const u = String(url);
    const o = opts || {};
    if (o.hostFail) {
      // 模拟某条线路被限流：命中 hostFail 的返回 501，其余正常返回腾讯报文
      if (o.hostFail.some((h) => u.indexOf(h) >= 0)) {
        return { ok: false, status: 501, json: async () => ({}), arrayBuffer: async () => new ArrayBuffer(0), text: async () => "" };
      }
      const payload = payloadFor(o.codeFor || "sh603083");
      if (!payload) return { ok: true, json: async () => ({ code: 0, data: {} }) };
      return { ok: true, json: async () => payload };
    }
    if (o.snapshotOnly) {
      if (u.indexOf("qt.gtimg.cn") >= 0) {
        return { ok: true, arrayBuffer: async () => o.snapshotBuffer, text: async () => "" };
      }
      return { ok: false, status: 501, json: async () => ({}), arrayBuffer: async () => new ArrayBuffer(0), text: async () => "" };
    }
    if (u.indexOf("trends2") >= 0) return { ok: true, json: async () => makeEmPayload() };
    const code = decodeURIComponent(u.split("code=")[1] || "");
    const payload = payloadFor(code);
    if (!payload) return { ok: true, json: async () => ({ code: 0, data: {} }) };
    return { ok: true, json: async () => payload };
  };
  const win = { devicePixelRatio: 1, innerWidth: 390, innerHeight: 844, addEventListener() {}, removeEventListener() {} };
  const run = (src) => new Function(
    "window", "document", "localStorage", "fetch", "setTimeout", "clearTimeout", "console",
    "navigator", "Notification", "alert", "prompt", "encodeURIComponent", "Math", "Date", "JSON", src
  )(win, doc, ls, fetchShim, setTimeout, clearTimeout, console,
    {}, undefined, () => {}, () => null, encodeURIComponent, Math, Date, JSON);
  const deepText = (el) => {
    let out = String(el._text || "");
    for (const c of el.children || []) out += " " + deepText(c);
    return out.replace(/\s+/g, " ").trim();
  };
  return {
    win, doc, byId, run,
    txt: (id) => (byId(id).textContent || "").replace(/\s+/g, " ").trim(),
    deep: (id) => deepText(byId(id)),
    saved: () => JSON.parse(mem.get("hk-radar-pwa-v1") || "{}")
  };
}

/* ---------- 真实报文样本 ---------- */
function aSharePayload() {
  const QT = new Array(88).fill("0");
  Object.assign(QT, { 0: "1", 1: "剑桥科技", 2: "603083" });
  QT[3] = "168.51"; QT[4] = "167.20"; QT[5] = "174.00"; QT[6] = "190625";
  QT[30] = "20261016161459"; QT[31] = "1.31"; QT[32] = "0.78";
  QT[33] = "174.00"; QT[34] = "166.58"; QT[37] = "323884"; QT[39] = "138.55"; QT[43] = "4.44";
  const rows = ["0930 174.00 2704 47049600.00", "1000 170.00 30000 510500000.00",
    "1130 169.50 120000 2033000000.00", "1430 168.00 170000 2880000000.00", "1530 168.51 190753 3240986819.99"];
  return { code: 0, msg: "", data: { sh603083: { data: { data: rows, date: "20261016" }, qt: { sh603083: QT } } } };
}
function smartSellPayload() {
  const QT = new Array(88).fill("0");
  Object.assign(QT, { 0: "1", 1: "剑桥科技", 2: "603083" });
  QT[3] = "175.61"; QT[4] = "176.15"; QT[5] = "175.08"; QT[6] = "98932";
  QT[30] = "20261111135100"; QT[31] = "-0.54"; QT[32] = "-0.31";
  QT[33] = "177.70"; QT[34] = "169.24"; QT[37] = "170842"; QT[39] = "138.55";
  const rows = ["0930 175.08 20000 350160000.00", "1000 172.00 40000 688000000.00",
    "1130 173.50 60000 1041000000.00", "1430 176.50 80000 1412000000.00",
    "1530 175.61 98932 1708427035.00"];
  return { code: 0, msg: "", data: { sh603083: { data: { data: rows, date: "20261111" }, qt: { sh603083: QT } } } };
}
function hkPayload() {
  const QT = new Array(78).fill("0");
  Object.assign(QT, { 0: "100", 1: "剑桥科技", 2: "06166" });
  QT[3] = "84.150"; QT[4] = "81.600"; QT[5] = "85.850"; QT[6] = "9825285";
  QT[30] = "2026/10/16 16:08:22"; QT[31] = "2.550"; QT[32] = "3.13";
  QT[33] = "87.650"; QT[34] = "82.750"; QT[37] = "837019141.750"; QT[39] = "111.55"; QT[43] = "6.00";
  const rows = ["0930 85.850 100850 8657972.500", "0931 84.900 300850 25970000.000",
    "0932 84.300 500850 43080000.000", "0933 84.500 700850 60000000.000",
    "0934 84.200 900850 77000000.000", "0935 84.150 9825285 837019141.750"];
  return { code: 0, msg: "", data: { hk06166: { data: { data: rows, date: "20261016" }, qt: { hk06166: QT } } } };
}

/* ---------- 2) 场景一：A 股 + 用户自定计划 ---------- */
console.log("\n[场景一：A股 603083 + 用户自定计划 + 持仓 100 股 @175]");
const PLAN = {
  takes: [{ id: "T1", lo: 175, hi: 180, short: "减 1 手", label: "减 1 手区" },
    { id: "T2", lo: 185, hi: 190, short: "再减 1 手", label: "再减 1 手区" }],
  reds: [{ id: "R1", at: 160, dir: "below", level: "warn", short: "减半", label: "跌破 160：减半" },
    { id: "R2", at: 150, dir: "below", level: "danger", short: "清仓", label: "跌破 150：清仓" }],
  buys: [], maxShares: 100, lossBudget: 5000, hardStopFloor: null,
  vwapBand: 1.5, roundTripCostPct: 1.2, levels: [160, 150]
};
const h1 = makeHarness({
  code: "sh603083", watch: ["sh603083", "hk06166"], sound: true, chartMode: "min",
  pos: { sh603083: { shares: 100, cost: 175, realized: 0 } },
  plans: { sh603083: PLAN }, trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? aSharePayload() : null));

let threw = null;
try { h1.run(coreSrc); h1.run(uiSrc); } catch (e) { threw = e; }
ok("脚本执行无异常", !threw, threw && threw.message);
ok("core 暴露 RADAR_CORE", !!h1.win.RADAR_CORE && !!h1.win.RADAR_CORE.evaluateSignals);
ok("币种：603083 → CNY", h1.win.RADAR_CORE.currencyOf("sh603083") === "CNY");

await new Promise((r) => setTimeout(r, 350));
ok("标题 = 剑桥科技 603083.SH", h1.txt("name") === "剑桥科技 603083.SH", h1.txt("name"));
ok("现价 168.51", h1.txt("px") === "168.51", h1.txt("px"));
ok("涨跌幅 +0.78%", h1.txt("chg").includes("+0.78%"), h1.txt("chg"));
ok("成交额 32.39 亿（万元已换算）", h1.deep("grid").includes("32.39 亿"), h1.deep("grid"));
ok("均价 169.90（手→股换算）", h1.deep("grid").includes("169.90"), h1.deep("grid"));
ok("浮亏 -649 人民币", h1.txt("pnl").includes("-649") && h1.txt("pnl").includes("人民币"), h1.txt("pnl"));
ok("持仓信息含预算 5000 人民币", h1.txt("posInfo").includes("/5000") && h1.txt("posInfo").includes("人民币"), h1.txt("posInfo"));
ok("T 成本用人民币", h1.txt("tradeInfo").includes("人民币"), h1.txt("tradeInfo"));
const lad = h1.deep("ladder");
ok("阶梯含用户的减仓档 175 / 185", lad.includes("175.00") && lad.includes("185.00"), lad);
ok("阶梯含用户的风控线 160 / 150", lad.includes("160.00") && lad.includes("150.00"), lad);
ok("阶梯含资金硬止损 125（175−5000÷100）", lad.includes("125.00"), lad);
ok("阶梯标注盈亏单位：人民币", h1.txt("ladderUnit").includes("人民币"), h1.txt("ladderUnit"));
ok("计划摘要显示 减仓 175–180 / 清仓线 150", h1.txt("planSummary").includes("减仓 175–180") && h1.txt("planSummary").includes("清仓线 150"), h1.txt("planSummary"));
const sig = h1.deep("signals");
ok("信号含回本价 175.00", sig.includes("回本价 175.00"), sig);
ok("信号含预算占用（人民币）", sig.includes("风险预算已用") && sig.includes("人民币"), sig);
const saved1 = h1.saved();
ok("持仓按代码保存", saved1.pos && saved1.pos.sh603083 && saved1.pos.sh603083.shares === 100, saved1.pos);
ok("计划按代码保存", saved1.plans && saved1.plans.sh603083 && saved1.plans.sh603083.maxShares === 100, saved1.plans);

/* ---------- 3) 场景二：全新安装 ---------- */
console.log("\n[场景二：全新安装（空 localStorage，默认 06166）]");
const h2 = makeHarness(null, (code) => (code === "hk06166" ? hkPayload() : null));
threw = null;
try { h2.run(coreSrc); h2.run(uiSrc); } catch (e) { threw = e; }
ok("脚本执行无异常", !threw, threw && threw.message);
await new Promise((r) => setTimeout(r, 350));
ok("默认代码 = 06166.HK", h2.txt("name") === "剑桥科技 06166.HK", h2.txt("name"));
ok("现价 84.15", h2.txt("px") === "84.15", h2.txt("px"));
ok("无计划时出现提示", String(h2.byId("noPlan").style.display) !== "none" && h2.txt("noPlan").includes("未设交易计划"), h2.txt("noPlan"));
ok("无计划时阶梯不显示任何价位", h2.byId("ladder").children.length === 0, h2.byId("ladder").children.length);
ok("无持仓时显示『未填持仓』", h2.txt("pnl") === "未填持仓", h2.txt("pnl"));
ok("无计划仍给出 NOPLAN 提示信号", h2.deep("signals").includes("未设交易计划"), h2.deep("signals"));
ok("计划摘要显示未设置", h2.txt("planSummary").includes("未设置"), h2.txt("planSummary"));
ok("无计划时不出现制式减仓档文案", !h2.deep("signals").includes("减仓区"), h2.deep("signals"));
ok("全新安装不写入任何计划", !h2.saved().plans || Object.keys(h2.saved().plans).length === 0, h2.saved().plans);
ok("全新安装默认币种 = 港元", h2.txt("posUnit").includes("港元") || h2.txt("tradeInfo").includes("港元"), h2.txt("posUnit") + " / " + h2.txt("tradeInfo"));

/* ---------- 4) 计划编辑器：表单 → 计划 ---------- */
console.log("\n[计划编辑器：表单 → 计划对象]");
h2.byId("fT1lo").value = 92; h2.byId("fT1hi").value = 97;
h2.byId("fRwarn").value = 78; h2.byId("fRdanger").value = 60.5;
h2.byId("fMax").value = 200; h2.byId("fBudget").value = 5850; h2.byId("fFloor").value = 67.45;
h2.byId("btnPlanSave").listeners.click[0]();
const saved2 = h2.saved();
const p2 = saved2.plans && saved2.plans.hk06166;
ok("保存后写入计划", !!p2, saved2.plans);
ok("减仓档 92–97", p2 && p2.takes.length === 1 && p2.takes[0].lo === 92 && p2.takes[0].hi === 97, p2 && p2.takes);
ok("风控线 78 减半 / 60.5 清仓", p2 && p2.reds.length === 2 && p2.reds[0].at === 78 && p2.reds[1].level === "danger", p2 && p2.reds);
ok("仓位上限 200 / 预算 5850 / 地板 67.45", p2 && p2.maxShares === 200 && p2.lossBudget === 5850 && p2.hardStopFloor === 67.45, p2);
ok("levels 供轮询加速使用（78 / 60.5）", p2 && p2.levels.indexOf(78) >= 0 && p2.levels.indexOf(60.5) >= 0, p2 && p2.levels);
ok("保存后计划摘要已更新", h2.txt("planSummary").includes("减仓 92–97"), h2.txt("planSummary"));

/* ---------- 5) 日内参考位 + 备用数据源 ---------- */
console.log("\n[日内参考位（机械计算）与备用源]");
const C = h1.win.RADAR_CORE;
ok("页面包含『日内参考位』卡片", html.includes("日内参考位") && html.includes('id="refs"'));
ok("卡片标注『机械位，非建议』", html.includes("机械位，非建议"));
ok("核心导出 parseEastmoney / intradayRefs", !!(C.parseEastmoney && C.intradayRefs && C.lotOf && C.eastmoneySecid));
ok("secid 映射：港股/沪/深/北/美股",
  C.eastmoneySecid("hk06166") === "116.06166" && C.eastmoneySecid("sh603083") === "1.603083" &&
  C.eastmoneySecid("sz000001") === "0.000001" && C.eastmoneySecid("bj835185") === "0.835185" &&
  C.eastmoneySecid("usAAPL") === null);
ok("每手股数：港股 50 / A股 100 / 科创板 200", C.lotOf("hk06166") === 50 && C.lotOf("sh603083") === 100 && C.lotOf("sh688783") === 200);

// 东财报文（真实格式裁剪：时间,开,收,高,低,分钟量,分钟额,均价）
const EM = { data: { code: "603083", name: "剑桥科技", preClose: 167.2, trends: [
  "2026-10-16 09:30,174.00,174.00,174.00,174.00,2704,47049600.00,174.000",
  "2026-10-16 09:31,174.00,173.60,174.00,173.50,3000,52080000.00,173.890",
  "2026-10-16 15:00,168.88,168.51,168.88,168.51,8632,145460697.00,169.906"
] } };
const em = C.parseEastmoney(EM, "sh603083");
ok("备用源解析成功", em.ok === true && em.source === "eastmoney");
ok("备用源：3 个分时点 / 量累加", em.points.length === 3 && em.points[1].cumVol === 570400, em.points[1].cumVol);
ok("备用源：涨跌幅由昨收算出", Math.abs(em.quote.changePct - (168.51 - 167.2) / 167.2 * 100) < 1e-6, em.quote.changePct);
ok("备用源：日内高低从分时推出", em.quote.high === 174 && em.quote.low === 168.51, [em.quote.high, em.quote.low]);
ok("备用源：空 trends → ok=false", C.parseEastmoney({ data: { trends: [] } }, "sh603083").ok === false);

// 用线上渲染出来的 refs 断言（场景一：A股 603083 + 100 股 @175）
const refsText = h1.deep("refs");
ok("A股场景：参考位卡片有内容", refsText.length > 20, refsText.slice(0, 80));
ok("A股场景：显示减仓参考段", refsText.includes("减仓参考"), refsText.slice(0, 120));
ok("A股场景：显示现价分隔", refsText.includes("现价 168.51"), refsText.slice(0, 160));
ok("A股场景：标注 T+1", h1.txt("refsBias").includes("T+1"), h1.txt("refsBias"));
ok("A股场景：有依据文字（前高/均价/枢轴/关口）",
  /前高|均价|枢轴|整数关口|昨收|开盘|成本/.test(refsText), refsText.slice(0, 160));
ok("A股场景：声明非预测", refsText.includes("非预测") && refsText.includes("不构成投资建议"), refsText.slice(-120));
ok("A股场景：加仓参考被过滤到风控线 160 之上",
  C.intradayRefs({ price: 168.51, high: 174, low: 166.58, open: 174, prevClose: 167.2, vwap: 169.9, vwapDevPct: -0.8, volRatio: 1 }, [], { shares: 100, cost: 175 }, { code: "sh603083", plan: PLAN }).add.every((x) => x.price > 160));
// 全新安装场景：无持仓 → 减仓一侧应为「观察」
ok("空仓场景：参考位显示『观察』", h2.deep("refs").includes("观察"), h2.deep("refs").slice(0, 200));


/* ---------- 6) 多周期 K 线（5/15/30/60）+ 3 日背景 ---------- */
console.log("\n[多周期 K 线与 3 日背景]");
ok("页面包含『多周期节奏』卡片", html.includes("多周期节奏") && html.includes('id="mp"'));
ok("核心导出多周期函数", !!(C.buildBars && C.ema && C.periodStats && C.multiPeriod && C.threeDayContext && C.shortTermPlan));
const mpBars = C.buildBars([
  { date: "20261016", hhmm: "0930", slot: 0, price: 10, volInc: 100 },
  { date: "20261016", hhmm: "0931", slot: 1, price: 10.2, volInc: 100 },
  { date: "20261016", hhmm: "0945", slot: 15, price: 10.5, volInc: 100 }
], 15);
ok("聚合：两天槽位 → 2 根 15 分钟 K", mpBars.length === 2, mpBars.length);
ok("聚合：首根 OHLC 正确", mpBars[0].o === 10 && mpBars[0].c === 10.2 && mpBars[0].v === 200, mpBars[0]);
ok("EMA 正确", Math.abs(C.ema([1, 2, 3], 2)[2] - 2.5556) < 1e-3);
const emPts = C.parseEastmoney(makeEmPayload(), "sh603083").points;
ok("合成 3 天数据解析成分钟点", emPts.length === 360, emPts.length);
const mp3 = C.multiPeriod(emPts);
ok("多周期：4 个周期都有统计", mp3.valid === 4, mp3.valid);
ok("多周期：上行数据 → 偏多/强多", ["偏多", "强多", "弱多"].includes(mp3.bias), mp3.bias);
const ctx3 = C.threeDayContext(emPts, 3);
ok("3 日背景：识别出 3 天", ctx3.days === 3, ctx3.days);
ok("3 日背景：累计涨跌为正", ctx3.chgPct > 0, ctx3.chgPct);
ok("3 日背景：区间位置 0–100", ctx3.posInRange >= 0 && ctx3.posInRange <= 100, ctx3.posInRange);
ok("3 日背景：量能比有值", ctx3.volRatio != null, ctx3.volRatio);
// 渲染：A 股场景（含历史源）应出现四行周期
const mpText = h1.deep("mp");
ok("渲染：多周期卡片有 4 个周期标签", ["5分", "15分", "30分", "60分"].every((x) => mpText.includes(x)), mpText.slice(0, 160));
ok("渲染：显示共振结论", h1.txt("mpBias").includes("共振"), h1.txt("mpBias"));
ok("渲染：显示 3 日背景", mpText.includes("近3日"), mpText.slice(-200));
ok("渲染：显示时机建议", /回踩|减仓|区间|共振|分歧/.test(mpText), mpText.slice(-200));
// 短周期数据不足时也要能优雅降级
ok("数据不足时不抛异常", (() => { try { C.shortTermPlan({ price: 10, vwap: 10, vwapDevPct: 0 }, [], { shares: 0, cost: 0 }, { code: "hk06166" }); return true; } catch (e) { return false; } })());


/* ---------- 7) 第三兜底：腾讯快照 + 退避 ---------- */
console.log("\n[第三兜底与退避]");
ok("核心导出快照解析与退避", !!(C.parseTencentSnapshot && C.backoffDelay));
const sq = new Array(60).fill("0");
sq[1] = "剑桥科技"; sq[2] = "06166"; sq[3] = "84.150"; sq[4] = "81.600"; sq[5] = "85.850"; sq[6] = "9825285.0";
sq[30] = "2026/10/16 16:08:22"; sq[31] = "2.550"; sq[32] = "3.13"; sq[33] = "87.650"; sq[34] = "82.750";
sq[37] = "837019141.750"; sq[39] = "111.55"; sq[43] = "6.00"; sq[48] = "172.900"; sq[49] = "60.500"; sq[59] = "50";
const snap = C.parseTencentSnapshot('v_hk06166="' + sq.join("~") + '";', "hk06166");
ok("快照：解析出报价", snap && snap.ok && snap.quote.price === 84.15 && snap.quote.time === "16:08:22", snap && snap.quote);
ok("快照：没有分时点", snap && snap.points.length === 0);
ok("快照：无效文本 → null", C.parseTencentSnapshot("<html>", "hk06166") === null);
ok("退避：1/2/3/10 → 60/120/240/300 秒",
  C.backoffDelay(1) === 60000 && C.backoffDelay(2) === 120000 && C.backoffDelay(3) === 240000 && C.backoffDelay(10) === 300000,
  [C.backoffDelay(1), C.backoffDelay(2), C.backoffDelay(3), C.backoffDelay(10)]);
ok("页面包含快照模式提示与三源兜底", html.includes("快照模式") && html.includes("qt.gtimg.cn"));


/* ---------- 8) 最坏情况：分钟线 501 + 东财拒绝 → 快照兜底仍能报价 ---------- */
console.log("\n[三源全挂时的快照兜底]");
const sq2 = new Array(60).fill("0");
sq2[0] = "100"; sq2[2] = "06166"; sq2[3] = "84.150"; sq2[4] = "81.600"; sq2[5] = "85.850"; sq2[6] = "9825285.0";
sq2[30] = "2026/10/16 16:08:22"; sq2[31] = "2.550"; sq2[32] = "3.13"; sq2[33] = "87.650"; sq2[34] = "82.750";
sq2[37] = "837019141.750"; sq2[39] = "111.55"; sq2[43] = "6.00"; sq2[48] = "172.900"; sq2[49] = "60.500"; sq2[59] = "50";
// 用真实 GBK 字节拼出快照响应（"剑桥科技" = BD A3 C7 C5 BF C6 BC BC）
const head = 'v_hk06166="' + sq2[0] + "~";
const tail = "~" + sq2.slice(2).join("~") + '";';
const asciiBytes = (s) => Array.from(s).map((c) => c.charCodeAt(0));
const nameGbk = [0xBD, 0xA3, 0xC7, 0xC5, 0xBF, 0xC6, 0xBC, 0xBC];
const gbkBytes = Uint8Array.from([].concat(asciiBytes(head), nameGbk, asciiBytes(tail)));
const h3 = makeHarness(
  { code: "hk06166", watch: ["hk06166"], sound: false, chartMode: "min",
    pos: { hk06166: { shares: 200, cost: 96.7, realized: 0 } }, plans: {}, trade: {}, lastFired: {} },
  () => null,
  { snapshotOnly: true, snapshotBuffer: gbkBytes.buffer });
let threw3 = null;
try { h3.run(coreSrc); h3.run(uiSrc); } catch (e) { threw3 = e; }
ok("快照场景：脚本执行无异常", !threw3, threw3 && threw3.message);
await new Promise((r) => setTimeout(r, 350));
ok("GBK 解码：字节 → 剑桥科技", C.decodeText(gbkBytes, "gbk").includes("剑桥科技"), C.decodeText(gbkBytes, "gbk").slice(0, 40));
ok("快照场景：仍能显示现价 84.15", h3.txt("px") === "84.15", h3.txt("px"));
ok("快照场景：中文名不乱码", h3.txt("name").includes("剑桥科技"), h3.txt("name"));
ok("快照场景：显示涨跌幅 +3.13%", h3.txt("chg").includes("+3.13"), h3.txt("chg"));
ok("快照场景：提示『快照模式』", h3.txt("snapHint").includes("快照模式"), h3.txt("snapHint"));
ok("快照场景：数据时间标『快照』", h3.txt("qtime").includes("快照"), h3.txt("qtime"));
ok("快照场景：回本价仍可算（需成本）", h3.txt("posInfo").includes("回本价 96.70"), h3.txt("posInfo"));
ok("快照场景：多周期显示数据不足而非报错", h3.deep("mp").includes("周期数据不足") || h3.deep("mp").includes("快照"), h3.deep("mp").slice(0, 120));
ok("快照场景：日内参考位给出无分时降级提示", h3.deep("refs").includes("无分时数据"), h3.deep("refs").slice(0, 120));


/* ---------- 9) 版本号与强制更新（家人自查是否最新） ---------- */
console.log("\n[版本号与强制更新]");
ok("页面包含版本号常量", /APP_VERSION\s*=\s*"v[\d.]+/.test(html), (html.match(/APP_VERSION\s*=\s*"[^"]*"/) || [])[0]);
ok("页脚有强制更新按钮", html.includes('id="btnForce"') && html.includes("强制更新"));
ok("页脚显示版本（场景一）", /版本\s*v\d/.test(h1.txt("footVer")), h1.txt("footVer"));
ok("强制更新按钮已注册点击", (h1.byId("btnForce").listeners.click || []).length > 0);


/* ---------- 10) 多线路兜底 ---------- */
console.log("\n[多线路兜底]");
const uu = C.quoteUrls("hk06166");
ok("PWA：腾讯 3 条 + 东财 3 条 + 快照 1 条",
  uu.tencent.length === 3 && uu.eastmoney.length === 3 && uu.snapshot.length === 1,
  [uu.tencent.length, uu.eastmoney.length, uu.snapshot.length]);
ok("PWA：3 个不同域名", new Set(uu.tencent.map((u) => u.split("/")[2])).size === 3, uu.tencent.map((u) => u.split("/")[2]));
ok("PWA：A股 secid 正确", C.quoteUrls("sh603083").eastmoney[0].indexOf("secid=1.603083") >= 0);
ok("PWA：美股无东财线路", C.quoteUrls("usAAPL").eastmoney.length === 0);


/* ---------- 11) 线路级故障切换：第一条被限流 → 自动用第二条 ---------- */
console.log("\n[线路级故障切换]");
const h4 = makeHarness(
  { code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
    pos: { sh603083: { shares: 100, cost: 175, realized: 0 } }, plans: {}, trade: {}, lastFired: {} },
  (code) => (code === "sh603083" ? aSharePayload() : null),
  { hostFail: ["web.ifzq.gtimg.cn"], codeFor: "sh603083" });
let threw4 = null;
try { h4.run(coreSrc); h4.run(uiSrc); } catch (e) { threw4 = e; }
ok("线路切换场景：脚本无异常", !threw4, threw4 && threw4.message);
await new Promise((r) => setTimeout(r, 400));
ok("线路切换：主线路 501 时仍显示现价 168.51", h4.txt("px") === "168.51", h4.txt("px"));
ok("线路切换：数据完整（均价 169.9）", h4.deep("grid").includes("169.90"), h4.deep("grid"));
ok("线路切换：未误报警告条（不是快照模式）", h4.txt("snapHint") === "", h4.txt("snapHint"));


/* ---------- 12) 源健康统计 ---------- */
console.log("\n[源健康统计]");
ok("页面含源健康行", html.includes("footHealth") && html.includes("源健康"));
const hh = C.bumpSrcHealth({}, "tencent", 1000);
C.bumpSrcHealth(hh, "fail", 5000);
C.bumpSrcHealth(hh, "eastmoney", 120000);
ok("统计：成功/失败计数正确", hh.tencent === 1 && hh.fail === 1 && hh.eastmoney === 1, hh);
ok("统计：恢复后累计不可用 115s", hh.downMs === 115000 && hh.downStart === 0, [hh.downMs, hh.downStart]);
ok("统计：文案含累计不可用", C.srcHealthText(hh).includes("累计不可用"), C.srcHealthText(hh));
ok("渲染：页脚显示源健康", h1.txt("footHealth").includes("源健康"), h1.txt("footHealth"));
ok("渲染：一次成功取数后腾讯计数 +1", /腾讯 1/.test(h1.txt("footHealth")), h1.txt("footHealth"));


/* ---------- 13) 加减仓数量按持仓比例 + 计划支持加仓 + 一键建议 ---------- */
console.log("\n[数量分配 / 加仓计划 / 一键建议]");
ok("核心导出 suggestQtys / suggestPlan", !!(C.suggestQtys && C.suggestPlan));

// 1000 股持仓：减仓应分 200/300/500，而不是一律 100
const q1000 = C.suggestQtys({ shares: 1000 }, null,
  { reduce: [{ price: 110 }, { price: 115 }, { price: 120 }], add: [{ price: 90 }, { price: 85 }] }, "sh603083");
ok("减仓数量按 25%/35%/剩余 分配（200/300/500）",
  q1000.reduce.map((x) => x.qty).join(",") === "200,300,500", q1000.reduce.map((x) => x.qty));
ok("加仓数量按容量 50%/剩余 分配（200/300）",
  q1000.add.map((x) => x.qty).join(",") === "200,300", q1000.add.map((x) => x.qty));
ok("加仓总量不超过容量（500）", q1000.add.reduce((a, b) => a + b.qty, 0) === 500);

// 有仓位上限时，可用容量 = 上限 − 持仓
const qCap = C.suggestQtys({ shares: 100 }, { maxShares: 500 },
  { reduce: [{ price: 110 }, { price: 120 }], add: [{ price: 90 }, { price: 85 }] }, "sh603083");
ok("减仓：只持 1 手时分完即止（100/0）", qCap.reduce.map((x) => x.qty).join(",") === "100,0", qCap.reduce.map((x) => x.qty));
ok("加仓：容量 400 分 200/200", qCap.add.map((x) => x.qty).join(",") === "200,200", qCap.add.map((x) => x.qty));

// suggestPlan：把触发价整理成计划
const refsForPlan = { ok: true,
  reduce: [{ price: 110, why: "均价 +1.2×", qty: 200 }, { price: 115, why: "枢轴 R1", qty: 300 }, { price: 120, why: "前高", qty: 500 }],
  add: [{ price: 90, why: "枢轴 S1", qty: 200 }, { price: 85, why: "前低", qty: 300 }] };
const spTest = C.suggestPlan({ price: 100, high: 105, low: 95, prevClose: 99, vwap: 100, vwapDevPct: 0, volRatio: 1 },
  refsForPlan, { keySup: [95, 90] }, { days: 3 }, { shares: 1000, cost: 96 }, "sh603083");
ok("建议计划：3 个减仓档", spTest.takes.length === 3, spTest.takes.length);
ok("建议计划：2 个加仓档（含股数）", spTest.buys.length === 2 && spTest.buys[0].shares > 0, spTest.buys);
ok("建议计划：1 条止损线且低于现价", spTest.reds.length === 1 && spTest.reds[0].at < 100, spTest.reds);
ok("建议计划：仓位上限按本金/价格取整", spTest.maxShares >= 100 && spTest.maxShares % 100 === 0, spTest.maxShares);
ok("建议计划：levels 汇总用于轮询加速", spTest.levels.length === 6, spTest.levels);

// 表单：加仓字段 + 保存后 plan.buys 有值
h2.byId("fB1lo").value = 90; h2.byId("fB1hi").value = 92;
h2.byId("fB2lo").value = 86; h2.byId("fB2hi").value = 88;
h2.byId("fMax").value = 500;
h2.byId("btnPlanSave").listeners.click[0]();
const savedB = h2.saved().plans.hk06166;
ok("保存后计划含 2 个加仓档", savedB && savedB.buys.length === 2, savedB && savedB.buys);
ok("加仓档带股数（容量 400 → 200/120 取整手）", savedB && savedB.buys[0].shares > 0, savedB && savedB.buys.map((b) => b.shares));
ok("计划摘要显示加仓", h2.txt("planSummary").includes("加仓 90–92"), h2.txt("planSummary"));

// 一键生成建议：点按钮后表单被填充
h2.byId("btnPlanSuggest").listeners.click[0]();
ok("一键建议：减仓1 下沿被填充", h2.byId("fT1lo").value !== "", h2.byId("fT1lo").value);
ok("一键建议：加仓1 下沿被填充", h2.byId("fB1lo").value !== "", h2.byId("fB1lo").value);
ok("一键建议：止损线被填充", h2.byId("fRwarn").value !== "", h2.byId("fRwarn").value);
ok("一键建议：提示文案出现", h2.txt("planSuggestTip").includes("已填入建议"), h2.txt("planSuggestTip"));


/* ---------- 14) 共识评分引擎 / 指标 / 台账 ---------- */
console.log("\n[共识评分引擎与台账]");
ok("核心导出指标与引擎", !!(C.macdCalc && C.kdjCalc && C.volumeState && C.regimeOf && C.scoreSetup && C.ledgerAdd && C.ledgerEval && C.ledgerStats));

// 合成数据：3 天 × 240 根 1 分钟
function synth(days, perDay, drift) {
  const pts = [];
  let price = 100;
  for (let d = 0; d < days; d++) {
    const date = "2026-10-" + String(15 + d).padStart(2, "0");
    for (let i = 0; i < perDay; i++) {
      price += drift + Math.sin(i / 7) * 0.05;
      pts.push({ date, slot: i, hhmm: String(9 + Math.floor(i / 60)).padStart(2, "0") + ":" + String(i % 60).padStart(2, "0"), price, volInc: 100 * (1 + 0.3 * Math.sin(i / 11)), cumVol: 0 });
    }
  }
  return pts;
}
const upPts = synth(3, 240, 0.02);
const flatPts = synth(3, 240, 0.0);

// MACD：上升序列 → 多头且零轴上方
const macdUp = C.macdCalc(upPts.map((p) => p.price));
ok("MACD：上升序列 DIF>DEA 且在零轴上方", macdUp && macdUp.bull && macdUp.aboveZero, macdUp && { dif: macdUp.dif, dea: macdUp.dea });
ok("MACD：字段齐全", macdUp && typeof macdUp.hist === "number" && ["gold", "dead", null].includes(macdUp.cross));

// KDJ：上升序列 K>50
const barsUp = C.buildBars(upPts, 5);
const kdjUp = C.kdjCalc(barsUp);
ok("KDJ：上升序列 K>50 且 K>D", kdjUp && kdjUp.k > 50 && kdjUp.bull, kdjUp && { k: kdjUp.k, d: kdjUp.d, j: kdjUp.j });

// 量价状态
function mkBars(list) { return list.map((x) => ({ o: x[0], h: x[1], l: x[2], c: x[3], v: x[4] })); }
const flat19 = []; for (let i = 0; i < 19; i++) flat19.push([100, 100.5, 99.5, 100, 100]);
const vBreakout = mkBars(flat19.concat([[100, 101, 100, 101, 200]]));
ok("量价：放量突破", C.volumeState(vBreakout) === "breakout", C.volumeState(vBreakout));
const vShrink = mkBars(flat19.concat([[100, 101, 100, 101, 40]]));
ok("量价：缩量新高（警惕）", C.volumeState(vShrink) === "shrinkNewHigh", C.volumeState(vShrink));
const vStall = mkBars(flat19.concat([[100, 101, 99, 99, 300]]));
ok("量价：放量滞涨", C.volumeState(vStall) === "stallHighVol", C.volumeState(vStall));
const vHealthy = mkBars(flat19.concat([[100, 100.5, 99, 99, 40]]));
ok("量价：缩量回调（健康）", C.volumeState(vHealthy) === "healthyPullback", C.volumeState(vHealthy));

// 市场状态
ok("状态：4 周期 +3 → 趋势向上", C.regimeOf({ valid: 4, score: 3 }) === "trendUp", C.regimeOf({ valid: 4, score: 3 }));
ok("状态：方向分歧 → 震荡", C.regimeOf({ valid: 4, score: 1 }) === "chop", C.regimeOf({ valid: 4, score: 1 }));

// 共识评分：上升数据 → 偏多且给出可执行单子
const mpUp = C.multiPeriod(upPts);
const ctxUp = C.threeDayContext(upPts, 3);
const mUp = { price: upPts[upPts.length - 1].price, prevClose: 100, high: 105, low: 95, vwap: upPts[upPts.length - 1].price * 0.995, vwapDevPct: 0.5, volRatio: 1.2 };
const refsUp = C.intradayRefs(mUp, upPts, { shares: 0, cost: 0 }, { code: "sh603083", plan: null });
const spUp = C.scoreSetup(mUp, mpUp, ctxUp, refsUp, { shares: 0, cost: 0 }, null, { code: "sh603083", points: upPts });
ok("评分：上升数据 → ok 且有评分", spUp.ok && spUp.score >= 0 && spUp.score <= 100, spUp.score);
ok("评分：指标覆盖 5/15 分钟（30/60 需更长历史）", !!(spUp.indicators[5] && spUp.indicators[15]), Object.keys(spUp.indicators));
ok("评分：给出理由列表", spUp.reasons.length > 0, spUp.reasons.slice(0, 3));
ok("评分：方向为多或拒绝", spUp.side === "long" || spUp.grade === "noTrade", [spUp.side, spUp.grade]);
ok("评分：等级合法", ["A", "B", "C", "noTrade"].includes(spUp.grade), spUp.grade);
if (spUp.entry) {
  ok("评分：止损 < 入场 < 目标", spUp.stop < spUp.entry.lo && spUp.target > spUp.entry.hi, [spUp.stop, spUp.entry, spUp.target]);
  ok("评分：盈亏比 >= 2 才不否决", spUp.rr >= 2 || spUp.vetoes.some((v) => v.indexOf("盈亏比") >= 0), spUp.rr);
}

// 震荡 → 拒绝交易（直接构造 mp，避免合成数据的巧合）
const mChop = { price: 100, prevClose: 100, high: 101, low: 99, vwap: 100, vwapDevPct: 0, volRatio: 1 };
const spChop = C.scoreSetup(mChop, { valid: 4, score: 0, keyRes: [101], keySup: [99], byPeriod: {} },
  ctxUp, refsUp, { shares: 0, cost: 0 }, null, { code: "sh603083", points: upPts });
ok("评分：震荡区 → 拒绝交易", spChop.grade === "noTrade", spChop.grade);
ok("评分：震荡否决原因明确", spChop.vetoes.some((v) => v.indexOf("震荡") >= 0), spChop.vetoes);

// 追高 → 拒绝
const spChase = C.scoreSetup({ price: 100, prevClose: 99, high: 100, low: 98, vwap: 96.5, vwapDevPct: 3.6, volRatio: 1 },
  { valid: 4, score: 4, keyRes: [], keySup: [99], byPeriod: {} }, ctxUp, refsUp, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: upPts });
ok("评分：距均价过远 → 拒绝（追高）", spChase.grade === "noTrade" && spChase.vetoes.some((v) => v.indexOf("追高") >= 0), spChase.vetoes);

// 空仓时看空 → 拒绝（不做空）
const spNoPos = C.scoreSetup({ price: 100, prevClose: 101, high: 101, low: 99, vwap: 100.5, vwapDevPct: -0.5, volRatio: 1 },
  { valid: 4, score: -4, keyRes: [101], keySup: [95], byPeriod: {} }, ctxUp, refsUp, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: upPts });
ok("评分：空仓看空 → 拒绝（不做空）", spNoPos.grade === "noTrade" && spNoPos.vetoes.some((v) => v.indexOf("无持仓") >= 0), spNoPos.vetoes);

// 台账：记录 → 结算 → 统计
let lg = { records: [] };
const setupWin = { ok: true, grade: "B", side: "long", score: 72, entry: { lo: 100, hi: 100 }, stop: 98.5, target: 103, rr: 2, size: 100 };
C.ledgerAdd(lg, setupWin, "sh603083", 1000);
ok("台账：记录 1 条（open）", lg.records.length === 1 && lg.records[0].status === "open", lg.records[0]);
C.ledgerEval(lg, "sh603083", 103.2, 2000);
ok("台账：到目标 → result=target", lg.records[0].result === "target", lg.records[0].result);
ok("台账：收益 +3%", Math.abs(lg.records[0].retPct - 3) < 1e-6, lg.records[0].retPct);
C.ledgerAdd(lg, { ok: true, grade: "A", side: "long", score: 80, entry: { lo: 100, hi: 100 }, stop: 98, target: 104, rr: 2, size: 100 }, "sh603083", 3000);
C.ledgerEval(lg, "sh603083", 97.5, 4000);
ok("台账：打止损 → result=stop 且收益为负", lg.records[1].result === "stop" && lg.records[1].retPct < 0, [lg.records[1].result, lg.records[1].retPct]);
const stt = C.ledgerStats(lg);
ok("台账：统计 2 笔、胜 1 负 1、胜率 50%", stt.total === 2 && stt.target === 1 && stt.stop === 1 && Math.abs(stt.winRate - 50) < 1e-6, stt);
ok("台账：期望值可算", stt.expectancy != null && typeof stt.expectancy === "number", stt.expectancy);
ok("台账：noTrade 不记录", (function () { const l2 = { records: [] }; C.ledgerAdd(l2, { grade: "noTrade", side: "long" }, "x", 1); return l2.records.length === 0; })());

// 页面渲染：卡片存在且显示
ok("页面含智能信号卡片", html.includes("sigBox") && html.includes("智能信号"));
ok("页面含信号台账卡片", html.includes("ledgerBox") && html.includes("信号台账"));
ok("渲染：智能信号有内容", h1.deep("sigBox").length > 10, h1.deep("sigBox").slice(0, 60));
ok("渲染：台账有内容", h1.deep("ledgerBox").length > 5, h1.deep("ledgerBox").slice(0, 60));


/* ---------- 15) 涨跌停显式规则 ---------- */
console.log("\n[涨跌停规则]");
ok("涨停幅度：主板 10%", C.limitPctOf("sh600519") === 0.10, C.limitPctOf("sh600519"));
ok("涨停幅度：创业板 20%", C.limitPctOf("sz300750") === 0.20, C.limitPctOf("sz300750"));
ok("涨停幅度：科创板 20%", C.limitPctOf("sh688981") === 0.20, C.limitPctOf("sh688981"));
ok("涨停幅度：北交所 30%", C.limitPctOf("bj835185") === 0.30, C.limitPctOf("bj835185"));
ok("涨停幅度：港股/美股无涨跌停", C.limitPctOf("hk06166") === null && C.limitPctOf("usAAPL") === null);

const limUp = C.limitStateOf({ price: 67.22, prevClose: 61.11 }, "sz003021");
ok("封板判定：67.22 = 61.11×1.1 → 涨停", limUp && limUp.atUp && limUp.up === 67.22, limUp);
const limDown = C.limitStateOf({ price: 55.0, prevClose: 61.11 }, "sz003021");
ok("封板判定：55.00 = 61.11×0.9 → 跌停", limDown && limDown.atDown && limDown.down === 55.0, limDown);
ok("封板判定：未封板", C.limitStateOf({ price: 64.0, prevClose: 61.11 }, "sz003021").atUp === false);

// 用 003021 的真实行情结构跑一遍：涨停 + 强多头证据 → 仍然拒绝
const limPts = synth(1, 193, 0.04);
const limMp = C.multiPeriod(limPts);
const limM = { price: 67.22, prevClose: 61.11, high: 67.22, low: 59.52, vwap: 63.54, vwapDevPct: 5.79, volRatio: 0.26 };
const limRefs = C.intradayRefs(limM, limPts, { shares: 0, cost: 0 }, { code: "sz003021", plan: null });
const limMp2 = { valid: 4, score: 4, bias: "强多", keyRes: [68.5, 69.5], keySup: [64.4, 63.5], byPeriod: {} };
const limSp = C.scoreSetup(limM, limMp2, null, limRefs, { shares: 0, cost: 0 }, null, { code: "sz003021", points: limPts });
ok("涨停 + 多头：等级 = 不交易", limSp.grade === "noTrade", limSp.grade);
ok("涨停：否决原因出现『当日无上行空间』", limSp.vetoes.some((v) => v.indexOf("当日无上行空间") >= 0), limSp.vetoes);
ok("涨停：限价信息随信号返回", limSp.limit && limSp.limit.atUp === true, limSp.limit);


/* ---------- 16) 洗盘 / 出货证据检测 ---------- */
console.log("\n[洗盘/出货检测]");
ok("导出 washoutDetect", typeof C.washoutDetect === "function");
ok("数据不足 → ok=false", C.washoutDetect({ price: 100, prevClose: 100, vwap: 100 }, [], null, null, "sh600418", {}).ok === false);

// 出货样本：放量下跌、全天在均价下方、贴日内低、尾盘放量下杀
const distPts = [];
for (let i = 0; i < 100; i++) distPts.push({ date: "2026-10-16", slot: i, price: 100 + Math.sin(i) * 0.02, volInc: 300 });
for (let i = 0; i < 200; i++) distPts.push({ date: "2026-10-19", slot: i, price: 100 - i * 0.02, volInc: i >= 170 ? 600 : 400 });
const distM = { price: 96, prevClose: 100, high: 100.2, low: 96, vwap: 98.5, vwapDevPct: -2.5 };
const wDist = C.washoutDetect(distM, distPts, { valid: 3, score: -3, keySup: [95], keyRes: [97] }, null, "sh600418", {});
ok("出货样本 → 倾向出货", wDist.ok && wDist.verdict === "distribution", [wDist.verdict, wDist.summary]);
ok("出货样本：出货特征计数 > 洗盘特征", wDist.dist > wDist.wash, [wDist.wash, wDist.dist]);
ok("出货样本：关键位返回支撑/压力", wDist.support != null && wDist.resistance != null, [wDist.support, wDist.resistance]);

// 洗盘样本：缩量下探后放量收回、多数时间在均价上方、尾盘回拉
const washPts = [];
for (let i = 0; i < 200; i++) washPts.push({ date: "2026-10-16", slot: i, price: 100, volInc: 400 });
for (let i = 0; i < 40; i++) washPts.push({ date: "2026-10-19", slot: i, price: 100 - i * 0.02, volInc: 60 });
for (let i = 40; i < 200; i++) {
  const t = (i - 40) / 159;
  washPts.push({ date: "2026-10-19", slot: i, price: 99.2 + t * 1.1, volInc: i >= 170 ? 350 : 250 });
}
const washM = { price: 100.3, prevClose: 100, high: 100.3, low: 99.2, vwap: 99.5, vwapDevPct: 0.8 };
const wWash = C.washoutDetect(washM, washPts, { valid: 3, score: 2, keySup: [99.4], keyRes: [100.6] }, null, "sh600418", {});
ok("洗盘样本 → 倾向洗盘", wWash.ok && wWash.verdict === "washout", [wWash.verdict, wWash.summary]);
ok("洗盘样本：洗盘特征计数 > 出货特征", wWash.wash > wWash.dist, [wWash.wash, wWash.dist]);

// 接入共识评分：出货特征明显 → 否决做多
const washRefs = C.intradayRefs(distM, distPts, { shares: 0, cost: 0 }, { code: "sh600418", plan: null });
const spDist = C.scoreSetup(distM, { valid: 4, score: 4, bias: "强多", keyRes: [97], keySup: [95], byPeriod: {} }, null,
  washRefs, { shares: 0, cost: 0 }, null, { code: "sh600418", points: distPts });
ok("评分：出货特征 → 一票否决『不做多』", spDist.vetoes.some((v) => v.indexOf("出货特征明显") >= 0), spDist.vetoes);
ok("评分：返回 wash 检测结果", !!spDist.wash && spDist.wash.verdict === "distribution", spDist.wash && spDist.wash.verdict);

// 页面渲染
ok("页面含洗盘/出货检测卡片", html.includes("washBox") && html.includes("洗盘 / 出货检测"));
ok("渲染：洗盘/出货卡片有内容", h1.deep("washBox").length > 10, h1.deep("washBox").slice(0, 60));


/* ---------- 17) 日线 / 盘口 / ATR / 大盘 RS ---------- */
console.log("\n[日线/盘口/ATR/大盘]");
ok("导出四个新函数", !!(C.parseTencentKline && C.dailyTrend && C.atrCalc && C.orderBookStats));

const kjson = { data: { sh600418: { day: [
  ["2026-10-15", "22.00", "21.50", "22.10", "21.40", "1000"],
  ["2026-10-16", "21.60", "22.37", "22.50", "21.55", "1200"],
  ["2026-10-19", "23.00", "21.98", "23.60", "21.90", "1884514"]
] } } };
const kl = C.parseTencentKline(kjson, "sh600418");
ok("日K解析：3 根，字段对（收/高/低/量）", kl.ok && kl.bars.length === 3 &&
  kl.bars[2].c === 21.98 && kl.bars[2].h === 23.6 && kl.bars[2].l === 21.9 && kl.bars[2].v === 1884514, kl.bars[2]);

function mkDaily(n, step) {
  const arr = [];
  let p = 100;
  for (let i = 0; i < n; i++) {
    p += step;
    arr.push({ date: "2026-01-" + String((i % 28) + 1).padStart(2, "0"), o: p, c: p, h: p + 0.5, l: p - 0.5, v: 1000 });
  }
  return arr;
}
const dyUp = C.dailyTrend(mkDaily(80, 0.2));
ok("日线：上升 → 趋势向上", dyUp.ok && dyUp.trend === "up", [dyUp.trend, dyUp.ma20 && dyUp.ma20.toFixed(2)]);
const dyDown = C.dailyTrend(mkDaily(80, -0.2));
ok("日线：下跌 → 趋势向下", dyDown.ok && dyDown.trend === "down", dyDown.trend);
ok("日线：返回 20/60 日高低与 MACD/KDJ", dyUp.high20 != null && dyUp.high60 != null && !!dyUp.macd && !!dyUp.kdj);

const atrBars = [];
for (let i = 0; i < 20; i++) atrBars.push({ o: 100, c: 100, h: 101, l: 99, v: 100 });
ok("ATR：区间 2 的横盘 → ATR=2", Math.abs(C.atrCalc(atrBars, 14) - 2) < 1e-9, C.atrCalc(atrBars, 14));

const obQuote = {
  outer: 1200, inner: 1000,
  bids: [{ p: 21.97, v: 300 }, { p: 21.96, v: 200 }, { p: 21.95, v: 100 }, { p: 21.94, v: 100 }, { p: 21.93, v: 100 }],
  asks: [{ p: 21.98, v: 100 }, { p: 21.99, v: 100 }, { p: 22.0, v: 200 }, { p: 22.01, v: 100 }, { p: 22.02, v: 100 }],
  turnoverRate: 8.36, limitUp: 24.61, limitDown: 20.13
};
const ob = C.orderBookStats(obQuote);
ok("盘口：委比计算（买 800 vs 卖 600 → +14.3%）", ob.ok && Math.abs(ob.imbalance - 14.2857) < 0.01, ob.imbalance);
ok("盘口：外/内盘比 1.2", Math.abs(ob.buySellRatio - 1.2) < 1e-9, ob.buySellRatio);
ok("盘口：换手率与涨跌停价", ob.turnoverRate === 8.36 && ob.limitUp === 24.61 && ob.limitDown === 20.13, ob);

// 集成：日线向下 → 否决做多
const bullPts = synth(3, 240, 0.03);
const bullM = { price: bullPts[bullPts.length - 1].price, prevClose: 100, high: 110, low: 95, vwap: 105, vwapDevPct: 0.5, volRatio: 1.1 };
const bullRefs = C.intradayRefs(bullM, bullPts, { shares: 0, cost: 0 }, { code: "sh603083", plan: null });
const bullMp = C.multiPeriod(bullPts);
const spDailyDown = C.scoreSetup(bullM, bullMp, null, bullRefs, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: bullPts, daily: dyDown });
ok("集成：日线向下 → 否决『不逆势做多』", spDailyDown.vetoes.some((v) => v.indexOf("不逆势做多") >= 0), spDailyDown.vetoes);
const spDailyUp = C.scoreSetup(bullM, bullMp, null, bullRefs, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: bullPts, daily: dyUp });
ok("集成：日线向上 → 理由含『日线趋势向上』", spDailyUp.reasons.some((r) => r.indexOf("日线趋势向上") >= 0), spDailyUp.reasons.slice(0, 6));

// ATR 止损模式
ok("集成：ATR 止损模式生效", spDailyUp.stopMode === "15分ATR×1.5" || spDailyUp.stopMode === "5分ATR×2.5", spDailyUp.stopMode);
ok("集成：ATR 数值返回", spDailyUp.atr && spDailyUp.atr.atr > 0, spDailyUp.atr);
if (spDailyUp.entry && spDailyUp.stop != null) {
  const mid = (spDailyUp.entry.lo + spDailyUp.entry.hi) / 2;
  const d = Math.abs(spDailyUp.stop / mid - 1) * 100;
  ok("集成：止损距离被限制在 0.8%–6%", d >= 0.79 && d <= 6.01, d.toFixed(2) + "%");
}

// 盘口与大权重接入：委比强 + 大盘弱
const spBook = C.scoreSetup(bullM, bullMp, null, bullRefs, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: bullPts, order: ob, stockPct: 1.2, indexPct: -0.5 });
ok("集成：委比/大盘 RS 进入理由", spBook.reasons.some((r) => r.indexOf("委比") >= 0) || spBook.reasons.some((r) => r.indexOf("强于大盘") >= 0), spBook.reasons.slice(0, 8));

ok("页面含日线/盘口/大盘卡片", html.includes("macroBox") && html.includes("日线 / 盘口 / 大盘"));


/* ---------- 18) 14:57 尾盘观察池（今日特征，非预测） ---------- */
console.log("\n[尾盘观察池]");
ok("导出观察池函数", !!(C.poolWindow && C.rankPoolCandidates && C.parseBatchSnapshot && C.poolHitStats));
const pwin = C.poolWindow(new Date(2026, 9, 19, 14, 57, 0));
ok("时间窗口：14:57 在窗口内", pwin.inWindow === true, pwin);
ok("时间窗口：10:00 不在窗口内", C.poolWindow(new Date(2026, 9, 19, 10, 0, 0)).inWindow === false);

const mk = (code, name, price, chg, hi, lo, vr, to, flow, fp) => ({ code, name, price, chgPct: chg, high: hi, low: lo, volRatio: vr, turnover: to, flowAmt: flow, flowPct: fp });
const lists = {
  up: [mk("sz301119", "A股一号", 34.31, 20.01, 34.31, 26.86, 1.37, 6.47, 36709191, 15.57)],
  vr: [mk("sz002889", "量比王", 12.0, 4.0, 12.1, 11.0, 11.45, 20.45, 28223738, 3.1)],
  turn: [mk("sh600825", "换手王", 8.0, 1.85, 8.5, 7.6, 10.98, 25.26, -1374617184, -8.0)],
  flow: [
    mk("sh600487", "资金王", 22.0, 5.0, 22.2, 20.5, 2.0, 8.18, 1968815728, 12.0),
    mk("sz300502", "资金次", 95.0, 3.0, 96.0, 92.0, 1.5, 2.59, 841737536, 9.0)
  ]
};
const ranked = C.rankPoolCandidates(lists, { limit: 10 });
ok("观察池：防透支版只保留温和/健康票（涨停、接近上限、换手过热、净流出都被剔除）", ranked.ok && ranked.picks.length === 1, ranked.picks.map((p) => [p.code, p.score]));
ok("观察池：按分数降序", ranked.picks.every((p, i, arr) => i === 0 || arr[i - 1].score >= p.score), ranked.picks.map((p) => p.score));
const first = ranked.picks[0];
ok("观察池：+5.0% 主板超上限被剔除，300502 排第一", first.code === "sz300502", first.code + " " + first.score);
ok("观察池：超上限（主板≥5%）不进池", !ranked.picks.some((p) => p.code === "sh600487"), ranked.picks.map((p) => [p.code, p.chgPct]));
ok("观察池：涨停股被直接剔除", !ranked.picks.some((p) => p.code === "sz301119"), ranked.picks.map((p) => p.code));
ok("观察池：目标区间随板块（主板5/创业8）", ranked.picks.every((p) => p.targetBand === 5 || p.targetBand === 8), ranked.picks.map((p) => [p.code, p.targetBand]));
ok("观察池：主力净流出被直接剔除", !ranked.picks.some((p) => p.code === "sh600825"));
ok("观察池：空数据 → ok=false", C.rankPoolCandidates({}, {}).ok === false);
ok("新浪榜单解析", (function () {
  const txt = JSON.stringify([{ symbol: "sz301119", code: "301119", name: "正强股份", trade: "34.310", changepercent: 20.01, high: "34.310", low: "26.860", turnoverratio: 6.47 },
    { symbol: "sh600183", code: "600183", name: "生益科技", trade: "42.10", changepercent: 5.12, high: "42.50", low: "39.80", turnoverratio: 3.2 }]);
  const r = C.parseSinaRank(txt);
  return r.length === 2 && r[1].code === "sh600183" && Math.abs(r[1].chgPct - 5.12) < 1e-9 && r[1].volRatio === null;
})());

// 目标涨跌幅：主板 ±5%、双创 ±8%、ST ±2.5%
ok("目标：主板 5%", C.poolTargetOf("sh600519", "贵州茅台").target === 5, C.poolTargetOf("sh600519", "贵州茅台"));
ok("目标：创业板 8%", C.poolTargetOf("sz300750", "宁德时代").target === 8, C.poolTargetOf("sz300750", "宁德时代"));
ok("目标：科创板 8%", C.poolTargetOf("sh688981", "中芯国际").target === 8);
ok("目标：ST 股 2.5%", C.poolTargetOf("sh600xxx", "*ST某某").target === 2.5, C.poolTargetOf("sh600xxx", "*ST某某"));

// 跌停/涨停剔除 + 跌幅入选
const mkP = (code, name, chg, price, hi, lo, vr, to, flow, fp) => ({ code, name, price, chgPct: chg, high: hi, low: lo, volRatio: vr, turnover: to, flowAmt: flow, flowPct: fp });
const edge = C.rankPoolCandidates({
  up: [mkP("sh600001", "涨停股", 10.0, 20, 20, 18, 2, 5, 1e8, 8), mkP("sh600002", "跌停股", -10.0, 16, 18, 16, 2, 5, 1e8, 8),
       mkP("sh600004", "超上限", 5.1, 20, 20.5, 19, 2, 5, 1e8, 8)],
  down: [mkP("sh600003", "回调股", -3.5, 20.6, 21, 18.5, 1.8, 4, 8e7, 7)]
}, { limit: 10 });
ok("剔除：涨停/跌停/超上限都不进池", edge.picks.length === 1 && edge.picks[0].code === "sh600003", edge.picks.map((p) => p.code));
ok("双创 +6.5% 温和上涨可入选", (function () { const r = C.rankPoolCandidates({ up: [mkP("sz300001", "双创内", 6.5, 20, 20.2, 18, 1.5, 4, 9e7, 8)] }, { limit: 5 }); return r.picks.length === 1 && r.picks[0].capPct === 8; })());
ok("双创 +7.9% 接近上限（≥90%）被剔除", C.rankPoolCandidates({ up: [mkP("sz300002", "双创超", 7.9, 20, 20.2, 18, 2, 5, 9e7, 8)] }, { limit: 5 }).picks.length === 0);
ok("双创 +8.1% 超上限被剔除", C.rankPoolCandidates({ up: [mkP("sz300003", "双创超2", 8.1, 20, 20.2, 18, 2, 5, 9e7, 8)] }, { limit: 5 }).picks.length === 0);
ok("跌幅 -3.5%：标记为回调型", edge.picks[0].dir === "down" && edge.picks[0].reasons.some((r) => r.indexOf("回调型") >= 0), edge.picks[0].reasons);

const batch = 'v_sh600487="1~\u8d44\u91d1\u738b~600487~22.00~21.00~21.50~1.0~0~0~21.99~100~21.98~100~0~0~0~0~0~0~22.01~100~22.02~100~0~0~0~0~0~0~20261019150000~1.00~5.00~22.20~20.50~22.00/1/2~1~2~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0";\nv_sz300502="1~\u8d44\u91d1\u6b21~300502~94.00~95.00~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0~0";';
const quotes = C.parseBatchSnapshot(batch);
ok("批量快照：解析出 2 只", Object.keys(quotes).length === 2, Object.keys(quotes));
ok("批量快照：涨跌计算（21→22 = +4.76%）", Math.abs(quotes.sh600487.chgPct - 4.7619) < 0.01, quotes.sh600487.chgPct);
const recs = [{ code: "600487", fullCode: "sh600487", name: "资金王" }, { code: "300502", fullCode: "sz300502", name: "资金次" }];
const hits = C.poolHitStats(recs, quotes);
ok("命中统计：1 涨 1 跌 → 命中率 50%", hits.n === 2 && Math.abs(hits.hitRate - 50) < 1e-9 && hits.up === 1 && hits.down === 1, hits);
ok("页面含观察池卡片", html.includes("poolBox") && html.includes("尾盘观察池"));


/* ---------- 19) 观察池历史列表 ---------- */
console.log("\n[观察池历史列表]");
ok("导出 poolHistoryLines", typeof C.poolHistoryLines === "function");
const histPools = [
  { date: "2026-12-29", picks: [{ code: "sh600183", name: "生益科技", chgPct: 2.64, volRatio: 1.2, turnover: 2.4, flowAmt: 645000000, score: 14, reasons: ["温和上涨"], risks: [] }, { code: "sh600522", name: "中天科技", chgPct: 5.41, volRatio: 1.6, turnover: 4.8, flowAmt: 445000000, score: 14, reasons: ["主力净流入"], risks: [] }],
    verify: { stats: { n: 2, up: 1, down: 1, avgPct: 0.5, hitRate: 50, rows: [{ code: "sh600183", name: "生益科技", chgPct: 2.1 }, { code: "sh600522", name: "中天科技", chgPct: -1.1 }] } } },
  { date: "2026-12-30", picks: [{ code: "sh603019", name: "中科曙光", chgPct: 4.94, volRatio: 1.5, turnover: 2.8, flowAmt: 174000000, score: 17, reasons: ["收在日内高位"], risks: [] }] }
];
const histLines = C.poolHistoryLines(histPools, 10);
ok("历史：2 天且按日期倒序", histLines.length === 2 && histLines[0].date === "2026-12-30", histLines.map((x) => x.date));
ok("历史：已验证行含次日统计", histLines[1].verified && histLines[1].text.indexOf("次日开盘 1/2 上涨") >= 0 && histLines[1].text.indexOf("+0.50%") >= 0, histLines[1].text);
ok("历史：已验证行含个股明细", histLines[1].per.indexOf("生益科技 +2.1%") >= 0, histLines[1].per);
ok("历史：待验证行标注", histLines[0].verified === false && histLines[0].text.indexOf("待次日验证") >= 0, histLines[0].text);
const zeroPools = [{ date: "2026-12-30", picks: [], abstain: true, abstainReason: "没有通过策略硬过滤的候选" }];
const zeroLine = C.poolHistoryLines(zeroPools, 10)[0];
ok("历史：0 只弃权不再冒称待次日验证", zeroLine.text.indexOf("弃权") >= 0 && zeroLine.text.indexOf("待次日验证") < 0 && zeroLine.empty === true, zeroLine.text);
ok("导出 poolHistoryRows", typeof C.poolHistoryRows === "function");
const gapRows = C.poolHistoryRows(histPools.concat(zeroPools), 10, "2026-12-31");
ok("历史：补齐最近 10 个交易日（缺日也列出）", gapRows.length === 10 && gapRows[0].date === "2026-12-31" && gapRows[0].missing === true && gapRows.some((r) => r.date === "2026-12-21" && r.missing === true), gapRows.map((x) => x.text));
ok("历史：今日未生成/历史未采集分别标注", gapRows[0].text.indexOf("今日未生成") >= 0 && gapRows.find((r) => r.date === "2026-12-21").text.indexOf("未采集") >= 0, gapRows[0].text);
ok("观察池热点增强：概念热点 + 近期热点行业加权 + UI 文案",
  html.includes("fetchHotBoardList") && html.includes("hotRank") && html.includes("hotInd") &&
  html.includes("近期热点（今日强度）") && html.includes("hot: hot, hotAt: Date.now()"));
ok("次日验证：空样本也写 verify，顺序处理后续池",
  html.includes("empty: !stats.n") && html.includes("var queue = pend.slice(0, 8)") && html.includes("p.verify.empty"));
ok("页面含清空历史按钮", html.includes("btnPoolClear") && html.includes("观察池历史"));

// 渲染：带历史的池子
const h5 = makeHarness(
  { code: "sh600418", watch: ["sh600418"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {},
    ledger: { records: [] }, pools: histPools },
  () => null, { snapshotOnly: false });
let threw5 = null;
try { h5.run(coreSrc); h5.run(uiSrc); } catch (e) { threw5 = e; }
ok("渲染：历史场景无异常", !threw5, threw5 && threw5.message);
await new Promise((r) => setTimeout(r, 200));
ok("渲染：出现『观察池历史』", h5.deep("poolBox").indexOf("观察池历史") >= 0, h5.deep("poolBox").slice(0, 120));
ok("渲染：历史含次日统计文案", h5.deep("poolBox").indexOf("次日开盘 1/2 上涨") >= 0, h5.deep("poolBox").slice(0, 300));


/* ---------- 20) 台账分股标识 ---------- */
console.log("\n[台账分股标识]");
const lg2 = { records: [] };
C.ledgerAdd(lg2, { ok: true, grade: "B", side: "long", score: 70, entry: { lo: 100, hi: 100 }, stop: 98, target: 103, rr: 2.5, size: 100 }, "sh603083", 1000, "剑桥科技");
ok("台账：记录带股票名", lg2.records[0].name === "剑桥科技", lg2.records[0].name);
C.ledgerAdd(lg2, { ok: true, grade: "A", side: "long", score: 80, entry: { lo: 84, hi: 84 }, stop: 83, target: 86, rr: 2, size: 200 }, "hk06166", 2000, "腾讯控股");
C.ledgerEval(lg2, "sh603083", 103.5, 3000);
C.ledgerEval(lg2, "hk06166", 82.5, 4000);
const stt2 = C.ledgerStats(lg2);
ok("台账：byCode 按股票分组", Object.keys(stt2.byCode).length === 2 && stt2.byCode.sh603083.name === "剑桥科技" && stt2.byCode.hk06166.n === 1, Object.keys(stt2.byCode));
ok("台账：分股统计累计为负（06166 亏）", stt2.byCode.hk06166.exp < 0, stt2.byCode.hk06166);

// 渲染：两笔不同股票的记录
const h6 = makeHarness(
  { code: "sz300607", watch: ["sz300607"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {},
    pools: [], srcStats: null,
    ledger: { records: [
      { id: "1", ts: 1760920000000, code: "hk06166", name: "腾讯控股", side: "long", grade: "B", score: 70,
        entry: 84.47, stop: 83.44, target: 87.42, rr: 1.9, size: 50, status: "closed", result: "stop", retPct: -1.23 },
      { id: "2", ts: 1760921000000, code: "sz300607", name: "拓斯达", side: "long", grade: "A", score: 82,
        entry: 27.5, stop: 27.1, target: 28.4, rr: 2.2, size: 300, status: "open", result: null, retPct: null }
    ] } },
  () => null, { snapshotOnly: false });
let threw6 = null;
try { h6.run(coreSrc); h6.run(uiSrc); } catch (e) { threw6 = e; }
ok("渲染：台账场景无异常", !threw6, threw6 && threw6.message);
await new Promise((r) => setTimeout(r, 250));
const ledTxt = h6.deep("ledgerBox");
ok("渲染：台账显示股票代码（06166.HK）", ledTxt.indexOf("06166.HK") >= 0, ledTxt.slice(0, 160));
ok("渲染：台账显示股票名（腾讯控股/拓斯达）", ledTxt.indexOf("腾讯控股") >= 0 && ledTxt.indexOf("拓斯达") >= 0, ledTxt.slice(0, 200));
ok("渲染：多股票时出现分股统计", ledTxt.indexOf("分股统计") >= 0, ledTxt.slice(0, 300));


/* ---------- 21) 计划生成升级：ATR 止损 / 日线关键位 / 风险预算 / 本金 ---------- */
console.log("\n[计划生成升级]");
const planPts = synth(3, 240, 0.02);
const planM = { price: 100, prevClose: 100, high: 103, low: 98, vwap: 100.5, vwapDevPct: 0.5, volRatio: 1.1 };
const planRefs = C.intradayRefs(planM, planPts, { shares: 0, cost: 0 }, { code: "sh603083", plan: null });
const planMp = C.multiPeriod(planPts);

const spBase = C.suggestPlan(planM, planRefs, planMp, null, { shares: 0, cost: 0 }, "sh603083", { points: planPts });
ok("计划：ATR 止损模式生效", (spBase.stopMode || "").indexOf("ATR") >= 0 && spBase.atr > 0, [spBase.stopMode, spBase.atr]);
ok("计划：止损低于现价", spBase.reds[0].at < 100, spBase.reds[0].at);
ok("计划：返回满仓与预算两个上限", spBase.fullPos > 0 && spBase.riskCap >= 0, [spBase.fullPos, spBase.riskCap]);
ok("计划：仓位上限 = min(满仓, 预算)", spBase.maxShares === Math.min(spBase.fullPos, spBase.riskCap), [spBase.maxShares, spBase.fullPos, spBase.riskCap]);

// 本金参数
const spCap = C.suggestPlan(planM, planRefs, planMp, null, { shares: 0, cost: 0 }, "sh603083", { points: planPts, capital: 50000 });
ok("计划：本金 5 万时满仓上限 = 500 股", spCap.fullPos === 500, spCap.fullPos);
ok("计划：本金变大 → 满仓上限变大", spCap.fullPos > spBase.fullPos, [spCap.fullPos, spBase.fullPos]);

// 预算反推
const spTiny = C.suggestPlan(planM, planRefs, planMp, null, { shares: 0, cost: 0 }, "sh603083", { points: planPts, budget: 100 });
ok("计划：预算 100 元 → 允许仓位 0 股", spTiny.riskCap === 0 && spTiny.maxShares === 0, [spTiny.riskCap, spTiny.maxShares]);

// 日线关键位并入减仓档
const dyPlan = { ok: true, ma20: 105, ma60: 108, high20: 106, high60: 112, low20: 95, low60: 90, trend: "flat" };
const spDaily = C.suggestPlan(planM, planRefs, planMp, null, { shares: 1000, cost: 96 }, "sh603083", { points: planPts, daily: dyPlan });
const whys = spDaily.takes.map((t) => t.why).join(",");
ok("计划：日线关键位进入减仓档", whys.indexOf("日线") >= 0 || whys.indexOf("20日") >= 0 || whys.indexOf("60日") >= 0, whys);

// scoreSetup 使用本金参数
const tinyCapSp = C.scoreSetup(planM, planMp, null, planRefs, { shares: 0, cost: 0 }, null,
  { code: "sh603083", points: planPts, capital: 1000 });
ok("评分：本金过小 → 仓位 0 且否决", tinyCapSp.size === 0 && tinyCapSp.vetoes.some((v) => v.indexOf("仓位不足") >= 0 || v.indexOf("1 手") >= 0), [tinyCapSp.size, tinyCapSp.vetoes]);


/* ---------- 22) 每日简报（盘前 / 午间 / 盘后） ---------- */
console.log("\n[每日简报]");
ok("导出简报函数", !!(C.buildBrief && C.sessionPhase && C.briefDeadlines && C.segmentStats && C.prevDailyBar));
const phPre = C.sessionPhase(new Date(2026, 9, 20, 8, 0, 0), "sz300607");
const phSes = C.sessionPhase(new Date(2026, 9, 20, 10, 0, 0), "sz300607");
const phMid = C.sessionPhase(new Date(2026, 9, 20, 11, 32, 0), "sz300607");
const phPost = C.sessionPhase(new Date(2026, 9, 20, 15, 5, 0), "sz300607");
ok("阶段：08:00 → 开盘前", phPre.phase === "preopen", phPre.phase);
ok("阶段：10:00 → 盘中", phSes.phase === "session", phSes.phase);
ok("阶段：11:32 → 午间", phMid.phase === "midday", phMid.phase);
ok("阶段：15:05 → 盘后", phPost.phase === "postclose", phPost.phase);
ok("阶段：港股 12:30 → 午间", C.sessionPhase(new Date(2026, 9, 20, 12, 30, 0), "hk06166").phase === "midday");
ok("阶段：美股不支持", C.sessionPhase(new Date(2026, 9, 20, 10, 0, 0), "usAAPL").ok === false);

// 分钟点构造：上午 120 点，价格从 100 涨到 104
const bPts = [];
for (let i = 0; i < 240; i++) bPts.push({ date: C.todayStr(), slot: i, price: 100 + i * 0.0167, volInc: 100 + (i % 3) * 20 });
const segM = C.segmentStats(bPts, 0, 119);
ok("区间统计：上午高低/均价/量", segM.n === 120 && segM.hi > 101.5 && segM.lo >= 99.9 && segM.vwap > 100.5, [segM.n, segM.hi, segM.lo, segM.vwap]);

const today = C.todayStr();
const yBar = { date: "2026-10-19", o: 100, h: 105, l: 98, c: 102, v: 1000 };
const tBar = { date: today, o: 102, h: 104, l: 101, c: 103, v: 800 };
const dailyB = { ok: true, trend: "down", ma20: 95, ma60: 100, low20: 80, high20: 110, low60: 70, high60: 120,
  macd: { cross: "dead", bull: false }, kdj: { zone: "mid" }, lastBars: [yBar, tBar], note: "" };
ok("昨日日线：取今天之前最后一根", (function () { const b = C.prevDailyBar(dailyB, today); return b && b.date === "2026-10-19" && b.c === 102; })());

const preB = C.buildBrief("preopen", { code: "sz300607", daily: dailyB, points: bPts, m: { price: 103, changePct: 1.0 } });
ok("盘前简报：生成成功且有内容", preB.ok && preB.summary.length > 5 && preB.lines.length >= 2, preB.summary);
ok("盘前简报：给出支撑与压力", preB.levels.sup.length > 0 && preB.levels.res.length > 0, [preB.levels.sup, preB.levels.res]);
ok("盘前简报：有条件化动作", preB.actions.length >= 3 && preB.actions.every((a) => a.cond && a.act), preB.actions.length);
ok("盘前简报：空头趋势提示反弹减仓", preB.actions.some((a) => a.act.indexOf("减仓") >= 0), preB.actions);

const midB = C.buildBrief("midday", { code: "sz300607", m: { price: 103.9, changePct: 3.9, prevClose: 100, turnover: 5e8 }, points: bPts, indexPct: 0.3 });
ok("午间简报：含上午涨跌与位置", midB.ok && midB.summary.indexOf("上午") >= 0, midB.summary);
ok("午间简报：含下午方向动作", midB.actions.length >= 2 && midB.actions.some((a) => a.cond.indexOf("13:00") >= 0 || a.cond.indexOf("14:30") >= 0), midB.actions);

const postB = C.buildBrief("postclose", { code: "sz300607", m: { price: 103.9, changePct: 3.9, prevClose: 100, turnover: 9e8 },
  daily: dailyB, points: bPts,
  wash: { ok: true, summary: "洗盘特征 3/5 · 出货特征 1/5 → 倾向洗盘" },
  setup: { ok: true, grade: "noTrade", score: 48, vetoes: ["震荡区：不交易"] },
  atr: 0.5, ledger: { today: "今日信号 1 条" } });
ok("盘后简报：含今日涨跌与收盘位置", postB.ok && postB.summary.indexOf("今日") >= 0, postB.summary);
ok("盘后简报：含系统评分/洗盘结论", postB.lines.some((l) => l.v.indexOf("倾向洗盘") >= 0) && postB.lines.some((l) => l.k === "系统评分"), postB.lines);
ok("盘后简报：给出明日动作", postB.actions.length >= 3 && postB.actions.some((a) => a.act.indexOf("减仓") >= 0 || a.act.indexOf("低吸") >= 0), postB.actions);
ok("盘后简报：带风险管理提示", postB.risks.length > 0, postB.risks);
ok("每日简报卡片已删除", !html.includes("<b>每日简报</b>"));


/* ---------- 23) 简报按股票隔离 ---------- */
console.log("\n[简报按股票隔离]");
ok("导出 briefKey", typeof C.briefKey === "function");
ok("briefKey = 日期 + 代码", C.briefKey("2026-10-20", "sz300607") === "2026-10-20 sz300607", C.briefKey("2026-10-20", "sz300607"));

const todayK = C.todayStr();
const briefA = { ok: true, kind: "preopen", title: "盘前", summary: "AA股数据", lines: [], levels: { sup: [], res: [] }, actions: [], risks: [] };
const briefB = { ok: true, kind: "preopen", title: "盘前", summary: "BB股数据", lines: [], levels: { sup: [], res: [] }, actions: [], risks: [] };
const seededBriefs = {};
seededBriefs[C.briefKey(todayK, "sz300607")] = { preopen: { at: Date.now(), brief: briefA } };
seededBriefs[C.briefKey(todayK, "sh600418")] = { preopen: { at: Date.now(), brief: briefB } };
seededBriefs[todayK] = { preopen: { at: Date.now(), brief: briefB } };   // 旧格式（应被清理/忽略）

const h7 = makeHarness(
  { code: "sz300607", watch: ["sz300607", "sh600418"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {},
    pools: [], srcStats: null, ledger: { records: [] }, capital: {}, briefs: seededBriefs },
  () => null, { snapshotOnly: false });
let threw7 = null;
try { h7.run(coreSrc); h7.run(uiSrc); } catch (e) { threw7 = e; }
ok("渲染：简报隔离场景无异常", !threw7, threw7 && threw7.message);
await new Promise((r) => setTimeout(r, 250));
ok("简报卡片已删除（不再渲染简报 DOM）", h7.deep("briefBox") === "", h7.deep("briefBox").slice(0, 80));
ok("渲染：旧格式键被清理", (function () { const saved = h7.saved(); const keys = Object.keys(saved.briefs || {}); return keys.indexOf(todayK) < 0; })());


/* ---------- 24) 简报时间点：按市场（开市前5分钟 / 收市后2分钟） ---------- */
console.log("\n[简报时间点]");
const dlCn = C.briefDeadlines("sz300607");
ok("A股：竞价前 09:10 / 午间 11:32 / 盘后 15:02",
  dlCn.preopen === 9 * 60 + 10 && dlCn.midday === 11 * 60 + 32 && dlCn.postclose === 15 * 60 + 2, dlCn);
const dlHk = C.briefDeadlines("hk06166");
ok("港股：竞价前 08:55 / 午间 12:02 / 盘后 16:02",
  dlHk.preopen === 9 * 60 - 5 && dlHk.midday === 12 * 60 + 2 && dlHk.postclose === 16 * 60 + 2, dlHk);
ok("A股 11:31 仍在盘中（未到午间）", C.sessionPhase(new Date(2026, 9, 20, 11, 31), "sz300607").phase === "session");
ok("A股 11:32 → 午间", C.sessionPhase(new Date(2026, 9, 20, 11, 32), "sz300607").phase === "midday");
ok("港股 12:01 仍在盘中", C.sessionPhase(new Date(2026, 9, 20, 12, 1), "hk06166").phase === "session");
ok("港股 12:03 → 午间", C.sessionPhase(new Date(2026, 9, 20, 12, 3), "hk06166").phase === "midday");
ok("港股 16:03 → 盘后", C.sessionPhase(new Date(2026, 9, 20, 16, 3), "hk06166").phase === "postclose");
ok("A股 15:03 → 盘后", C.sessionPhase(new Date(2026, 9, 20, 15, 3), "sz300607").phase === "postclose");


/* ---------- 25) 计划更新时间显示为本地时间 ---------- */
console.log("\n[计划更新时间]");
ok("导出 fmtLocalTime", typeof C.fmtLocalTime === "function");
const isoTest = "2026-10-20T03:16:00.000Z";
const dtTest = new Date(isoTest);
const expTest = dtTest.getFullYear() + "-" + String(dtTest.getMonth() + 1).padStart(2, "0") + "-" +
  String(dtTest.getDate()).padStart(2, "0") + " " + String(dtTest.getHours()).padStart(2, "0") + ":" +
  String(dtTest.getMinutes()).padStart(2, "0");
ok("UTC ISO → 本地时间（不再差 8 小时）", C.fmtLocalTime(isoTest) === expTest, [C.fmtLocalTime(isoTest), expTest]);
ok("fmtLocalTime 处理空值", C.fmtLocalTime("") === "" && C.fmtLocalTime(null) === "");

// 渲染：计划摘要显示本地时间
const planTs = Date.now() - 3600 * 1000;
const prodIso = new Date(planTs).toISOString();
const planExp = C.fmtLocalTime(prodIso);
const h8 = makeHarness(
  { code: "sz300607", watch: ["sz300607"], sound: false, chartMode: "min", pos: {}, trade: {}, lastFired: {},
    pools: [], srcStats: null, ledger: { records: [] }, capital: {}, briefs: {},
    plans: { sz300607: { takes: [{ id: "T1", lo: 29.08, hi: 29.38, short: "减 1 档" }], buys: [], reds: [], maxShares: 1000, lossBudget: 5342, vwapBand: 1.5, levels: [], updatedAt: prodIso } } },
  () => null, { snapshotOnly: false });
let threw8 = null;
try { h8.run(coreSrc); h8.run(uiSrc); } catch (e) { threw8 = e; }
ok("渲染：计划场景无异常", !threw8, threw8 && threw8.message);
await new Promise((r) => setTimeout(r, 200));
ok("渲染：更新时间显示为本地时间", h8.txt("planSummary").indexOf(planExp) >= 0, h8.txt("planSummary"));
ok("渲染：标注（本地时间）", h8.txt("planSummary").indexOf("本地时间") >= 0);


/* ---------- 26) 卡片顺序 ---------- */
console.log("\n[卡片顺序]");
ok("多周期节奏 → 智能信号 → 洗盘/出货 → 日线/盘口/大盘",
  html.indexOf('id="mp"') < html.indexOf('id="sigBox"') &&
  html.indexOf('id="sigBox"') < html.indexOf('id="washBox"') &&
  html.indexOf('id="washBox"') < html.indexOf('id="macroBox"'),
  [html.indexOf('id="mp"'), html.indexOf('id="sigBox"'), html.indexOf('id="washBox"'), html.indexOf('id="macroBox"')]);
ok("智能信号/洗盘 排在观察池与简报之前",
  html.indexOf('id="washBox"') < html.indexOf('id="poolBox"') &&
  html.indexOf('id="washBox"') < html.indexOf('id="briefBox"'));

/* ---------- 27) 观察池实时涨跌 ---------- */
console.log("\n[观察池实时涨跌]");
ok("导出 attachPoolLive", typeof C.attachPoolLive === "function");
const rawPicks = [{ code: "sh600001", name: "A", chgPct: 3.0, price: 10 }, { code: "sz300002", name: "B", chgPct: -4.0, price: 20 }];
const liveMap = { sh600001: { price: 10.3, chgPct: 6.0 } };
const withLive = C.attachPoolLive(rawPicks, liveMap);
ok("实时：有行情的股票带上 liveChgPct", withLive[0].liveChgPct === 6.0 && withLive[0].livePrice === 10.3, withLive[0]);
ok("实时：无行情的股票 liveChgPct 为 null", withLive[1].liveChgPct === null, withLive[1]);
ok("实时：不修改原数据", rawPicks[0].liveChgPct === undefined);
ok("页面：观察池渲染含实时字样", html.indexOf("实时 ") >= 0);


/* ---------- 28) 涨跌颜色 ---------- */
console.log("\n[涨跌颜色]");
ok("导出 chgClass", typeof C.chgClass === "function");
ok("涨 → cUp（红）", C.chgClass(1.23) === "cUp" && C.chgClass(0.01) === "cUp");
ok("跌 → cDown（绿）", C.chgClass(-1.23) === "cDown" && C.chgClass(-0.01) === "cDown");
ok("持平 → cFlat（白）", C.chgClass(0) === "cFlat" && C.chgClass(0.004) === "cFlat" && C.chgClass(-0.004) === "cFlat");
ok("空值 → 无颜色类", C.chgClass(null) === "");
ok("CSS 含三色定义", html.includes(".cUp{color:var(--up)}") && html.includes(".cDown{color:var(--down)}") && html.includes(".cFlat{color:var(--txt)}"));
ok("观察池渲染使用 chgClass", html.includes("liveCls = C.chgClass("));


/* ---------- 29) 观察池 14:35 生成 ---------- */
console.log("\n[观察池 14:35]");
ok("窗口：14:34 不进", C.poolWindow(new Date(2026, 9, 20, 14, 34)).inWindow === false);
ok("窗口：14:35 进（留 10 分钟买入）", C.poolWindow(new Date(2026, 9, 20, 14, 35)).inWindow === true);
ok("窗口：15:05 仍在", C.poolWindow(new Date(2026, 9, 20, 15, 5)).inWindow === true);
ok("窗口：15:06 结束", C.poolWindow(new Date(2026, 9, 20, 15, 6)).inWindow === false);
ok("窗口：14:34 不在窗口（14:35 前）", C.poolWindow(new Date(2026, 9, 20, 14, 34)).inWindow === false);
ok("自动刷新最多 8 次", html.includes("poolAutoCount < 8"));
ok("14:35 起盘中快照提示", html.includes("14:35 起自动生成") && html.includes("盘中快照"));
ok("卡片标题为 14:35", html.indexOf("14:35 尾盘观察池") >= 0, "标题");
ok("自动刷新间隔 3 分钟", html.indexOf("Date.now() - lastGen > 180000") >= 0, "刷新间隔");
ok("卡片显示生成时间", html.indexOf("生成 \" +\n        (mine.genAt") >= 0 || html.indexOf("mine.genAt ? C.fmtLocalTime") >= 0, "生成时间");


/* ---------- 30) 本机数据备份/恢复 ---------- */
console.log("\n[本机数据备份]");
ok("导出 buildBackup / parseBackup", typeof C.buildBackup === "function" && typeof C.parseBackup === "function");
const bkState = { code: "sz300607", pos: { sz300607: { shares: 1000, cost: 27.5 } }, ledger: { records: [{ id: "1" }] } };
const bkText = C.buildBackup(bkState, 1760000000000);
ok("备份含 app/version/时间", (function () { const o = JSON.parse(bkText); return o.app === "hk-radar-pwa" && o.version === 1 && o.at === 1760000000000; })(), bkText.slice(0, 60));
const bkBack = C.parseBackup(bkText);
ok("恢复读回持仓/台账", bkBack && bkBack.pos.sz300607.shares === 1000 && bkBack.ledger.records.length === 1, bkBack && bkBack.code);
ok("非法备份返回 null", C.parseBackup("{}") === null && C.parseBackup("nope") === null && C.parseBackup("{\"app\":\"other\"}") === null);
ok("页面含本机数据卡片与按钮", html.includes('id="localBox"') && html.includes("btnBackupExport") && html.includes("btnBackupImport"));
ok("保存失败提示逻辑存在", html.includes("saveError") && html.includes("本机保存失败"));


/* ---------- 31) 计划档位：动态带宽 / 防重叠 / 档数 / 最小报价单位 ---------- */
console.log("\n[计划档位带宽与防重叠]");
const spT = C.suggestPlan(planM, planRefs, planMp, null, { shares: 1000, cost: 96 }, "sh603083", { points: planPts });
ok("带宽在 0.6%–1.5%（随 ATR 动态）", spT.bandPct >= 0.6 && spT.bandPct <= 1.5, spT.bandPct);
ok("减仓档区间不重叠", (function () {
  for (let i = 1; i < spT.takes.length; i++) if (spT.takes[i].lo < spT.takes[i - 1].hi) return false;
  return true;
})(), spT.takes.map((t) => [t.lo, t.hi]));
ok("加仓档区间不重叠", (function () {
  const zs = spT.buys.slice().sort((a, b) => a.lo - b.lo);
  for (let i = 1; i < zs.length; i++) if (zs[i].lo < zs[i - 1].hi) return false;
  return true;
})(), spT.buys.map((b) => [b.lo, b.hi]));
ok("档数随持仓：100 股 → 1 档", C.suggestPlan(planM, planRefs, planMp, null, { shares: 100, cost: 100 }, "sh603083", { points: planPts }).takes.length === 1);
ok("档数随持仓：1000 股 → 3 档", C.suggestPlan({ price: 100, high: 105, low: 95, prevClose: 99, vwap: 100, vwapDevPct: 0, volRatio: 1 }, refsForPlan, { keySup: [95, 90] }, { days: 3 }, { shares: 1000, cost: 96 }, "sh603083").takes.length === 3);
ok("A 股价格对齐 0.01", spT.takes.every((t) => Math.abs(t.lo * 100 - Math.round(t.lo * 100)) < 1e-9 && Math.abs(t.hi * 100 - Math.round(t.hi * 100)) < 1e-9), spT.takes.map((t) => [t.lo, t.hi]));
ok("levels 数量 = 减仓 + 加仓 + 止损", spT.levels.length === spT.takes.length + spT.buys.length + spT.reds.length, spT.levels.length);
ok("止损不高于今日低点（已跌破的不算支撑）", (function () {
  const p2 = C.suggestPlan({ price: 100, high: 103, low: 96, prevClose: 99, vwap: 100, vwapDevPct: 0, volRatio: 1 },
    { ok: true, reduce: [{ price: 104, why: "A", qty: 200 }], add: [{ price: 97, why: "B", qty: 200 }] },
    { keySup: [97, 94] }, {}, { shares: 1000, cost: 96 }, "sh603083", { points: planPts });
  return p2.reds[0].at < 96;
})(), "止损<今日低点");

// 港股：06166 价位段 0.05，区间对齐
const hkRefs = { ok: true, reduce: [{ price: 86.0, why: "整数关口", qty: 50 }], add: [{ price: 85.0, why: "整数关口", qty: 50 }] };
const hkPlan = C.suggestPlan({ price: 85.4, high: 85.45, low: 81.55, prevClose: 78.85 }, hkRefs, { keySup: [78.85] }, null, { shares: 200, cost: 96.7 }, "hk06166", {});
ok("港股 tick = 0.05", hkPlan.tick === 0.05, hkPlan.tick);
ok("港股计划价对齐 0.05", (function () {
  const vals = [];
  hkPlan.takes.forEach((t) => { vals.push(t.lo, t.hi); });
  hkPlan.buys.forEach((b) => { vals.push(b.lo, b.hi); });
  hkPlan.reds.forEach((r) => vals.push(r.at));
  return vals.every((v) => Math.abs(v / 0.05 - Math.round(v / 0.05)) < 1e-9);
})(), hkPlan.takes.map((t) => [t.lo, t.hi]));


/* ---------- 32) 回本减仓档 + 日线优先 ---------- */
console.log("\n[回本档与日线优先]");
const hkPos = { shares: 200, cost: 96.7 };
const hkPlan2 = C.suggestPlan({ price: 85.4, high: 85.45, low: 81.55, prevClose: 78.85 }, hkRefs, { keySup: [78.85] }, null, hkPos, "hk06166", {});
ok("浮亏时生成回本减仓档", hkPlan2.breakevenPrice === 96.7 && hkPlan2.takes.some((t) => t.isBreakeven), hkPlan2.takes.map((t) => [t.lo, t.hi, t.why]));
ok("回本档区间包住成本价", (function () {
  const t = hkPlan2.takes.find((x) => x.isBreakeven);
  return t && t.lo <= 96.7 && t.hi >= 96.7;
})(), hkPlan2.takes);
ok("回本档按价格升序排列", hkPlan2.takes.every((t, i) => i === 0 || t.lo >= hkPlan2.takes[i - 1].hi), hkPlan2.takes.map((t) => [t.lo, t.hi]));
ok("成本低于现价时不生成回本档", C.suggestPlan({ price: 85.4, high: 85.45, low: 81.55, prevClose: 78.85 }, hkRefs, { keySup: [78.85] }, null, { shares: 200, cost: 80 }, "hk06166", {}).breakevenPrice === null);

const downSp = C.suggestPlan(planM, planRefs, planMp, null, { shares: 1000, cost: 96 }, "sh603083",
  { points: planPts, daily: { ok: true, trend: "down", ma20: 105, ma60: 108, high20: 106, high60: 112, low20: 95, low60: 90 } });
const hasDaily = downSp.takes.some((t) => (t.why || "").indexOf("日线") >= 0 || (t.why || "").indexOf("20日") >= 0 || (t.why || "").indexOf("60日") >= 0);
const hasIntra = downSp.takes.some((t) => (t.why || "").indexOf("日线") < 0 && (t.why || "").indexOf("20日") < 0 && (t.why || "").indexOf("60日") < 0);
ok("空头趋势：减仓档包含日线关键位", hasDaily, downSp.takes.map((t) => t.why));
ok("空头趋势：仍保留日内位（混合档）", hasIntra, downSp.takes.map((t) => t.why));


/* ---------- 33) 一键建议：填了持仓成本 → 含回本档；没填 → 明确提示 ---------- */
console.log("\n[一键建议回本档提示]");
const h9 = makeHarness(
  { code: "hk06166", watch: ["hk06166"], sound: false, chartMode: "min",
    pos: { hk06166: { shares: 200, cost: 96.7, realized: 0 } }, plans: {}, trade: {}, lastFired: {} },
  (code) => (code === "hk06166" ? hkPayload() : null));
let threw9 = null;
try { h9.run(coreSrc); h9.run(uiSrc); } catch (e) { threw9 = e; }
ok("回本档场景：脚本无异常", !threw9, threw9 && threw9.message);
await new Promise((r) => setTimeout(r, 350));
h9.byId("btnEditPlan").listeners.click[0]();
h9.byId("btnPlanSuggest").listeners.click[0]();
const tip9 = h9.txt("planSuggestTip");
ok("填了持仓（200 股 @96.7）→ 提示含回本档", tip9.indexOf("含回本档") >= 0 && tip9.indexOf("96.7") >= 0, tip9);
ok("回本档：减仓2 区间包住成本价", (function () {
  const lo = Number(h9.byId("fT2lo").value);
  const hi = Number(h9.byId("fT2hi").value);
  return lo > 0 && lo <= 96.7 && hi >= 96.7;
})(), [h9.byId("fT2lo").value, h9.byId("fT2hi").value]);

const h10 = makeHarness(
  { code: "hk06166", watch: ["hk06166"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {} },
  (code) => (code === "hk06166" ? hkPayload() : null));
try { h10.run(coreSrc); h10.run(uiSrc); } catch (e) {}
await new Promise((r) => setTimeout(r, 350));
h10.byId("btnEditPlan").listeners.click[0]();
h10.byId("btnPlanSuggest").listeners.click[0]();
const tip10 = h10.txt("planSuggestTip");
ok("没填持仓 → 提示说明需要先填股数+成本", tip10.indexOf("未填持仓") >= 0, tip10);


/* ---------- 34) 空仓建仓建议 ---------- */
console.log("\n[空仓建仓建议]");
ok("导出 entryAdvice", typeof C.entryAdvice === "function");
const eaM = { price: 68.0, high: 70.0, low: 66.0, prevClose: 66.5, vwap: 68.2, vwapDevPct: 0.5, volRatio: 1.2 };
const eaRefs = { ok: true, reduce: [{ price: 69.5, why: "整数关口", qty: 0 }], add: [{ price: 67.2, why: "均价-1.2σ", qty: 0 }, { price: 66.6, why: "前低", qty: 0 }] };
const eaPts = synth(2, 240, 0.01);
const eaMp = C.multiPeriod(eaPts);
const eaNoPos = C.entryAdvice(eaM, eaPts, eaMp, null, eaRefs, { ok: true, grade: "B", score: 75, side: "long", vetoes: [], reasons: ["日线趋势向上"] }, { ok: true, trend: "up", ma20: 64, ma60: 55 }, null, { shares: 0, cost: 0 }, "sz301218", { capital: 30000 });
ok("空仓：返回建议且非 hasPosition", eaNoPos.ok === true && eaNoPos.hasPosition === false, eaNoPos.verdict);
ok("空仓：给出是否适合建仓", eaNoPos.suitable === "yes" && eaNoPos.verdict.indexOf("可以") >= 0, eaNoPos.verdict);
ok("空仓：给出建仓区间（低于现价）", eaNoPos.zones.length >= 1 && eaNoPos.zones[0].lo < 68.0, eaNoPos.zones);
ok("空仓：给出止损/目标/盈亏比", eaNoPos.stop > 0 && eaNoPos.stop < 68.0 && eaNoPos.target > 68.0 && eaNoPos.rr > 0, [eaNoPos.stop, eaNoPos.target, eaNoPos.rr]);
ok("空仓：仓位按本金 3 万分配且为整手", eaNoPos.maxShares > 0 && eaNoPos.maxShares % 100 === 0 && eaNoPos.zones.reduce((a, z) => a + z.shares, 0) === eaNoPos.maxShares, [eaNoPos.maxShares, eaNoPos.zones.map((z) => z.shares)]);
const eaHasPos = C.entryAdvice(eaM, eaPts, eaMp, null, eaRefs, null, null, null, { shares: 300, cost: 70 }, "sz301218", { capital: 30000 });
ok("有持仓：明确返回 hasPosition", eaHasPos.hasPosition === true && eaHasPos.verdict.indexOf("已有持仓") >= 0, eaHasPos.verdict);
const eaNoTrade = C.entryAdvice(eaM, eaPts, eaMp, null, eaRefs, { ok: true, grade: "noTrade", side: "none", vetoes: ["震荡区（多周期方向不一致）：不交易", "盈亏比 0.5 < 2：不值当"], reasons: [] }, { ok: true, trend: "down", ma20: 80, ma60: 90 }, null, { shares: 0, cost: 0 }, "sz301218", { capital: 30000 });
ok("不适合：给出原因与等待条件", eaNoTrade.suitable === "no" && eaNoTrade.vetoes.length > 0 && eaNoTrade.waitFor.length > 0, [eaNoTrade.verdict, eaNoTrade.waitFor]);
ok("页面含建仓建议卡片", html.includes('id="entryBox"') && html.includes("建仓建议（空仓时）"));

// 渲染：空仓 vs 有仓
const h11 = makeHarness({ code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {} },
  (code) => (code === "sh603083" ? aSharePayload() : null));
let threw11 = null;
try { h11.run(coreSrc); h11.run(uiSrc); } catch (e) { threw11 = e; }
ok("渲染：空仓场景无异常", !threw11, threw11 && threw11.message);
await new Promise((r) => setTimeout(r, 300));
ok("渲染：空仓显示建仓建议", h11.deep("entryBox").indexOf("建仓") >= 0, h11.deep("entryBox").slice(0, 120));

const h12 = makeHarness({ code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 100, cost: 175, realized: 0 } }, plans: {}, trade: {}, lastFired: {} },
  (code) => (code === "sh603083" ? aSharePayload() : null));
try { h12.run(coreSrc); h12.run(uiSrc); } catch (e) {}
await new Promise((r) => setTimeout(r, 300));
ok("渲染：有持仓时显示已有持仓提示", h12.deep("entryBox").indexOf("已有持仓") >= 0, h12.deep("entryBox").slice(0, 120));


/* ---------- 35) 建仓验证回测 ---------- */
console.log("\n[建仓验证回测]");
ok("导出 entryTrack 四件套", !!(C.entryTrackAdd && C.entryTrackEval && C.entryTrackStats && C.entryTrackPending));
const eaFix = { ok: true, hasPosition: false, zones: [{ lo: 67.2, hi: 68.1, why: "支撑带" }], stop: 66.0, target: 70.0, rr: 2.0, capital: 30000, suitable: "yes", verdict: "可以建仓", maxShares: 300 };
const tr1 = C.entryTrackAdd([], eaFix, "sz301218", "华是科技", Date.now(), 68.0);
ok("记录一条建仓建议", tr1.length === 1 && tr1[0].status === "pending" && tr1[0].zones[0].hi === 68.1, tr1[0] && tr1[0].code);
ok("有持仓的建议不记录", C.entryTrackAdd([], { ok: true, hasPosition: true }, "sz301218", "x", Date.now(), 68).length === 0);
const today0 = C.todayStr();
const mkVBar = (rows) => rows.map((r) => ({ date: r[0], o: r[1], h: r[2], l: r[3], c: r[4], v: 1000 }));
const barsHit = mkVBar([[today0, 68, 68.2, 67.5, 68], ["2026-10-22", 68, 69, 67.0, 68.5], ["2026-10-23", 68.5, 71, 68, 70.5], ["2026-10-26", 70, 70.2, 69, 70], ["2026-10-27", 70, 70.5, 69.5, 70.2], ["2026-10-28", 70.2, 70.6, 69.8, 70.4]]);
C.entryTrackEval(tr1, "sz301218", barsHit, Date.now());
ok("触发 + 到目标", tr1[0].verify.triggered === true && tr1[0].verify.hit === true && tr1[0].status === "closed", tr1[0].verify);
ok("3日/5日收益回填", tr1[0].verify.ret3 != null && tr1[0].verify.ret5 != null, [tr1[0].verify.ret3, tr1[0].verify.ret5]);
const tr2 = C.entryTrackAdd([], eaFix, "sz000001", "测试", Date.now(), 68.0);
const barsStop = mkVBar([[today0, 68, 68.2, 67.5, 68], ["2026-10-22", 67, 67.2, 65.5, 66], ["2026-10-23", 66, 66.5, 65, 65.2], ["2026-10-26", 65.2, 65.5, 64.8, 65.0]]);
C.entryTrackEval(tr2, "sz000001", barsStop, Date.now());
ok("触发后跌破止损 → stopped", tr2[0].verify.stopped === true, tr2[0].verify);
const tr3 = C.entryTrackAdd([], eaFix, "sz000002", "测试2", Date.now(), 68.0);
const barsNo = mkVBar([[today0, 68, 68.2, 68.2, 68], ["2026-10-22", 68.5, 69, 68.5, 68.8], ["2026-10-23", 68.8, 69.2, 68.6, 69], ["2026-10-26", 69, 69.3, 68.7, 69.1]]);
C.entryTrackEval(tr3, "sz000002", barsNo, Date.now());
ok("未触发 → no-trigger", tr3[0].verify.triggered === false && tr3[0].verify.closeJudge === "no-trigger", tr3[0].verify);
const estats = C.entryTrackStats([].concat(tr1, tr2, tr3));
ok("统计：样本/触发/到目标/止损", estats.total === 3 && estats.triggered === 2 && estats.hit === 1 && estats.stopped === 1, estats);
ok("统计：触发后胜率 50%", Math.round(estats.winRate) === 50, estats.winRate);
ok("待验证去重", C.entryTrackPending([{ code: "a", status: "pending" }, { code: "a", status: "pending" }, { code: "b", status: "pending" }], 5).length === 2);
ok("页面含建仓验证卡片", html.includes('id="trackBox"') && html.includes("建仓验证（回测）"));
const h13 = makeHarness({ code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {}, entryTrack: tr1 },
  (code) => (code === "sh603083" ? aSharePayload() : null));
let threw13 = null;
try { h13.run(coreSrc); h13.run(uiSrc); } catch (e) { threw13 = e; }
ok("渲染：验证卡场景无异常", !threw13, threw13 && threw13.message);
await new Promise((r) => setTimeout(r, 300));
ok("渲染：验证卡显示样本统计", h13.deep("trackBox").indexOf("样本") >= 0, h13.deep("trackBox").slice(0, 120));


/* ---------- 36) 分组统计 / 30-60 日 / CSV ---------- */
console.log("\n[建仓验证进阶]");
const eaG = { ok: true, hasPosition: false, zones: [{ lo: 67.2, hi: 68.1, why: "支撑带" }], stop: 66, target: 70, rr: 2, capital: 30000, suitable: "yes", verdict: "可以建仓" };
const eaS = { ok: true, hasPosition: false, zones: [{ lo: 67.2, hi: 68.1, why: "支撑带" }], stop: 66, target: 70, rr: 2, capital: 30000, suitable: "small", verdict: "小仓试" };
const eaN = { ok: true, hasPosition: false, zones: [{ lo: 67.2, hi: 68.1, why: "支撑带" }], stop: 66, target: 70, rr: 0.5, capital: 30000, suitable: "no", verdict: "不建议建仓" };
const g1 = C.entryTrackAdd([], eaG, "sz000001", "A", Date.now(), 68);
const g2 = C.entryTrackAdd([], eaS, "sz000002", "B", Date.now(), 68);
const g3 = C.entryTrackAdd([], eaN, "sz000003", "C", Date.now(), 68);
const gAll = [].concat(g1, g2, g3);
const tdG = C.todayStr();
const mkg = (extra) => [{ date: tdG, o: 68, h: 68.2, l: 67.5, c: 68 }].concat(extra);
C.entryTrackEval(gAll, "sz000001", mkg([{ date: "2026-10-22", o: 68, h: 69, l: 67, c: 68.5 }, { date: "2026-10-23", o: 68.5, h: 71, l: 68, c: 70.5 }, { date: "2026-10-26", o: 70, h: 70.2, l: 69, c: 70 }]), Date.now());
C.entryTrackEval(gAll, "sz000002", mkg([{ date: "2026-10-22", o: 67, h: 67.2, l: 65.5, c: 66 }, { date: "2026-10-23", o: 66, h: 66.5, l: 65, c: 65.2 }, { date: "2026-10-26", o: 65.2, h: 65.5, l: 64.8, c: 65 }]), Date.now());
C.entryTrackEval(gAll, "sz000003", mkg([{ date: "2026-10-22", o: 68.5, h: 69, l: 68.5, c: 68.8 }, { date: "2026-10-23", o: 68.8, h: 69.2, l: 68.6, c: 69 }, { date: "2026-10-26", o: 69, h: 69.3, l: 68.7, c: 69.1 }]), Date.now());
const grpRes = C.entryTrackGroups(gAll);
ok("分组统计：三组各自计数", grpRes["可以建仓"].count === 1 && grpRes["小仓试"].count === 1 && grpRes["不建议建仓"].count === 1, [grpRes["可以建仓"].count, grpRes["小仓试"].count, grpRes["不建议建仓"].count]);
ok("分组统计：可以建仓组到目标", grpRes["可以建仓"].hit === 1, grpRes["可以建仓"]);
ok("分组统计：小仓试组止损", grpRes["小仓试"].stopped === 1, grpRes["小仓试"]);
ok("分组统计：不建议组建仓触发率 0", grpRes["不建议建仓"].triggered === 0, grpRes["不建议建仓"]);
const tr30 = C.entryTrackAdd([], eaG, "sz000004", "D", Date.now(), 68);
const bars30 = [{ date: tdG, o: 68, h: 68.2, l: 67.5, c: 68 }];
for (let i = 1; i <= 60; i++) bars30.push({ date: "d" + i, o: 68, h: 69, l: 67, c: 68 + i * 0.05 });
C.entryTrackEval(tr30, "sz000004", bars30, Date.now());
ok("30日/60日收益回填", tr30[0].verify.ret30 != null && tr30[0].verify.ret60 != null, [tr30[0].verify.ret30, tr30[0].verify.ret60]);
ok("60 天样本不再重复验证", C.entryTrackPending(tr30, 5).length === 0, C.entryTrackPending(tr30, 5).length);
ok("未满 60 天的记录仍会验证", C.entryTrackPending(gAll, 5).length === 3, C.entryTrackPending(gAll, 5).length);
const csv = C.entryTrackCsv(gAll);
const csvLines = csv.split("\n");
ok("CSV 表头正确", csvLines[0].indexOf("日期") === 0 && csvLines[0].indexOf("30日%") > 0, csvLines[0]);
ok("CSV 行数 = 表头 + 记录数", csvLines.length === 4, csvLines.length);
ok("CSV 含结论与触发标记", csvLines[1].indexOf("可以建仓") > 0 && csvLines[1].split(",")[9] === "1", csvLines[1]);
ok("页面含导出按钮", html.includes("btnTrackExport") && html.includes("导出 CSV"));


/* ---------- 37) 均价单位错配回归（+10052.8% 事故） ---------- */
console.log("\n[均价单位错配回归]");
// 构造东财 trends2：成交额单位错误（本应 4,000,000 元，只给了 40）
const emBad = { data: { name: "测试股", code: "600036", preClose: 40.0, trends: [
  "2026-10-21 09:30,40.00,40.00,40.00,40.00,1000,40.00,40.00",
  "2026-10-21 09:31,40.00,40.10,40.10,40.00,1200,48.00,40.05",
  "2026-10-21 09:32,40.10,40.20,40.20,40.10,900,36.00,40.10"] } };
const emParsed = C.parseEastmoney(emBad, "sh600036");
ok("备用源解析成功", emParsed.ok === true, emParsed && emParsed.error);
const emM = C.computeMetrics(emParsed, null, "sh600036");
ok("均价单位错配 → 加权均价仍≈价格", Math.abs(emM.vwap - 40.1) < 0.5, emM.vwap);
ok("距均价不再出现 +10000%", emM.vwapDevPct == null || Math.abs(emM.vwapDevPct) < 10, emM.vwapDevPct);
ok("成交额单位错配时 turnover 不影响均价", typeof emM.vwap === "number" && emM.vwap > 30, emM.vwap);

// computeMetrics 兜底：last.vwap 明显偏离区间
const badPts = [{ hhmm: "0930", date: "20261021", slot: 0, price: 40.0, cumVol: 100, cumAmt: 4000, volInc: 100, vwap: 0.39 },
  { hhmm: "0931", date: "20261021", slot: 1, price: 40.2, cumVol: 200, cumAmt: 8000, volInc: 100, vwap: 0.39 }];
const badM = C.computeMetrics({ points: badPts, quote: { price: 40.2, prevClose: 40.0, high: 40.3, low: 39.9, changePct: 0.5 } }, null, "sh600036");
ok("异常 vwap 被加权均价替换", Math.abs(badM.vwap - 40.1) < 0.5, badM.vwap);
ok("异常 vwapDevPct 被清零/合理", badM.vwapDevPct == null || Math.abs(badM.vwapDevPct) < 10, badM.vwapDevPct);

// 建仓建议：不再因坏均价误报“追高”
const badRefs = { ok: true, reduce: [{ price: 41, why: "整数关口", qty: 0 }], add: [{ price: 39.6, why: "支撑", qty: 0 }] };
const badAdvice = C.entryAdvice({ price: 40.2, high: 40.3, low: 39.9, prevClose: 40.0, vwap: 0.39, vwapDevPct: 10052.8, volRatio: 1 }, badPts,
  null, null, badRefs, { ok: true, grade: "C", side: "long", vetoes: [], reasons: [] }, null, null, { shares: 0, cost: 0 }, "sh600036", { capital: 30000 });
const vTxt = (badAdvice.vetoes || []).join("|");
ok("建仓建议不再出现 10052.8% 的追高误报", vTxt.indexOf("10052") < 0 && vTxt.indexOf("10052.8") < 0, vTxt.slice(0, 120));


/* ---------- 38) 自选显示股票名称 ---------- */
console.log("\n[自选显示名称]");
ok("页面含名称样式与拉取函数", html.includes("chipcol") && html.includes("cn-name") && html.includes("fetchWatchNames"));
const hNm = makeHarness({
  code: "sh603083", watch: ["sh603083", "hk06166"], sound: false, chartMode: "min",
  names: { sh603083: "剑桥科技", hk06166: "腾讯控股" }, pos: {}, plans: {}, trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? aSharePayload() : null));
let threwNm = null;
try { hNm.run(coreSrc); hNm.run(uiSrc); } catch (e) { threwNm = e; }
ok("自选名称场景无异常", !threwNm, threwNm && threwNm.message);
await new Promise((r) => setTimeout(r, 250));
const chipsTxt = hNm.deep("chips");
ok("自选 chip 显示名称（剑桥科技）", chipsTxt.indexOf("剑桥科技") >= 0, chipsTxt.slice(0, 120));
ok("自选 chip 显示名称（腾讯控股）", chipsTxt.indexOf("腾讯控股") >= 0, chipsTxt.slice(0, 160));
ok("自选 chip 仍显示代码", chipsTxt.indexOf("603083") >= 0, chipsTxt.slice(0, 120));


/* ---------- 39) 本机数据入口自检 ---------- */
console.log("\n[本机数据入口自检]");
ok("页面显示入口与数据摘要", html.includes("当前入口") && html.includes("数据：持仓"));
ok("空数据时给出换入口警告", html.includes("本机没有历史数据") && html.includes("两套、互不相通"));
const hEt = makeHarness({ code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}, ledger: { records: [] }, pools: [], briefs: {}, entryTrack: [] },
  (code) => (code === "sh603083" ? aSharePayload() : null));
let threwEt = null;
try { hEt.run(coreSrc); hEt.run(uiSrc); } catch (e) { threwEt = e; }
ok("入口自检场景无异常", !threwEt, threwEt && threwEt.message);
await new Promise((r) => setTimeout(r, 250));
const etTxt = hEt.deep("localBox");
ok("空数据时本机卡出现警告", etTxt.indexOf("本机没有历史数据") >= 0, etTxt.slice(0, 200));
ok("本机卡显示入口信息", etTxt.indexOf("当前入口") >= 0, etTxt.slice(0, 160));


/* ---------- 40) 观察池：收盘后自动补生成 ---------- */
console.log("\n[观察池收盘后补生成]");
const pwOpen = C.poolWindow(new Date(2026, 9, 22, 15, 10));
ok("15:10 已过窗口但 afterClose=true", pwOpen.inWindow === false && pwOpen.afterClose === true, pwOpen);
const pwIn = C.poolWindow(new Date(2026, 9, 22, 14, 55));
ok("14:55 在窗口内", pwIn.inWindow === true && pwIn.afterClose === false, pwIn);
ok("页面支持收盘后补生成（afterClose）", html.includes("afterClose") && html.includes("补生成一次"));


/* ---------- 41) 回踩档 RR 与现价 RR 分开显示 ---------- */
console.log("\n[回踩档RR]");
const eaRR = C.entryAdvice({ price: 68.0, high: 70.0, low: 66.0, prevClose: 66.5, vwap: 68.2, vwapDevPct: 0.5, volRatio: 1.2 }, synth(2, 240, 0.01), C.multiPeriod(synth(2, 240, 0.01)), null,
  { ok: true, reduce: [{ price: 69.5, why: "整数关口", qty: 0 }], add: [{ price: 67.2, why: "均价-1.2σ", qty: 0 }, { price: 66.6, why: "前低", qty: 0 }] },
  { ok: true, grade: "B", score: 75, side: "long", vetoes: [], reasons: [] }, { ok: true, trend: "up", ma20: 64, ma60: 55 }, null, { shares: 0, cost: 0 }, "sz301218", { capital: 30000 });
ok("回踩档 RR 字段存在", eaRR.rrZone != null, eaRR.rrZone);
ok("回踩档 RR 优于现价 RR", eaRR.rrZone >= eaRR.rr, [eaRR.rr, eaRR.rrZone]);
ok("页面区分现价RR/回踩档RR", html.includes("现价RR") && html.includes("回踩档RR") && html.includes("仓位上限"));


/* ---------- 42) 盘中敏捷信号 ---------- */
console.log("\n[盘中敏捷信号]");
function burstMake(spikeVol, lastPrice, extra) {
  const pts = [];
  for (let i = 0; i < 20; i++) pts.push({ hhmm: "095" + (i % 10), slot: i, price: 19.5, volInc: 100000, cumVol: 100000 * (i + 1), vwap: 19.5 });
  const path = [19.75, 20.0, lastPrice];
  for (let i = 0; i < 3; i++) pts.push({ hhmm: "100" + i, slot: 20 + i, price: path[i], volInc: spikeVol, cumVol: 2000000 + spikeVol * (i + 1), vwap: 19.65 });
  const last = pts[pts.length - 1].price;
  return { points: pts, m: { price: last, open: 19.5, high: Math.max(19.5, last), low: 19.4, prevClose: 19.5, changePct: (last / 19.5 - 1) * 100, vwap: 19.65, vwapDevPct: (last - 19.65) / 19.65 * 100 } };
}
const refsB = { ok: true, reduce: [{ price: 20.8, why: "整数关口", qty: 0 }, { price: 21.2, why: "前高", qty: 0 }], add: [{ price: 19.5, why: "VWAP", qty: 0 }] };
const bDailyB = { ok: true, trend: "up", ma20: 19.0, ma60: 18.0, high20: 21.0 };
const bA = burstMake(400000, 20.2);
const bsA = C.intradayBurst(bA.m, bA.points, null, refsB, bDailyB, null, "sh600418", {});
ok("放量突破 → 试探买点", bsA.ok && bsA.side === "long", [bsA.side, bsA.kind, bsA.warn]);
ok("买点给出入场/止损/目标/RR≥1.3", bsA.entry > 0 && bsA.stop < bsA.entry && bsA.target > bsA.entry && bsA.rr >= 1.3, [bsA.entry, bsA.stop, bsA.target, bsA.rr]);
ok("买点带量能与仓位提示", bsA.volX != null && bsA.sizeHint.indexOf("1/3") >= 0, [bsA.volX, bsA.sizeHint]);
const bB = burstMake(100000, 20.2);
const bsB = C.intradayBurst(bB.m, bB.points, null, refsB, bDailyB, null, "sh600418", {});
ok("量能不足 → 不触发", bsB.side === "none", [bsB.side, bsB.volX]);
const bC = burstMake(400000, 21.5);
const bsC = C.intradayBurst(bC.m, bC.points, null, refsB, bDailyB, null, "sh600418", {});
ok("过度追高 → 不触发且有警告", bsC.side === "none" && bsC.warn.some((w) => w.indexOf("追高") >= 0), [bsC.side, bsC.warn]);
const bD = burstMake(400000, 19.6);
bD.m.price = 19.2; bD.m.changePct = -1.5; bD.m.vwap = 19.6; bD.m.vwapDevPct = -2;
bD.points[bD.points.length - 1].price = 19.2;
bD.points[bD.points.length - 2].price = 19.4;
const bsD = C.intradayBurst(bD.m, bD.points, null, refsB, bDailyB, null, "sh600418", {});
ok("放量跌破均价 → 持仓减仓警告", bsD.warn.some((w) => w.indexOf("减仓警告") >= 0), bsD.warn);
ok("页面含盘中异动卡片", html.includes('id="burstBox"') && html.includes("盘中异动"));


/* ---------- 43) 盘中异动按股票过滤（切换股票后不应显示上一只的触发） ---------- */
console.log("\n[盘中异动按股票过滤]");
ok("渲染带 metricsCode 守卫", html.includes("metricsCode !== st.code"));
ok("触发记录按 code 过滤", html.includes("x.code === st.code"));
const hBurst = makeHarness({
  code: "sz300308", watch: ["sz300308"], sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}, ledger: { records: [] }, pools: [], briefs: {}, entryTrack: [],
  burstLog: [
    { ts: Date.now(), date: C.todayStr(), code: "sh600418", name: "江淮汽车", hhmm: "1318", kind: "放量收回均价", entry: 20.47, stop: 20.34, target: 20.71, rr: 1.89 },
    { ts: Date.now(), date: C.todayStr(), code: "sz300308", name: "中际旭创", hhmm: "1320", kind: "放量突破前高", entry: 180, stop: 178, target: 186, rr: 2.0 }
  ]
}, (code) => aSharePayload());
let threwBurst = null;
try { hBurst.run(coreSrc); hBurst.run(uiSrc); } catch (e) { threwBurst = e; }
ok("切换股票场景无异常", !threwBurst, threwBurst && threwBurst.message);
await new Promise((r) => setTimeout(r, 300));
const burstTxt = hBurst.deep("burstBox");
ok("不显示其他股票的触发记录", burstTxt.indexOf("江淮") < 0, burstTxt.slice(0, 200));
ok("显示本股触发记录", burstTxt.indexOf("中际旭创") >= 0, burstTxt.slice(0, 220));


/* ---------- 44) 触发时间显示补冒号 ---------- */
console.log("\n[触发时间显示]");
ok("fmtHhmm 1445 → 14:45", C.fmtHhmm("1445") === "14:45", C.fmtHhmm("1445"));
ok("fmtHhmm 938 → 09:38", C.fmtHhmm("938") === "09:38", C.fmtHhmm("938"));
ok("fmtHhmm 空值不崩", C.fmtHhmm(null) === "--", C.fmtHhmm(null));
const hTime = makeHarness({
  code: "sz300308", watch: ["sz300308"], sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}, ledger: { records: [] }, pools: [], briefs: {}, entryTrack: [],
  burstLog: [{ ts: Date.now(), date: C.todayStr(), code: "sz300308", name: "中际旭创", hhmm: "1445", kind: "放量收回均价", entry: 180, stop: 178, target: 186, rr: 5.51 }]
}, (code) => aSharePayload());
let threwTime = null;
try { hTime.run(coreSrc); hTime.run(uiSrc); } catch (e) { threwTime = e; }
ok("时间显示场景无异常", !threwTime, threwTime && threwTime.message);
await new Promise((r) => setTimeout(r, 300));
const timeTxt = hTime.deep("burstBox");
ok("卡片显示 14:45 而不是 1445", timeTxt.indexOf("14:45") >= 0 && timeTxt.indexOf("1445 ") < 0, timeTxt.slice(0, 200));


/* ---------- 45) 敏捷卖点（减仓/卖出） ---------- */
console.log("\n[敏捷卖点]");
function sellFixture() {
  const pts = [];
  for (let i = 0; i < 20; i++) pts.push({ hhmm: "0950", slot: i, price: 19.5, volInc: 100000, cumVol: 100000 * (i + 1), vwap: 19.5 });
  const path = [19.4, 19.3, 19.2];
  for (let i = 0; i < 3; i++) pts.push({ hhmm: "100" + i, slot: 20 + i, price: path[i], volInc: 400000, cumVol: 2000000 + 400000 * (i + 1), vwap: 19.5 });
  return { points: pts, m: { price: 19.2, open: 19.5, high: 19.6, low: 18.0, prevClose: 19.6, changePct: (19.2 / 19.6 - 1) * 100, vwap: 19.5, vwapDevPct: (19.2 - 19.5) / 19.5 * 100 } };
}
const sellRefs = { ok: true, reduce: [], add: [{ price: 18.5, why: "前低", qty: 0 }] };
const sellDaily = { ok: true, low20: 18.4, ma20: 18.0, ma60: 17.0, high20: 21.0 };
const sf = sellFixture();
const bsSellHold = C.intradayBurst(sf.m, sf.points, null, sellRefs, sellDaily, null, "sh600418", { pos: { shares: 200, cost: 20 } });
ok("放量跌破均价 → 持仓卖出信号", bsSellHold.side === "sell" && bsSellHold.holding === true, [bsSellHold.side, bsSellHold.kind]);
ok("卖出信号给出卖出价/回升失效/下跌目标", bsSellHold.entry > bsSellHold.target && bsSellHold.stop > bsSellHold.entry, [bsSellHold.entry, bsSellHold.stop, bsSellHold.target]);
ok("卖出信号 RR≥1.2", bsSellHold.rr >= 1.2, bsSellHold.rr);
const bsSellFlat = C.intradayBurst(sf.m, sf.points, null, sellRefs, sellDaily, null, "sh600418", { pos: { shares: 0, cost: 0 } });
ok("空仓时卖点标记为观察（不买入）", bsSellFlat.side === "sell" && bsSellFlat.holding === false, [bsSellFlat.side, bsSellFlat.holding]);
ok("页面含卖点展示", html.includes("回升失效") && html.includes("减仓/卖出") && html.includes("观察卖点"));
ok("触发记录区分买卖方向", html.includes('x.side === "sell"'));


/* ---------- 46) 观察池次日验证（日线口径） ---------- */
console.log("\n[观察池次日验证]");
const pvPicks = [{ code: "sh601166", name: "兴业银行", price: 20 }, { code: "sz300750", name: "宁德时代", price: 200 }, { code: "sz000001", name: "平安银行", price: 11 }];
const pvBars = {
  "sh601166": [{ date: "2026-10-23", o: 19.8, c: 20.0 }, { date: "2026-10-26", o: 20.1, c: 20.3 }],
  "sz300750": [{ date: "2026-10-23", o: 198, c: 200 }, { date: "2026-10-26", o: 198.5, c: 199 }],
  "sz000001": []
};
const pv = C.poolVerifyStats(pvPicks, pvBars, "2026-10-23");
ok("取池子日期之后第一根日线", pv.n === 2 && pv.nextDate === "2026-10-26", [pv.n, pv.nextDate]);
ok("开盘口径涨跌正确", Math.abs(pv.rows[0].openPct - 0.5) < 1e-9 && Math.abs(pv.rows[1].openPct - -0.75) < 1e-9, pv.rows);
ok("收盘口径也给出", pv.avgClosePct != null && Math.abs(pv.rows[0].closePct - 1.5) < 1e-9, pv.rows);
ok("命中按开盘上涨计算", pv.up === 1 && Math.abs(pv.hitRate - 50) < 1e-9, [pv.up, pv.hitRate]);
ok("无日线股票自动跳过", pv.n === 2, pv.n);
ok("页面验证改用日线口径", html.includes("poolVerifyStats") && html.includes("次日开盘"));


/* ---------- 47) C 级/无方向的解释 ---------- */
console.log("\n[C级说明]");
ok("页面解释 C 级无方向原因", html.includes("C 级（无方向）") && html.includes("避免给出没有依据的点位"));
ok("页面给出等级门槛（A≥75 / B≥62 / C<62）", html.includes("A ≥75") && html.includes("B 62–74") && html.includes("C &lt;62"));


/* ---------- 48) 观察池防透支 + 三口径验证 ---------- */
console.log("\n[观察池防透支与三口径]");
const pv2Picks = [{ code: "sh601166", name: "兴业银行", price: 20 }];
const pv2Bars = { "sh601166": [{ date: "2026-10-23", o: 19.8, c: 20.0 }, { date: "2026-10-27", o: 20.1, c: 20.2, h: 21.0, l: 19.9 }] };
const pv2 = C.poolVerifyStats(pv2Picks, pv2Bars, "2026-10-24");
ok("次日最高口径：h=21 → +5%", Math.abs(pv2.rows[0].maxPct - 5) < 1e-9, pv2.rows[0]);
ok("三口径计数（开盘/收盘/最高都算上涨）", pv2.up === 1 && pv2.upClose === 1 && pv2.upMax === 1 && pv2.nMax === 1, pv2);
ok("三口径命中率都为 100%", pv2.hitRate === 100 && pv2.hitRateClose === 100 && pv2.hitRateMax === 100, [pv2.hitRate, pv2.hitRateClose, pv2.hitRateMax]);
ok("页面累计行显示开盘/收盘/最高三口径", html.includes("<b>最高</b>") && html.includes("最高均"));
ok("页面含旧记录自动重验逻辑", html.includes("avgMaxPct == null"));
ok("防透支：+4.6% 接近主板上限被剔除", C.rankPoolCandidates({ up: [{ code: "sh600001", name: "x", price: 20, chgPct: 4.6, high: 20.2, low: 18.5, volRatio: 1.5, turnover: 4, flowAmt: 1e8, flowPct: 8 }] }, { limit: 5 }).picks.length === 0);
ok("防透支：主力净流出被剔除", C.rankPoolCandidates({ up: [{ code: "sh600002", name: "y", price: 20, chgPct: 2.0, high: 20.2, low: 18.5, volRatio: 1.5, turnover: 4, flowAmt: -1e8, flowPct: -3 }] }, { limit: 5 }).picks.length === 0);
ok("防透支：换手 20% 被剔除", C.rankPoolCandidates({ up: [{ code: "sh600003", name: "z", price: 20, chgPct: 2.0, high: 20.2, low: 18.5, volRatio: 1.5, turnover: 20, flowAmt: 1e8, flowPct: 8 }] }, { limit: 5 }).picks.length === 0);


/* ---------- 49) 昨日观察池：一直显示 + 盘中跟踪 ---------- */
console.log("\n[昨日观察池跟踪]");
ok("页面含昨日观察池跟踪", html.includes("昨日观察池") && html.includes("今日盘中"));
const yKey = (function () {
  const d = new Date(); d.setDate(d.getDate() - 1);
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
})();
const yesterdayPool = { date: yKey, genAt: Date.now() - 86400000, listsOk: 5, listsTotal: 5,
  picks: [
    { code: "sh600584", name: "长电科技", price: 20.44, chgPct: 3.98, posInDay: 0.86, volRatio: 1.5, turnover: 3.8, flowAmt: 4.63e8, score: 16 },
    { code: "sh601869", name: "长飞光纤", price: 30.1, chgPct: 3.74, posInDay: 0.88, volRatio: 1.4, turnover: 2.4, flowAmt: 3.2e8, score: 15 }
  ] };
const hPrev = makeHarness(
  { code: "sh600418", watch: ["sh600418"], sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {},
    ledger: { records: [] }, pools: [yesterdayPool] },
  () => null, { snapshotOnly: false });
let threwPrev = null;
try { hPrev.run(coreSrc); hPrev.run(uiSrc); } catch (e) { threwPrev = e; }
ok("昨日池场景无异常", !threwPrev, threwPrev && threwPrev.message);
await new Promise((r) => setTimeout(r, 300));
const prevTxt = hPrev.deep("poolBox");
ok("今日未生成时仍显示昨日池", prevTxt.indexOf("昨日观察池") >= 0, prevTxt.slice(0, 200));
ok("昨日池显示名单与昨收价", prevTxt.indexOf("长电科技") >= 0 && prevTxt.indexOf("20.44") >= 0, prevTxt.slice(0, 300));
ok("昨日池显示两只股票", prevTxt.indexOf("长飞光纤") >= 0, prevTxt.slice(0, 400));


/* ---------- 50) 买卖点弹窗（智能信号/敏捷信号/建仓建议） ---------- */
console.log("\n[买卖点弹窗]");
ok("三个卡片都接入弹窗", (html.match(/alertOnce\(/g) || []).length >= 4, (html.match(/alertOnce\(/g) || []).length);
ok("复用提醒队列 buy/sell 等级", html.includes('buy: "买入点"') && html.includes('sell: "卖出点"'));
ok("弹窗冷却逻辑存在", html.includes("lastSignalAlertAt"));
ok("智能信号弹窗文案", html.includes("智能信号 ") && html.includes("减仓/卖点"));
ok("敏捷信号弹窗文案（强买点/卖点）", html.includes("【关键买点】") && html.includes("【关键卖点·风控】"));
ok("建仓建议弹窗文案", html.includes("建仓建议（"));


/* ---------- 51) 多股监控（自选实时） ---------- */
console.log("\n[多股监控]");
ok("页面含多股监控卡片", html.includes("多股监控（自选实时）") && html.includes("data-code"));
const hMulti = makeHarness({
  code: "sh603083", watch: ["sh603083", "sz300308", "hk06166"], sound: false, chartMode: "min",
  names: { sh603083: "剑桥科技", sz300308: "中际旭创", hk06166: "腾讯控股" },
  pos: {}, plans: {}, trade: {}, lastFired: {}
}, () => null, { snapshotOnly: false });
let threwMulti = null;
try { hMulti.run(coreSrc); hMulti.run(uiSrc); } catch (e) { threwMulti = e; }
ok("多股监控场景无异常", !threwMulti, threwMulti && threwMulti.message);
await new Promise((r) => setTimeout(r, 300));
const multiTxt = hMulti.deep("multiBox");
ok("多股监控显示自选名称", multiTxt.indexOf("中际旭创") >= 0 && multiTxt.indexOf("腾讯控股") >= 0, multiTxt.slice(0, 200));
ok("多股监控显示代码与涨跌占位", multiTxt.indexOf("300308") >= 0 && multiTxt.indexOf("--") >= 0, multiTxt.slice(0, 240));
const tabTxt = hMulti.deep("monitorTabs");
ok("前5插页显示名称/代码", tabTxt.indexOf("剑桥科技") >= 0 && tabTxt.indexOf("中际旭创") >= 0 &&
  tabTxt.indexOf("603083") >= 0, tabTxt.slice(0, 240));


/* ---------- 51b) 自选/多股监控支持 20 只 ---------- */
console.log("\n[自选20只上限]");
ok("自选上限常量提升到20", html.includes("var WATCH_MAX = 20") && html.includes("st.watch.length > WATCH_MAX"));
ok("多股行情与渲染都使用上限常量", (uiSrc.match(/slice\(0, WATCH_MAX\)/g) || []).length >= 2, (uiSrc.match(/slice\(0, WATCH_MAX\)/g) || []).length);
const codes20 = [
  "sh600519", "sz300750", "sz300607", "sz300620", "sz300308",
  "sz300502", "sz002594", "sz300274", "sh688082", "sh688018",
  "sh603893", "sz301209", "sz300458", "sz301080", "sh688222",
  "sz002460", "sh601318", "sh600036", "sz000001", "sh600030"
];
const hWatch20 = makeHarness({
  code: codes20[0], watch: codes20, sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}
}, () => null, { snapshotOnly: false });
let threwW20 = null;
try { hWatch20.run(coreSrc); hWatch20.run(uiSrc); } catch (e) { threwW20 = e; }
ok("20只自选场景无异常", !threwW20, threwW20 && threwW20.message);
await new Promise((r) => setTimeout(r, 320));
const chips20 = hWatch20.deep("chips");
const multi20 = hWatch20.deep("multiBox");
const all20 = codes20.every((c) => chips20.indexOf(C.displayCode(c)) >= 0 && multi20.indexOf(C.displayCode(c)) >= 0);
ok("20只自选全部显示（chips + 多股监控）", all20, { chips: chips20.slice(0, 180), multi: multi20.slice(0, 260) });
ok("自选计数显示 20/20", hWatch20.deep("watchCount").indexOf("20 / 20") >= 0, hWatch20.deep("watchCount"));
const tab20 = hWatch20.deep("monitorTabs");
const first5 = codes20.slice(0, 5).every((c) => tab20.indexOf(C.displayCode(c)) >= 0);
const sixthAbsent = tab20.indexOf(C.displayCode(codes20[5])) < 0;
ok("前5插页只收前5只", first5 && sixthAbsent, { tab: tab20.slice(0, 220), first5, sixthAbsent });
let threwPromote = null;
try { hWatch20.byId("chips").children[6].listeners.click[0]({ target: { className: "" } }); } catch (e) { threwPromote = e; }
await new Promise((r) => setTimeout(r, 80));
const tabAfterPick = hWatch20.deep("monitorTabs");
const promotedFirst = tabAfterPick.indexOf(C.displayCode(codes20[6])) >= 0;
const droppedFifth = tabAfterPick.indexOf(C.displayCode(codes20[4])) < 0;
ok("点选第7只后自动进入重点5只", !threwPromote && promotedFirst && droppedFifth,
  { err: threwPromote && threwPromote.message, tab: tabAfterPick.slice(0, 240), promotedFirst, droppedFifth });
ok("点选置顶顺序已持久化", JSON.stringify(hWatch20.saved().monitorTop || []).indexOf(codes20[6]) >= 0,
  hWatch20.saved().monitorTop);
let threwAdd20 = null;
try {
  hWatch20.byId("codeInput").value = "sh600000";
  hWatch20.byId("btnSwitch").listeners.click[0]();
} catch (e) { threwAdd20 = e; }
const saved20 = hWatch20.saved();
ok("新增第21只后仍只保留20只", !threwAdd20 && Array.isArray(saved20.watch) && saved20.watch.length === 20, saved20.watch && saved20.watch.length);
ok("新增股票进入自选、最早一只被挤出", saved20.watch && saved20.watch[0] === "sh600000" && !saved20.watch.includes(codes20[19]), saved20.watch && saved20.watch.slice(0, 3));


/* ---------- 52) 支持中文名/拼音首字母切换 ---------- */
console.log("\n[中文名/拼音切换]");
const sb = C.parseSmartbox('v_hint="sz~300750~\u5b81\u5fb7\u65f6\u4ee3~ndsd~GP-A^hk~03750~\u5b81\u5fb7\u65f6\u4ee3~ndsd~GP"');
ok("smartbox 解析出 2 条", sb.length === 2 && sb[0].code === "sz300750" && sb[1].code === "hk03750", sb);
ok("smartbox 解析名称与拼音", sb[0].name === "宁德时代" && sb[0].pinyin === "ndsd", sb[0]);
ok("优先选 A 股", C.pickSmartboxHit(sb, "宁德时代").code === "sz300750", C.pickSmartboxHit(sb, "宁德时代"));
ok("拼音完全匹配优先", C.pickSmartboxHit([{ code: "sz000001", name: "平安银行", pinyin: "payh" }, { code: "sz002594", name: "比亚迪", pinyin: "byd" }], "byd").code === "sz002594");
ok("空结果返回 null", C.pickSmartboxHit([], "x") === null);
ok("页面接入名称/拼音搜索", html.includes("switchByInput") && html.includes("smartbox.gtimg.cn"));


/* ---------- 53) 本金默认值不再当成真实资金显示 ---------- */
console.log("\n[本金显示]");
ok("默认本金不直接显示为真实资金", html.includes("本金未设") && html.includes("仅影响股数"));
ok("提示可填写可用资金", html.includes("可在「持仓」卡填写你的可用资金"));
const hCap = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}, capital: {}
}, () => aSharePayload());
let threwCap = null;
try { hCap.run(coreSrc); hCap.run(uiSrc); } catch (e) { threwCap = e; }
ok("未设本金场景无异常", !threwCap, threwCap && threwCap.message);
await new Promise((r) => setTimeout(r, 300));
ok("未设本金时建仓卡显示『本金未设』", hCap.deep("entryBox").indexOf("本金未设") >= 0, hCap.deep("entryBox").slice(0, 300));
const hCap2 = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: {}, plans: {}, trade: {}, lastFired: {}, capital: { sh603083: 50000 }
}, () => aSharePayload());
let threwCap2 = null;
try { hCap2.run(coreSrc); hCap2.run(uiSrc); } catch (e) { threwCap2 = e; }
ok("已设本金场景无异常", !threwCap2, threwCap2 && threwCap2.message);
await new Promise((r) => setTimeout(r, 300));
ok("已设本金时显示『你设置』", hCap2.deep("entryBox").indexOf("你设置") >= 0, hCap2.deep("entryBox").slice(0, 300));


/* ---------- 54) 弹窗分级准入（强买点才弹，弱买点只显示） ---------- */
console.log("\n[弹窗分级准入]");
const gBuy = { ok: true, side: "long", rr: 2.2, volX: 3.1 };
const gMp = { valid: 3, score: 3 };
const gM = { vwapDevPct: 1.0 };
const gNow = new Date(2026, 10, 3, 10, 30);
ok("强买点 → 弹窗", C.burstAlertGate(gBuy, gMp, gM, { market: "cn", now: gNow }).popup === true, C.burstAlertGate(gBuy, gMp, gM, { market: "cn", now: gNow }));
ok("弱买点 → 不弹窗（只显示卡片）", C.burstAlertGate({ ok: true, side: "long", rr: 1.35, volX: 1.6 }, { valid: 1, score: 0 }, { vwapDevPct: 1 }, { market: "cn", now: gNow }).popup === false);
ok("卖点 → 永远弹窗（风控）", C.burstAlertGate({ ok: true, side: "sell", kind: "放量跌破均价" }, null, gM, { market: "cn" }).popup === true);
ok("尾盘买入 → 不弹窗（T+1）", C.burstAlertGate(gBuy, gMp, gM, { market: "cn", now: new Date(2026, 10, 3, 14, 50) }).popup === false);
ok("建仓建议不支持 → 不弹窗", C.burstAlertGate(gBuy, gMp, gM, { market: "cn", now: gNow, ea: { suitable: "no" } }).popup === false);
ok("页面含分级文案", html.includes("强买点") && html.includes("普通试探买点只在卡片显示"));


/* ---------- 55) 实时分析简报（机器摘要） ---------- */
console.log("\n[实时分析简报]");
ok("页面含简报卡片", html.includes('id="anaBox"') && html.includes("实时分析简报"));
const repIn = {
  code: "sz300750", name: "宁德时代", at: new Date(2026, 10, 4, 14, 7, 3),
  quote: { prevClose: 249.32, open: 249.32, high: 255, low: 245.5, turnover: 1.2e10 },
  m: { price: 253.88, changePct: 1.83, vwap: 251.23, vwapDevPct: 1.06 },
  points: [{ hhmm: "1300", price: 250 }, { hhmm: "1330", price: 252 }, { hhmm: "1400", price: 254 }, { hhmm: "1407", price: 253.88 }],
  mp: { bias: "强多", score: 3, valid: 3 },
  daily: { trend: "down", ma20: 256.22, ma60: 320, macd: { bull: false }, kdj: { zone: "mid" }, low20: 216.51, high20: 306.71 },
  setup: { score: 51, grade: "C", side: "none", vetoes: ["日线趋势向下"] },
  wash: { ok: true, wash: 3, dist: 0, summary: "洗盘特征 3/5 · 出货特征 0/5 → 倾向洗盘" },
  plan: {
    takes: [{ lo: 252.48, hi: 255.52, short: "减 1 档", label: "整数关口 · 建议减 100 股", shares: 100 }],
    reds: [{ at: 243.05 }], buys: [{ lo: 250.49, hi: 253.51 }]
  },
  refs: {
    reduce: [{ price: 254.00, why: "整数关口" }, { price: 255.00, why: "日内前高" }],
    add: [{ price: 252.00, why: "整数关口" }, { price: 251.02, why: "当日均价 VWAP" }]
  },
  pos: { shares: 300, cost: 241 }, indexPct: 6.35
};
const rep = C.buildAnalysisReport(repIn);
ok("简报含五个章节", ["一、实时", "二、处置建议", "三、关键位", "四、明日规则", "五、一句话"].every((k) => rep.includes(k)));
ok("简报含实时数据", rep.includes("253.88") && rep.includes("+1.83%"));
ok("简报持仓分支", rep.includes("持仓 300 股") && rep.includes("减仓档"));
ok("简报含止损与相对强弱", rep.includes("243.05") && rep.includes("弱于大盘"));
const rep2 = C.buildAnalysisReport(Object.assign({}, repIn, {
  pos: { shares: 0, cost: 0 },
  ea: { verdict: "不建议建仓", vetoes: ["追高"], zones: [{ lo: 250, hi: 252, shares: 0 }], stop: 243.05, target: 255.97, rr: 1.2, rrZone: 2.4, maxShares: 0 }
}));
ok("简报空仓分支", rep2.includes("建仓建议") && rep2.includes("不建议建仓"));
ok("页面接入简报渲染", html.includes("function renderAnalysisCard") && html.includes("buildAnalysisReport"));



/* ---------- 57) 每卡实时价（保持 v0.54 单列排版） ---------- */
console.log("\n[每卡实时价]");
ok("页面含每卡实时价逻辑", html.includes("paintCardPrices") && html.includes("cardPriceBadge"));
ok("每卡实时价样式", html.includes(".cardpx") && html.includes(".cardpx.up") && html.includes(".cardpx.down"));
ok("保持 v0.54 单列（无网格重排）", !html.includes("buildCardGrid") && !html.includes("grid-template-columns:1fr 1fr"));
ok("徽标跟随切换重置", (html.match(/paintCardPrices\(\); \} catch/g) || []).length >= 2);


/* ---------- 58) AI 深度简报（DeepSeek） ---------- */
console.log("\n[AI 深度简报]");
ok("简报已更名为「实时分析简报」", html.includes("<b>实时分析简报</b>"));
ok("AI 设置 UI 存在", html.includes('id="aiKey"') && html.includes('id="aiModel"') && html.includes('id="aiGen"') && html.includes('id="aiAuto"') && html.includes('id="aiOut"'));
ok("调用 DeepSeek 接口", html.includes("api.deepseek.com/chat/completions"));
ok("默认模型 deepseek-flash（V4.1-Flash-1214）", html.includes('placeholder="deepseek-flash"') && html.includes("deepseek-flash（V4.1-Flash-1214）"));
ok("旧模型名/新版本名自动规范化", html.includes("function aiNormalizeModel") && html.includes('low === "deepseek-v4.1-flash"') && html.includes('low === "deepseek-v4.1-flash-1214"') && html.includes('deepseek-v4.1-flash-1017') && html.includes('return "deepseek-flash"'));
ok("AI 状态显示实际模型/降级原因", html.includes("aiModelText(res)") && html.includes("降级自") && html.includes("aiFallbackReason"));
ok("AI 模型配置即时保存", html.includes('m.addEventListener("input"') && html.includes("aiModelSetting()"));
ok("deepseek-flash 关闭思考模式", (html.match(/thinking: \{ type: "disabled" \}/g) || []).length >= 3 && html.includes("只返回思考内容"));
ok("提示词要求板块/大盘/风险", html.includes("aiSystemPrompt") && html.includes("所属板块") && html.includes("大盘环境") && html.includes("风险提示"));
ok("AI 简报自动触发", html.includes("maybeAIBrief") && html.includes("generateAIBrief"));
ok("上下文含个股/板块/大盘", html.includes("buildAIContext") && html.includes("fetchSectorCtx") && html.includes("fetchMarketCtx"));
ok("Key 只存本机", html.includes("st.aiKey") && (html.includes("只保存在本机浏览器") || html.includes("只保存在本机")));


/* ---------- 59) 无 Key 时回退到上一版机器简报 ---------- */
console.log("\n[AI 回退模式]");
ok("AI 设置区置顶（在顶部卡片）", html.includes('id="aiTopCard"') && html.includes("updateAITop"));
ok("无 Key 提示与配置按钮", html.includes("未配置大模型 Key") && html.includes('id="aiKey"') && html.includes('id="aiGen"'));
ok("无 Key 时用机器简报（上一版方式）", html.includes("机器简报（规则版") && html.includes("等同上一版方式"));
ok("无 Key 时只有简版提示（可展开机器简报）", html.includes("anaConfig") && html.includes("anaShowMachine") && html.includes("anaCopy"));
ok("有 Key 时 AI 简报进入主卡", html.includes("aibrieftext") && html.includes("立即 AI 分析") && html.includes("复制 AI 简报"));


/* ---------- 60) AI 全卡分析 + Key 安全 ---------- */
console.log("\n[AI 全卡分析 / Key 安全]");
ok("AI 解读映射全部卡片", html.includes("AI_CARD_MAP") && html.includes('"pricePlan"') && html.includes('"tradePlan"') && html.includes('"pool"'));
ok("AI 解读注入函数", html.includes("paintAINotes") && html.includes("rerenderForAINotes"));
ok("一次调用写回多卡片", html.includes("parseAICards") && html.includes("JSON.parse"));
ok("备份导出剔除 Key", html.includes("delete safe.aiKey") && html.includes("buildBackup(safe"));
ok("导入不会带别人的 Key", html.includes("var keepKey = st.aiKey"));
ok("可清除本机 Key", html.includes("aiClearKey") && html.includes("清除本机保存的 DeepSeek Key"));
ok("每日简报卡片已删除", !html.includes("<b>每日简报</b>"));


/* ---------- 61) 置顶 AI 提示条 + 简版提示 ---------- */
console.log("\n[置顶提示]");
ok("顶部 AI 输入卡（非吸顶，滚动不挡内容）", html.includes('id="aiTopCard"') && html.includes("updateAITop") && !html.includes("#aiTopCard{position:sticky"));
ok("未配置时只显示简版提示", html.includes("当前只显示<b>简版提示</b>") && html.includes("显示机器简报"));
ok("置顶卡有 Key/模型/生成/清除", html.includes('id="aiKey"') && html.includes('id="aiModel"') && html.includes('id="aiGen"') && html.includes('id="aiClearKey"'));
ok("配置弹到简报卡", html.includes("openAIConfig") && html.includes("scrollIntoView"));


/* ---------- 62) AI 为主：一键生成 + 规则明细折叠 ---------- */
console.log("\n[AI 为主]");
ok("手动 AI 入口统一在顶部", html.includes('id="aiGen"') && !html.includes('id="anaAIGen"'));
ok("简报卡可复制 AI 简报", html.includes("anaAICopy"));
ok("有 Key 时 AI 简报为主、机器摘要可折叠", html.includes("机器摘要（规则版，供核对）") && html.includes("anaRuleToggle"));
ok("各卡片 AI 解读置顶", html.includes("AI_CARD_MAP") && html.includes("insertBefore(note, box.firstChild"));
ok("规则明细默认折叠", html.includes("airulehide") && html.includes("显示规则明细"));


/* ---------- 63) 滚动不遮挡：AI 卡非吸顶 + 悬浮入口 ---------- */
console.log("\n[滚动不遮挡]");
ok("AI 卡已取消吸顶", !html.includes("#aiTopCard{position:sticky") && !html.includes("top:0;z-index:85"));
ok("提供悬浮 AI 入口", html.includes('id="aiFab"') && html.includes("initAIFab"));
ok("悬浮菜单含生成/配置/回到AI卡", html.includes('id="fabGen"') && html.includes('id="fabCfg"') && html.includes('id="fabTop"'));
ok("滚过 AI 卡才显示悬浮按钮", html.includes("getBoundingClientRect") && html.includes("aiFab"));


/* ---------- 64) 复选框对齐 + 观察池保留天数 ---------- */
console.log("\n[排版与观察池保留]");
ok("自动15分钟复选框不再套用输入框样式", html.includes('input:not([type="checkbox"])') && html.includes("accent-color"));
ok("标签行内对齐", html.includes("display:inline-flex;align-items:center;gap:4px"));
ok("观察池保留近 30 天", html.includes("POOL_KEEP_DAYS = 30") && html.includes("prunePools(POOL_KEEP_DAYS)") && html.includes("slice(-keep)") && html.includes("近 30 天"));


/* ---------- 65) AI 调用诊断 ---------- */
console.log("\n[AI 调用诊断]");
ok("测试连接按钮", html.includes('id="aiTest"') && html.includes("function testAIKey"));
ok("显示 Key 掩码", html.includes("function maskKey") && html.includes("maskKey(String(st.aiKey))"));
ok("记录 tokens 与真实模型", html.includes("aiUsage") && html.includes("aiApiModel") && html.includes("usage"));
ok("测试结果含 HTTP/模型/tokens/耗时", html.includes("连接成功：HTTP") && html.includes("tokens") && html.includes("耗时"));
ok("失败提示含状态与排查建议", html.includes("连接失败") && html.includes("账户是否欠费"));


/* ---------- 66) AI 用量统计 ---------- */
console.log("\n[AI 用量统计]");
ok("用量统计行存在", html.includes('id="aiStats"'));
ok("按天累计调用与 tokens", html.includes("bumpAIStats") && html.includes("aiStats") && html.includes("total_tokens"));
ok("显示估算费用", html.includes("估算 ¥") && html.includes("以控制台为准"));
ok("可本机重置统计", html.includes("aiStatsReset") && html.includes("清空本机用量统计"));


/* ---------- 67) AI 实时跟踪（事件触发） ---------- */
console.log("\n[AI 实时跟踪]");
ok("实时跟踪开关", html.includes('id="aiRealtime"'));
ok("事件触发逻辑覆盖价格/均价/量能/信号/洗盘/档位/大盘/异动",
  ["aiRealtimeTrigger", "价格波动", "穿越当日均价", "分钟量能放大", "洗盘/出货变化", "接近", "大盘波动", "盘中异动"]
    .every(function (k) { return html.indexOf(k) >= 0; }));
ok("仅交易时段 + 最短间隔", html.includes("marketPhase(new Date(), st.code) !== \"open\"") && html.includes("aiMinGapMs"));
ok("页面不可见时不调用", html.includes("document.hidden"));
ok("AI 文本不再直接弹交易窗", html.includes("notifyAIAction") && html.includes("AI 文本不再直接产生任何交易弹窗"));
ok("默认15分钟自动（实时需主动勾选）", html.includes("st.aiRealtime !== true") && html.includes("maybeAIBrief()") && html.includes("rt.checked = st.aiRealtime === true"));
ok("自动15分钟与实时跟踪互斥", html.includes("if (st.aiAuto) { st.aiRealtime = false;") &&
  html.includes("if (st.aiRealtime) { st.aiAuto = false;"));
ok("两个开关都不选时进入纯手动模式", html.includes("手动模式：自动15分钟/实时跟踪都未选") &&
  html.includes("两个自动开关都关：纯手动"));
ok("纯手动模式不自动触发持仓事件与定时简报",
  (html.match(/if \(st\.aiAuto === false && st\.aiRealtime !== true\) return;/g) || []).length >= 2);

console.log("\n[AI 自动/实时二选一行为]");
(() => {
  const hAI = makeHarness({
    code: "sh603083", watch: ["sh603083"], aiAuto: true, aiRealtime: true,
    sound: false, chartMode: "min", pos: {}, plans: {}, trade: {}, lastFired: {},
  }, () => null);
  let threwAI = null;
  try { hAI.run(coreSrc); hAI.run(uiSrc); } catch (e) { threwAI = e; }
  const aEl = hAI.byId("aiAuto"), rtEl = hAI.byId("aiRealtime");
  ok("旧数据两个都勾选时只保留实时跟踪", !threwAI && aEl.checked === false && rtEl.checked === true,
    { threw: threwAI && threwAI.message, auto: aEl.checked, realtime: rtEl.checked });
  rtEl.checked = false;
  try { rtEl.listeners.change[0](); } catch (e) {}
  const s0 = hAI.saved();
  ok("两个都取消后是纯手动", s0.aiAuto === false && s0.aiRealtime === false,
    { auto: s0.aiAuto, realtime: s0.aiRealtime });
  aEl.checked = true;
  try { aEl.listeners.change[0](); } catch (e) {}
  const s1 = hAI.saved();
  ok("勾选自动15分钟会取消实时跟踪", aEl.checked === true && rtEl.checked === false &&
    s1.aiAuto === true && s1.aiRealtime === false, { auto: s1.aiAuto, realtime: s1.aiRealtime });
  rtEl.checked = true;
  try { rtEl.listeners.change[0](); } catch (e) {}
  const s2 = hAI.saved();
  ok("勾选实时跟踪会取消自动15分钟", rtEl.checked === true && aEl.checked === false &&
    s2.aiRealtime === true && s2.aiAuto === false, { auto: s2.aiAuto, realtime: s2.aiRealtime });
})();


/* ---------- 68) 卡片内手动 AI 按钮 ---------- */
console.log("\n[卡片内手动 AI]");
ok("仅在顶部「实时跟踪」右侧放「立即 AI 分析」", html.includes('id="aiGen"') && html.includes("立即 AI 分析") && !html.includes("aiquick"));
ok("按钮顺序在实时跟踪之后", html.indexOf('id="aiRealtime"') < html.indexOf('id="aiGen"'));
ok("点击调用一次 DeepSeek 分析（前5只模式走批量）", html.includes("generateAIBrief(true)") && html.includes("前5只一起"));


/* ---------- 69) 定时深度简报（盘前/午间/盘后） ---------- */
console.log("\n[定时深度简报]");
ok("定时简报卡片（标题单行）", html.includes('id="schedBox"') && html.includes("<b>定时深度简报</b>") && html.includes("自动窗口（工作日）"));
ok("工作日三个自动窗口", html.includes("function schedDefs") && html.includes("11 * 60 + 35") && html.includes("15 * 60 + 5"));
ok("盘前简报含隔夜外盘/公告", html.includes("fetchOvernightCtx") && html.includes("usDJI") && html.includes("fetchAnnouncementsCtx") && html.includes("np-anotice-stock"));
ok("提示词覆盖三情景与公告", html.includes("高开/平开/低开") && html.includes("公告"));
ok("自动生成仅工作日且窗口内", html.includes("function maybeSchedBriefs") && html.includes("getDay") && html.includes("d.until"));
ok("手动生成/复制按钮", html.includes("data-phase") && html.includes("data-copy") && html.includes("generateSchedBrief"));
ok("简报注明不构成投资建议", html.includes("不构成投资建议"));


/* ---------- 70) 定时卡排版整齐 ---------- */
console.log("\n[定时卡排版]");
ok("标题不再带长括号", !html.includes("定时深度简报（盘前 / 午间 / 盘后）"));
ok("自动窗口移到正文提示", html.includes('id="schedHint"') && html.includes("自动窗口（工作日）"));
ok("meta 只显示进度", html.includes('id="schedMeta"') && html.includes('"未生成"'));


/* ---------- 71) 缺失数据不进正文 ---------- */
console.log("\n[缺失数据处理]");
ok("缺失数据不传给模型", html.includes("delete ctx.announcements") && html.includes("delete ctx.sector") && html.includes("delete ctx.overnight"));
ok("提示词禁止缺失小节与字段名", html.includes("正文禁止出现技术字段名") && html.includes("最多在最后加一行：数据缺口"));
ok("数据缺口只在摘要行小字展示", html.includes("rec.gaps") && html.includes("数据缺口：") && html.includes('class="scheddata"'));


/* ---------- 72) 无 Key 时的降级体验 ---------- */
console.log("\n[无 Key 降级]");
ok("无 Key 时 AI 卡折叠为一行", html.includes('id="aiOpenCfg"') && html.includes("collapsed") && html.includes("未配置 AI"));
ok("折叠可展开配置", html.includes("aiSetupOpen") && html.includes("收起"));
ok("无 Key 定时简报显示规则版", html.includes("function ruleSchedText") && html.includes("【盘前简报 · 规则版】") && html.includes("规则版 · 按当前数据"));
ok("规则版有盘前/午间/盘后", html.includes("盘前简报 · 规则版") && html.includes("午间简报 · 规则版") && html.includes("盘后简报 · 规则版"));
ok("规则版可复制", html.includes("data-rule-copy") && html.includes("ruleSchedText(rc2)"));
ok("无 Key 不自动调用 AI", html.includes("maybeSchedBriefs") && html.includes("if (!hasAIKey()) return"));
ok("配置后切换 AI 深度版说明", html.includes("配置 Key 后自动切换为 AI 深度简报"));


/* ---------- 73) 悬浮菜单：立即 AI 分析 ---------- */
console.log("\n[悬浮菜单立即分析]");
ok("悬浮菜单含「立即 AI 分析」", html.includes('id="fabGen"') && html.includes("立即 AI 分析"));
ok("主操作高亮", html.includes("fabprimary") && html.includes("#aiFabMenu button.fabprimary"));
ok("未配置时点击先展开配置", html.includes("if (!hasAIKey()) { openAIConfig(); return; }"));


/* ---------- 74) 统一信号（消除卡片/弹窗互相矛盾） ---------- */
console.log("\n[统一信号]");
ok("统一信号函数", html.includes("function unifiedSignal") && html.includes("function unifyBuyAllowed"));
ok("买点弹窗统一由超短线信号触发", html.includes("maybeUshortAlert") && html.includes("if (false) { // 买卖点弹窗统一由"));
ok("统一结论不允许买入时撤销买点弹窗", html.includes("function pruneBuyAlerts") && html.includes("pruneBuyAlerts(st.code)"));
ok("信号卡显示统一结论", html.includes('id="unifiedNote"') && html.includes("统一结论："));
ok("冲突会被记录并屏蔽", html.includes("盘中出现买点（") && html.includes("已屏蔽冲突提示"));
ok("AI 以统一结论为最终口径", html.includes("以输入里的 unified 为最终结论") && html.includes("unified: (typeof lastUnified"));


/* ---------- 75) 超短线 T+1 统一买卖信号 ---------- */
console.log("\n[超短线 T+1]");
ok("超短线信号卡", html.includes('id="usBox"') && html.includes("⚡ 超短线信号（T+1）"));
ok("规则+AI 合并为统一信号", html.includes("function ushortSignal") && html.includes("aiUltraParse") && html.includes("规则买点 + AI 一致"));
ok("AI 输出 ultraShort 字段", html.includes('"ultraShort"') && html.includes("nextDayPlan") && html.includes("confidence"));
ok("T+1 时间闸门", html.includes("14:45 后不提示买入") && html.includes("14 * 60 + 45"));
ok("超短线弹窗及时提示", html.includes("function maybeUshortAlert") && html.includes("超短线买入信号（T+1）"));
ok("旧买点弹窗停用、异动卖点需持仓", html.includes("卖点弹窗必须有持仓") && html.includes('_gate.level !== "buy" && curPos().shares > 0'));
ok("无 Key 时规则版超短线可用", html.includes("规则版（未配置 AI）") && html.includes("规则买点（无 AI 确认）"));


/* ---------- 76) 立即 AI 分析可用性（状态反馈 + 超时恢复） ---------- */
console.log("\n[AI 按钮可用性]");
ok("分析状态全局提示", html.includes("aiStatusMsg") && html.includes("aiStartedAt"));
ok("点击立即给反馈", html.includes("正在启动 AI 分析…") && html.includes("AI 分析进行中…"));
ok("网络请求有超时", html.includes("function withTimeout") && html.includes("板块数据") && html.includes("15000"));
ok("超时自动恢复", html.includes("AI 分析超时（已自动恢复）") && html.includes("80000"));
ok("成功/失败都在卡内可见", html.includes("✅ AI 完成") && html.includes("❌ AI 失败："));
ok("超短线卡显示 AI 进度", html.includes("🤖 ") && html.includes("renderUshortCard"));


/* ---------- 77) 建仓建议与 AI 弹窗统一口径 ---------- */
console.log("\n[建仓建议统一]");
ok("建仓建议不再单独弹窗", html.includes("建仓建议不再单独弹窗") && !html.includes("建仓建议（\" + (ea.suitable"));
ok("建仓卡在统一结论否决时标注", html.includes("本卡区间仅作观察，不执行") && html.includes("买点弹窗统一由「⚡ 超短线信号」触发"));
ok("建仓卡 meta 同步统一结论", html.includes("不建议建仓（统一结论：不交易）"));
ok("AI 方向只用于展示不再弹窗", html.includes("st.lastAIAction = us.action") && html.includes("只记录 AI 方向供卡片展示"));
ok("空仓不会因 AI 文字弹卖出点", html.includes("空仓却弹出“卖出点”") && !html.includes("AI 实时提示（"));
ok("AI 正文买入措辞受约束", html.includes("正文里不要出现“建议买入/可以建仓/小仓试”"));


/* ---------- 78) 超短线卖出信号（持仓） ---------- */
console.log("\n[超短线卖出]");
ok("持仓时计算止盈/止损/均价", html.includes("out.sellStop") && html.includes("out.sellTake") && html.includes("out.holding"));
ok("持仓卖出触发条件", html.includes("跌破止损") && html.includes("到止盈/减仓档") && html.includes("跌破均价") && html.includes("盘中异动卖点"));
ok("未触发卖点时显示持有", html.includes("持有（设好卖点）") && html.includes("持仓中，未触发卖点"));
ok("卡片显示卖出计划价位", html.includes("止盈/减仓") && html.includes("均价 <b>") && html.includes("持仓 <b>"));
ok("卖出弹窗包含明日计划", html.includes("超短线卖出信号（T+1）") && html.includes("明日卖出计划："));
ok("空仓也展示建仓后卖出计划", html.includes("（空仓）建仓后生效"));
ok("AI 持仓必须给卖点", html.includes("若输入有持仓") && html.includes("必须给出今日卖出条件"));


/* ---------- 79) 收盘后停止盘中 AI + 定时简报补生成 ---------- */
console.log("\n[收盘后与定时补生成]");
ok("交易时段判定", html.includes("function isTradingNow") && html.includes("function isMarketClosedNow"));
ok("收盘后不再自动调用 AI", html.includes("if (!isTradingNow()) return;   // 收盘后不再自动调用 AI") && html.includes("// 收盘后不自动分析"));
ok("收盘后不弹交易提示", html.includes('st.lastAIAction = "info";') && html.includes("收盘后不再弹交易提示"));
ok("收盘后冻结盘中卡片", html.includes("closedRenderedKey") && html.includes("_freezeIntraday") && html.includes("收盘快照"));
ok("超短线卡显示收盘暂停提示", html.includes("已收盘：盘中信号与 AI 自动分析已暂停"));
ok("定时简报可当天补生成", html.includes("catchUntil") && html.includes("等待自动补生成") && html.includes("（补生成）"));
ok("定时简报超时与看护", html.includes("schedPendingAt") && html.includes("生成超时（已自动恢复") && html.includes("withTimeout(fetchSectorCtx"));
ok("补生成说明", html.includes("错过自动窗口后，当天再次打开会自动补生成"));


/* ---------- 80) 持仓冲高回落预警 ---------- */
console.log("\n[持仓走弱预警]");
ok("冲高回落观察规则（收紧+确认）", html.includes("冲高回落：自日内高点") && html.includes("_dd >= 3.0") && html.includes("_vwapDev <= -1.2") && html.includes("warnConfirmed(st.code, _p)"));
ok("明显跌破均价直接卖出", html.includes("明显跌破均价") && html.includes("_vwapDev <= -3.0"));
ok("接近止损提前预警", html.includes("接近止损 ") && html.includes("/ sellStop * 100 <= 0.6"));
ok("浮盈回撤预警", html.includes("浮盈自高点回撤") && html.includes("_peakP - _curP >= 2"));
ok("观察状态与弹窗", html.includes("冲高回落·观察（不追卖）") && html.includes("us.action !== \"warn\"") && html.includes("持仓观察（不是卖点）") && html.includes("warnAlertState"));
ok("观察不是卖点、不追跌", html.includes("不在急跌中追卖") && html.includes("才减仓") && html.includes("站回均价 "));


/* ---------- 81) AI 关键位敏感度 ---------- */
console.log("\n[AI 关键位敏感度]");
ok("AI止损/目标参与卖出触发", html.includes("跌破 AI 止损") && html.includes("到 AI 目标"));
ok("接近AI止损预警", html.includes("接近 AI 止损") && html.includes("_p - ai.stop"));
ok("卡片显示AI关键位", html.includes("AI 关键位：止损") && html.includes("us.aiStop"));
ok("持仓事件驱动AI分析", html.includes("function maybeAIHoldEvent") && html.includes("接近/到 AI 目标") && html.includes("3 分钟冷却"));
ok("AI必须给持仓关键位", html.includes("都必须填写 stop 与 target"));
ok("卖出弹窗带AI关键位", html.includes("AI止损 ") && html.includes("AI目标 "));


/* ---------- 82) 多周期指标矩阵（第一步） ---------- */
console.log("\n[多周期指标矩阵]");
ok("导出 RSI/BOLL/OBV/背离", !!(C.rsiCalc && C.bollCalc && C.obvCalc && C.volPriceDivergence));
// RSI 范围
(function () {
  const closes = [10, 10.5, 10.2, 10.8, 11, 10.9, 11.2, 11.5, 11.3, 11.6, 11.8, 11.7, 12, 12.2, 12.1, 12.4];
  const r = C.rsiCalc(closes, 14);
  ok("RSI 在 0-100 之间", r != null && r >= 0 && r <= 100, r);
})();
// BOLL 三轨顺序
(function () {
  const bars = [];
  for (let i = 0; i < 30; i++) bars.push({ o: 10 + i * 0.1, h: 10.2 + i * 0.1, l: 9.8 + i * 0.1, c: 10 + i * 0.1, v: 100 });
  const b = C.bollCalc(bars, 20, 2);
  ok("BOLL 上轨>中轨>下轨且 %B 有值", b && b.up > b.mid && b.mid > b.low && b.pos != null, b && b.pos);
})();
// OBV 与背离
(function () {
  const bars = [];
  for (let i = 0; i < 30; i++) bars.push({ o: 10, h: 10.5, l: 9.5, c: 10 + i * 0.1, v: 100 + i });
  const o = C.obvCalc(bars), d = C.volPriceDivergence(bars);
  ok("OBV 有趋势", o && (o.trend === "up" || o.trend === "down" || o.trend === "flat"));
  ok("背离取值合法", ["none", "top", "bottom"].indexOf(d) >= 0, d);
})();
ok("指标矩阵卡片", html.includes('id="mtxBox"') && html.includes("多周期指标矩阵") && html.includes('<th>RSI</th>') && html.includes('<th>BOLL</th>') && html.includes('<th>背离</th>'));
ok("矩阵渲染函数", html.includes("function buildIndicatorMatrix") && html.includes("function renderMatrixCard") && html.includes("C.rsiCalc"));
ok("AI 输入指标矩阵", html.includes("indicatorMatrix: buildIndicatorMatrix") && html.includes("指标矩阵硬要求"));


/* ---------- 83) ML 辅助分（v0.88） ---------- */
console.log("\n[ML 辅助分]");
ok("嵌入 ML 模型", html.includes("var ML_MODEL =") && html.includes("ml2-2026-11-06") && html.includes("\"algo\":\"rf\""));
ok("ML 特征数量一致", (function () {
  const m = html.match(/var ML_MODEL = (\{.*?\});/s);
  if (!m) return false;
  try {
    const o = JSON.parse(m[1]);
    return o.features.length === 51 && o.trees.length >= 100 && o.algo === "rf";
  } catch (e) { return false; }
})());
ok("ML 复算函数", html.includes("function mlBuildFeatures") && html.includes("function mlProb") && html.includes("ML_MODEL.trees") && html.includes("function mlDailyFeats"));
ok("ML 概率方向（旧导出 class0 取反）", html.includes("ML_MODEL.vClass !== 1") && html.includes("p = 1 - p"));
ok("ML 旧日志方向迁移", html.includes("st.mlProbFix") && html.includes("pVer: 2") && html.includes("Math.round(100 - Number(r.ml))"));
ok("卡片显示 ML 分", html.includes("ML 次日胜率参考") && html.includes("辅助参考，不构成交易信号"));
ok("弹窗带 ML 分", html.includes("ML次日胜率参考"));


/* ---------- 84) ML 观察记录（v0.90） ---------- */
console.log("\n[ML 观察记录]");
ok("ML 观察卡片", html.includes('id="mlLogBox"') && html.includes("ML 观察记录") && html.includes("ML 分档"));
ok("记录/评估函数", html.includes("function mlRecord") && html.includes("function mlEvalPending") && html.includes("function mlLogStats") && html.includes("function renderMLLogCard"));
ok("本地存储与评估", html.includes("save({ mlLog: st.mlLog })") && html.includes("fetchDaily(code)") && html.includes("次日"));
ok("卡片调用记录", html.includes("mlRecord(us, _mlc.pct)"));


/* ---------- 85) 卖出弹窗防刷（v0.91） ---------- */
console.log("\n[卖出弹窗防刷]");
ok("卖出防刷变量", html.includes("lastSellAlertAt") && html.includes("lastSellLow"));
ok("20分钟/新低才重弹", html.includes("_px >= lastSellLow * 0.995") && html.includes("20 * 60 * 1000"));
ok("卖出冷却20分钟", html.includes("us.action === \"buy\" ? 10 * 60 * 1000 : 20 * 60 * 1000"));


/* ---------- 86) AI 对照统计（v0.92） ---------- */
console.log("\n[AI 对照统计]");
ok("AI 对照卡片", html.includes('id="aiLogBox"') && html.includes("AI 对照统计") && html.includes("全市场累计"));
ok("AI 对照函数", html.includes("function aiLogRecord") && html.includes("function aiLogEvalPending") && html.includes("function aiLogStats") && html.includes("function renderAILogCard"));
ok("AI 记录本地存储", html.includes("save({ aiLog: st.aiLog })") && html.includes("aiEvalOne"));
ok("AI 成功后记录", html.includes("st.aiUltra = aiUltraParse(res.cards)") && html.includes("aiLogRecord()"));


/* ---------- 87) AI vs 规则冲突胜负（v0.93） ---------- */
console.log("\n[AI vs 规则冲突]");
ok("冲突统计函数", html.includes("function aiConflictStats"));
ok("四类冲突", html.includes("AI 买 / 规则不买") && html.includes("规则买 / AI 不买") && html.includes("AI 卖 / 规则不卖") && html.includes("规则卖 / AI 不卖"));
ok("AI/规则胜负计数", html.includes("AI 对 ") && html.includes("规则对 ") && html.includes("冲突合计"));


/* ---------- 88) A/B/C/D 修正（v0.94） ---------- */
console.log("\n[观察台账修正]");
ok("全市场筛选按钮", html.includes('id="mlFilterAll"') && html.includes('id="mlFilterCur"') && html.includes('id="aiFilterAll"') && html.includes('id="aiFilterCur"'));
ok("每股票每天限2条", html.includes("上午/下午各最多 1 条") && html.includes("same.length >= 2"));
ok("AI切换3分钟冷却", html.includes("切换股票：3 分钟全局冷却") && html.includes("aiGlobalAt"));
ok("来源标记", html.includes("切换触发") && html.includes("手动") && html.includes("事件触发"));


/* ---------- 89) 观察期小结（v0.95） ---------- */
console.log("\n[观察期小结]");
ok("观察期小结卡片", html.includes('id="obsBox"') && html.includes("观察期小结") && html.includes("自动生成 · 不调用 AI"));
ok("小结函数", html.includes("function obsData") && html.includes("function obsBuildSummary") && html.includes("function obsGenerate") && html.includes("function maybeAutoObsSummary"));
ok("小结触发条件", html.includes("d.days >= 7") && html.includes("d.mlEv.length >= 30") && html.includes("d.aiEv.length >= 20"));
ok("小结本地存储", html.includes("save({ obsSummary: st.obsSummary })") && html.includes("复制小结"));


/* ---------- 90) ML v3 研究 / AI 数据锚定（v0.96） ---------- */
console.log("\n[AI 数据锚定]");
ok("AI 上下文含 ML 概率", html.includes("ml.probPct") && html.includes("mlBaseRates"));
ok("AI 提示词 ML 约束", html.includes("ML 参考硬要求") && html.includes("不得据此单独给 buy/sell"));
ok("ML 卡片历史分档", html.includes("历史分档参考（测试集）") && html.includes("≥60 分约 61.0%"));

/* ---------- 91) 最小化/后台提醒（v1.00） ---------- */
console.log("\n[后台提醒]");
ok("后台轮询间隔常量", html.includes("var BG_POLL_MS = 30000") && html.includes("delay = Math.max(delay, BG_POLL_MS)"));
ok("最小化不再清空轮询", !html.includes("if (document.hidden) { clearTimeout(timer); timer = 0; }") && html.includes("setTimeout(function () { tick(false); }, BG_POLL_MS)"));
ok("通知授权提示", html.includes('id="notifyHint"') && html.includes("askNotifyPermission") && html.includes("Notification.requestPermission"));
ok("Service Worker 系统通知", html.includes("reg.showNotification") && html.includes("requireInteraction"));
ok("通知点击拉回 PWA", swSrc.includes("notificationclick") && swSrc.includes("clients.openWindow"));
ok("声音开关不再阻断系统通知", html.includes("if (st.sound) { beep(sig.level); vibrate(sig.level); }") && html.includes("notify(sig);"));
ok("后台不自动调用 AI 持仓事件", html.includes("最小化/后台时保留规则提醒"));
ok("SW 缓存升级到 v2", swSrc.includes("hk-radar-shell-v2"));

/* ---------- 92) 通知提示只弹一次 / 多标签共享（v1.01） ---------- */
console.log("\n[通知提示去重]");
ok("通知提示持久化键", html.includes("hk-radar-notify-dismissed") && html.includes("setNotifyHintClosed"));
ok("通知提示跨标签共享", html.includes('addEventListener("storage"') && html.includes("NOTIFY_HINT_KEY"));
ok("通知权限变化监听", html.includes("navigator.permissions.query") && html.includes("addEventListener(\"change\""));
ok("顶栏通知兜底按钮", html.includes('id="btnNotify"') && html.includes("onNotifyButton"));
ok("授权后发测试通知", html.includes("function notifyTest") && html.includes("桌面通知已开启"));
ok("已关闭提示不再自动弹", html.includes("notifyHintSeenRecently") && html.includes("10 * 60 * 1000"));

/* ---------- 93) 北交所 920xxx（v1.02） ---------- */
console.log("\n[北交所 920 代码]");
ok("920 代码归一化为 bj",
  C.normalizeCode("920725") === "bj920725" &&
  C.normalizeCode("920725.SH") === "bj920725" &&
  C.normalizeCode("920725.BJ") === "bj920725",
  [C.normalizeCode("920725"), C.normalizeCode("920725.SH"), C.normalizeCode("920725.BJ")]);
ok("北交所代码显示 .BJ", C.displayCode("bj920725") === "920725.BJ");
ok("北交所 secid 0.920725", C.eastmoneySecid("bj920725") === "0.920725");
ok("北交所涨跌停 30%", C.limitPctOfCode("bj920725") === 0.30);
ok("北交所每手 100 股", C.lotOf("bj920725") === 100);
ok("旧 920 自选/当前代码加载时自动迁移",
  html.includes("st.code = C.normalizeCode(st.code || C.DEFAULT_CODE)") &&
  html.includes("st.watch.map(function (c) { return C.normalizeCode(c); })"));
ok("已带 sh/sz 前缀的旧北交所代码也会纠正",
  C.normalizeCode("sh920725") === "bj920725" &&
  C.normalizeCode("sz920725") === "bj920725" &&
  C.normalizeCode("sh920725.SH") === "bj920725" &&
  C.normalizeCode("sh688018") === "sh688018" &&
  C.normalizeCode("sz300620") === "sz300620",
  [C.normalizeCode("sh920725"), C.normalizeCode("sz920725"), C.normalizeCode("sh688018")]);
ok("持仓/计划/名称随代码一起迁移",
  html.includes("function migrateCodeMap") &&
  html.includes("st.pos = migrateCodeMap(st.pos)") &&
  html.includes("st.trade = migrateCodeMap(st.trade)") &&
  html.includes("st.plans = migrateCodeMap(st.plans)") &&
  html.includes("st.names = migrateCodeMap(st.names)"));
(() => {
  const hBse = makeHarness({
    code: "sh920725", watch: ["sh920725", "920725.SH", "bj920725"],
    names: { sh920725: "惠丰钻石" }, pos: { sh920725: { shares: 100, cost: 66 } },
    plans: {}, trade: {}, lastFired: {}, sound: false, chartMode: "min",
  }, () => null);
  let threwBse = null;
  try { hBse.run(coreSrc); hBse.run(uiSrc); } catch (e) { threwBse = e; }
  const bseChips = hBse.deep("chips");
  ok("旧 sh920725 不会和多股监控的 bj920725 并存", !threwBse &&
    (bseChips.match(/920725\.BJ/g) || []).length === 1 && bseChips.indexOf("920725.SH") < 0,
    { threw: threwBse && threwBse.message, chips: bseChips.slice(0, 300) });
})();
ok("批量快照可解析 bj920725", (() => {
  const q = C.parseBatchSnapshot('v_bj920725="62~惠丰钻石~920725~69.78~65.91~65.62~26254~15350~10903~69.53~2~69.51~2~69.50~16~69.49~36~69.45~10~69.78~27~69.83~3~69.84~15~69.88~6~69.90~8";');
  return q.bj920725 && q.bj920725.price === 69.78 && Math.abs(q.bj920725.chgPct - (69.78 / 65.91 - 1) * 100) < 1e-6;
})());

/* ---------- 94) 智能止盈 / 观察去重（v1.03） ---------- */
console.log("\n[智能止盈与观察去重]");
ok("目标达到后先判断趋势，不机械卖出",
  html.includes("var _smartTake") && html.includes("var _smartAi") &&
  html.includes("if (_targetHit && !_smartTake)") && html.includes("if (ai && ai.target != null && _p != null && _p >= ai.target && !_smartAi)"));
ok("移动止盈使用高点/ATR/VWAP",
  html.includes("var _trailStop") && html.includes("_atrV * 1.2") &&
  html.includes("_dayHigh * 0.015") && html.includes("_vwap * 0.995"));
ok("跌破移动止盈才卖剩余", html.includes("跌破移动止盈 ") && html.includes("移动止盈：跌破 "));
ok("目标已达只提示一次",
  html.includes("us.targetReached && us.action !== \"sell\"") &&
  html.includes(":target:") && html.includes("12 * 60 * 60 * 1000"));
ok("走弱观察需持续确认",
  html.includes("function warnConfirmed") && html.includes("45 * 1000") && html.includes("warnConfirmed(st.code, _p)"));
ok("观察弹窗按新低+30分钟去重",
  html.includes("warnAlertState") && html.includes("_ws.low * 0.998") && html.includes("30 * 60 * 1000"));
ok("观察文案明确不追卖", html.includes("持仓观察（不是卖点）") && html.includes("不在急跌中追卖"));
ok("AI 卖点在强趋势里延后", html.includes("out.aiSellDeferred") && html.includes("AI 建议减仓，但趋势未坏"));
ok("卡片显示目标已达与移动止盈", html.includes("us.targetReached") && html.includes("已到，但趋势未坏") && html.includes("us.trailStop"));

/* ---------- 95) 行为：目标 172.50 已到、现价 175.61、趋势未坏 → 不机械卖 ---------- */
console.log("\n[智能止盈行为模拟]");
const hSmart = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 100, cost: 166.18, realized: 0 } },
  plans: { sh603083: {
    takes: [{ id: "T1", lo: 172.50, hi: 174, short: "减仓", label: "减仓区" }],
    reds: [{ id: "R1", at: 161.99, dir: "below", level: "warn", short: "止损", label: "跌破 161.99：止损" }],
    buys: [], maxShares: 100, lossBudget: 5000, hardStopFloor: null,
    vwapBand: 1.5, roundTripCostPct: 1.2, levels: [161.99]
  } },
  trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? smartSellPayload() : null));
let smartThrew = null;
try { hSmart.run(coreSrc); hSmart.run(uiSrc); } catch (e) { smartThrew = e; }
ok("智能止盈场景执行无异常", !smartThrew, smartThrew && smartThrew.message);
await new Promise((r) => setTimeout(r, 450));
const _smartTxt = hSmart.deep("usBox");
ok("目标已达但强趋势：卡片提示不机械清仓", _smartTxt.includes("目标") && _smartTxt.includes("趋势未坏"), _smartTxt.slice(0, 200));
ok("目标已达但强趋势：不显示卖出信号", !_smartTxt.includes("超短线卖出/减仓"), _smartTxt.slice(0, 200));
ok("目标已达但强趋势：给出移动止盈", _smartTxt.includes("移动止盈") && _smartTxt.includes("175."), _smartTxt.slice(0, 260));

/* ---------- 96) 板块/热点/大盘进入规则信号（v1.04） ---------- */
console.log("\n[板块/热点信号集成]");
ok("板块上下文含行业排名/概念热点/龙头",
  html.includes("hotConcepts") && html.includes("m:90+t:3") && html.includes("boardRank") &&
  html.includes("conceptBoards") && html.includes("loadConcepts"));
ok("板块/热点后台刷新并节流",
  html.includes("function refreshSectorMarket") && html.includes("refreshSectorMarket(false)") &&
  html.includes("120000") && html.includes("lastSectorCtx"));
ok("环境弱时买入信号降级",
  html.includes("function sectorMarketInfo") && html.includes("板块/热点偏弱") &&
  html.includes("out.buy = false") && html.includes("sectorVeto"));
ok("环境强时目标/卖点先看持仓趋势",
  html.includes("_sectorStrong") && html.includes("_holdStrong") &&
  html.includes("_targetHit && _holdStrong") && html.includes("_sectorStrong && _p != null && _vwap"));
ok("AI 必须分析板块/热点并输出 sectorView",
  html.includes("板块/热点硬要求") && html.includes("sectorView") &&
  html.includes("热点强但个股不跟，不追") && html.includes("sectorView:"));
ok("信号卡与弹窗展示板块/热点",
  html.includes("板块/热点：") && html.includes("us.sectorInfo") &&
  html.includes("sectorBriefText") && html.includes("_secTxt"));
ok("大盘均值进入 AI 上下文",
  html.includes("marketAvg") && html.includes("marketAvg: (function"));
ok("大盘/板块卡展示热点",
  html.includes("◆ 板块/热点") && html.includes("sectorBriefText(_sm0)"));
ok("过滤涨停/昨日连板等伪热点",
  html.includes("themeNoise") && html.includes("昨日|涨停|跌停") && html.includes("hotConcepts = rows.filter"));

/* ---------- 97) 一键同步公告名单（v1.08 起） ---------- */
console.log("\n[公告名单同步]");
ok("版本号升到 v1.24", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("自选卡含同步公告按钮", html.includes('id="btnWatchExport"') && html.includes("同步公告"));
ok("本机卡含动态同步公告按钮", html.includes('id="btnWatchExport2"') && html.includes("exportWatchlistForCollector"));
ok("导出的 JSON 含 codes/names/kind", html.includes('kind: "watchlist"') && html.includes("codes: codes") && html.includes("names: names"));
ok("同步按钮已绑定事件", html.includes('$("btnWatchExport")') && html.includes('t.id === "btnWatchExport2"'));
ok("公告任务先同步再采集", (() => {
  const ps = fs.readFileSync(path.join(ROOT, "scripts", "run_scheduled_task.ps1"), "utf8");
  return ps.includes("sync_pwa_watchlist.py") && ps.indexOf("sync_pwa_watchlist.py") < ps.indexOf("collect_announcements.py", ps.indexOf('"announcements"'));
})());

/* ---------- 98) 定时简报公告过滤（v1.09） ---------- */
console.log("\n[简报公告过滤]");
ok("公告取20条再过滤，只留最多3条/72小时",
  html.includes("page_size=20") && html.includes("ANN_MAX = 3") && html.includes("ANN_WINDOW_H = 72") && html.includes("out.slice(0, ANN_MAX)"));
ok("过滤 H 股翌日披露/月报表/股东会等例行公告",
  html.includes("ANN_ROUTINE_RE") && html.includes("翌日披露|证券变动月报表") && html.includes("股东大会|股东会|法律意见书"));
ok("公告分类 risk/catalyst/neutral 且标注 material/ageH",
  html.includes("function annKind") && html.includes('return "risk"') && html.includes('return "catalyst"') && html.includes("material: kind !== \"neutral\"") && html.includes("ageH:"));
ok("公告按风险>催化>中性、再按日期倒序",
  html.includes('a.kind === "risk" ? 0') && html.includes("return b.date.localeCompare(a.date)"));
ok("简报数据行标注公告条数与日期",
  html.includes("var annDates = []") && html.includes('"公告 " + extras.announcements.length + " 条"'));
ok("Prompt 含公告硬规则（不代表涨跌方向/禁止编造/不单独触发买卖）",
  html.includes("公告规则：announcements 仅是事件信息") && html.includes("不代表涨跌方向") && html.includes("公告不得单独触发买卖"));

/* ---------- 99) 公告缓存口径与盘后简报（v1.10） ---------- */
console.log("\n[公告缓存与盘后简报]");
ok("公告成功但无有效项返回空数组，不误报数据缺口",
  html.includes("function annParseItems") && html.includes("return out.slice(0, ANN_MAX);"));
ok("公告请求失败重试一次后才标记失败",
  html.includes("return once().catch") && html.includes("setTimeout(resolve, 800)") && html.includes(".catch(function () { return null; })"));
ok("简报记录带公告口径版本与条数",
  html.includes("ANN_CTX_VER") && html.includes("annVer: ANN_CTX_VER") && html.includes("annCount:"));
ok("旧口径简报会重新生成/提示重新生成",
  html.includes("ent[d.key].annVer === ANN_CTX_VER") && html.includes("staleAnn") && html.includes("公告口径已更新，请点「重新生成」"));
ok("盘后 Prompt 要求写公告与风险（仅在有数据时）",
  html.includes("④公告与风险（仅在有数据时写") && html.includes("四、公告与风险提示（仅在有数据时写"));

/* ---------- 100) 东财公告 Referer 拦截（v1.11） ---------- */
console.log("\n[公告跨域 Referer]");
ok("公告请求关闭 Referer，避免东财 567 拦截",
  html.includes('referrerPolicy: "no-referrer"') && html.includes('credentials: "omit"'));
ok("代码注释说明 GitHub Pages Referer 会触发 567",
  html.includes("GitHub Pages 的 Referer 返回 567 HTML") && html.includes("关闭 Referer 后浏览器可直接取到 JSON"));

/* ---------- 101) 前5插页与轻量预警（v1.13） ---------- */
console.log("\n[前5插页与轻量预警]");
ok("页面含前5插页容器", html.includes('id="monitorTabs"') && html.includes("monitorTabs") && html.includes("renderMonitorTabs"));
ok("前5插页优先使用点选顺序", html.includes("function monitorCodes()") && html.includes("st.monitorTop") && html.includes("function promoteMonitorCode"));
ok("点选前5之外的自选股会顶替第5只", html.includes("var next = [code].concat(cur).slice(0, 5)") && html.includes("save({ monitorTop: next })") && html.includes("promoteMonitorCode(code)"));
ok("前5轻量预警跳过当前股票/非A股", html.includes("function monitorTop5Alerts()") && html.includes("if (code === st.code) { multiAlertSnap[code] = multiSnapOf(q); continue; }") && html.includes('C.marketOf(code) !== "cn"'));
ok("前5预警一次最多2条", html.includes("fired >= 2") && html.includes("multiTabState[code]"));
ok("弹窗标题按信号股票显示", html.includes('var topCode = top.code || st.code') && html.includes('titleEl.setAttribute("data-code"'));
ok("桌面通知按信号股票跳转", html.includes("sig.code = alertCode; sig.name = alertName;") && html.includes("var sigCode = sig.code || st.code"));
ok("前5插页点击切换当前股票", html.includes("btn.addEventListener(\"click\", function () { switchTo(btn.getAttribute(\"data-code\")); })"));

/* ---------- 102) 5 插页单行不横向滚动（v1.15） ---------- */
console.log("\n[5插页单行布局]");
ok("插页容器使用5列网格，不再横向滚动",
  html.includes("#monitorTabs{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))") &&
  !html.includes("#monitorTabs{display:flex;gap:6px;overflow-x:auto"));
ok("插页卡片可压缩不撑宽",
  html.includes(".mtab{min-width:0;width:100%") && html.includes("box-sizing:border-box"));
ok("窄屏下字号/间距自适应",
  html.includes("@media (max-width:520px)") && html.includes(".mtab .mtn{font-size:10px}"));

/* ---------- 103) ML 市场环境闸门 + 前向台账导出（v1.16） ---------- */
console.log("\n[ML 环境闸门与台账导出]");
ok("ML 环境闸门：弱环境不可用",
  html.includes("function mlRegimeInfo()") && html.includes("out.usable = false") &&
  html.includes('out.reason = "板块/大盘偏弱：ML 高分不加强看多，只作风险参考"'));
ok("ML 环境信息进入 AI 上下文",
  html.includes("regime: reg0") && html.includes("usable: !!reg0.usable") &&
  html.includes("弱环境不得用高分加强看多"));
ok("AI Prompt 含 ML 环境闸门硬规则",
  html.includes("ML 环境闸门：输入 ml.regime") &&
  html.includes("ml.regime.usable=false（弱环境）") &&
  html.includes("禁止用 ML 高分支持买入或加强看多"));
ok("信号卡显示市场环境与 ML 权重",
  html.includes("市场环境：<b>") && html.includes("ML 权重：<b>") &&
  html.includes("仅参考，不加强结论"));
ok("ML 台账导出函数与按钮",
  html.includes("function mlLogExport()") && html.includes('id="mlLogExport"') &&
  html.includes('kind: "ml-forward-log"') && html.includes("entries: rows"));
ok("ML 台账含已评估/待评估与分档统计",
  html.includes("本地前向：已评估") && html.includes("待评估") &&
  html.includes("stats: {") && html.includes("evaluated: stt.total"));
ok("前向样本不足提示",
  html.includes("样本不足 30，胜率/收益只作参考"));
ok("ML 观察卡显示当前市场环境",
  html.includes("当前市场环境：<b>") && html.includes("ML 使用：<b>"));

/* ---------- 104) 前5异动提醒：不依赖持仓/计划（v1.17） ---------- */
console.log("\n[前5异动提醒]");
ok("前5异动保存上一轮快照", html.includes("multiAlertSnap") && html.includes("multiAlertDay") && html.includes("multiSnapOf(q)"));
ok("前5异动规则不依赖持仓/计划", html.includes("function pickMultiGenericHit") && html.includes("if (!hit) hit = pickMultiGenericHit(q, prev);"));
ok("前5异动覆盖日内新高/新低", html.includes("创日内新高") && html.includes("创日内新低"));
ok("前5异动覆盖急拉/急跌与均价", html.includes("15秒急拉") && html.includes("15秒急跌") &&
  html.includes("站上日内均价") && html.includes("跌破日内均价"));
ok("前5异动状态徽章", html.includes('newhigh: "日内新高"') && html.includes('surge: "急拉"') && html.includes('vwapDown: "跌破均价"'));
ok("前5异动仍限制一次最多2条", html.includes("fired >= 2") && html.includes("multiAlertSnap[code] = multiSnapOf(q)"));

/* ---------- 105) 重点5只 AI 轻量跟踪（v1.18） ---------- */
console.log("\n[重点5只 AI 跟踪]");
ok("AI 卡含前5只一起开关且默认开启",
  html.includes('id="aiTop5"') && html.includes("前5只一起") &&
  html.includes("var _top5On = st.aiTop5 !== false") && html.includes("save({ aiTop5: st.aiTop5 })"));
ok("立即AI在前5只模式改走批量分析（当前股在重点5只内）",
  html.includes("if (!forceSingle && top5AIMode() && monitorCodes().length >= 2 && (_inTop5 || !manual))") &&
  html.includes("generateTop5AIBrief(manual)"));
ok("批量上下文覆盖5只并带持仓/计划",
  html.includes("function buildTop5AIContext") && html.includes("stocks: rows") &&
  html.includes("position: position") && html.includes("plan: top5PlanOf(code)"));
ok("批量 Prompt 要求每只输出 JSON 与条件",
  html.includes("function top5AISystemPrompt") && html.includes("每只都要出现在 items") &&
  html.includes("action\":\"buy|add|hold|watch|reduce|clear|wait") && html.includes("14:45 后不提示买入"));
ok("一次请求覆盖5只并渲染跟踪卡",
  html.includes("function callTop5AI") && html.includes('id="top5AICard"') &&
  html.includes("function renderTop5AICard") && html.includes("一次请求覆盖"));
ok("实时跟踪覆盖5只异动并触发批量分析",
  html.includes("function top5RealtimeTrigger") && html.includes("创日内新高") &&
  html.includes("接近止损") && html.includes("generateTop5AIBrief(false)"));
ok("前5只行情/板块按需拉取并缓存",
  html.includes("function ensureTop5Live") && html.includes("function fetchTop5SectorData") &&
  html.includes("top5SectorCache") && html.includes("5 * 60 * 1000"));
ok("AI 跟踪提示有冷却且不重复轰炸",
  html.includes("function top5AIAlerts") && html.includes('"top5ai:" + it.rawCode') &&
  html.includes("3 * 60 * 1000") && html.includes("fired < 2"));

/* ---------- 106) 前5只独立心跳与更灵敏异动（v1.19） ---------- */
console.log("\n[前5只独立心跳]");
ok("前5只有独立心跳，不再依赖当前股票请求链",
  html.includes("function multiTick()") && html.includes("setInterval(function () { multiTick(); }, 5000)"));
ok("前5只按A股时段判断，不用当前港股/美股时段",
  html.includes("function cnTradingNow()") && html.includes('C.marketPhase(new Date(), "sh000001")') &&
  html.includes("if (!cnTradingNow()) return;"));
ok("多股请求有并发锁，避免叠请求",
  html.includes("var multiBusy = false") && html.includes("if (multiBusy) return Promise.resolve(multiLive || {})") &&
  html.includes("multiBusy = false; return x;"));
ok("新高/新低条件放宽，不再要求贴着极值且涨跌≥1.2%",
  html.includes("chg >= 0.8 && px >= high * 0.995") && html.includes("chg <= -0.8 && px <= low * 1.005"));
ok("15秒急拉/急跌阈值降到0.6%",
  html.includes("if (d >= 0.6)") && html.includes("if (d <= -0.6)"));
ok("新增翻红/翻绿与均价穿越提醒",
  html.includes('kind: "turnUp"') && html.includes('kind: "turnDown"') &&
  html.includes("翻红站上昨收") && html.includes("翻绿跌破昨收"));
ok("徽章覆盖翻红/翻绿",
  html.includes('turnUp: "翻红"') && html.includes('turnDown: "翻绿"'));

/* ---------- 107) 观察池审计修复（v1.20） ---------- */
console.log("\n[观察池审计修复]");
const stPick = C.rankPoolCandidates({ up: [{ code: "sz002360", name: "ST同德", price: 3.76, chgPct: 1.3, high: 3.8, low: 3.7, volRatio: 1.5, turnover: 4, flowAmt: 1e8, flowPct: 8 }] }, { limit: 5 });
ok("ST/退市股不进入观察池", stPick.picks.length === 0, stPick.picks.map((p) => p.name));
const nPick = C.rankPoolCandidates({ up: [{ code: "sh600001", name: "N新股", price: 20, chgPct: 2, high: 20.2, low: 19, volRatio: 1.5, turnover: 4, flowAmt: 1e8, flowPct: 8 }] }, { limit: 5 });
ok("N/C 开头新股不进入观察池", nPick.picks.length === 0, nPick.picks.map((p) => p.name));
ok("验证口径版本化，旧缓存会重算",
  html.includes("POOL_VERIFY_VER = 5") && html.includes("p.verify.ver !== POOL_VERIFY_VER") &&
  html.includes("ver: POOL_VERIFY_VER"));
const vv = C.poolVerifyStats([{ code: "x", close: 10 }], { x: [{ date: "2026-10-24", o: 10.2, c: 9.8, h: 10.5 }] }, "2026-10-23");
ok("收盘/最高口径不再复制开盘",
  vv && Math.abs(vv.avgPct - 2) < 0.01 && Math.abs(vv.avgClosePct + 2) < 0.01 && Math.abs(vv.avgMaxPct - 5) < 0.01,
  vv && { open: vv.avgPct, close: vv.avgClosePct, max: vv.avgMaxPct });
ok("增加“次日开盘买→收盘卖”独立口径",
  vv && Math.abs(vv.avgIntraPct + 3.9216) < 0.01 && vv.nIntra === 1 && vv.upIntra === 0,
  vv && { intra: vv.avgIntraPct, n: vv.nIntra });

/* ---------- 108) 观察池 v1.21：行业约束、扣费口径、样本提示 ---------- */
console.log("\n[观察池 v1.21]");
ok("榜单解析保留成交额字段", html.includes("amount: x.f6") && html.includes("amount: num(it.amount)"));
const sameInd = ["sh600011", "sh600012", "sh600013", "sh600014"].map((code) => ({
  code, name: "同行业", price: 20, chgPct: 2, high: 20.2, low: 19, volRatio: 1.5,
  turnover: 4, flowAmt: 1e8, flowPct: 8, amount: 9e8, industry: "测试行业",
}));
const capped = C.rankPoolCandidates({ up: sameInd }, { limit: 10, mix: false, maxIndustry: 3 });
ok("同行业最多 3 只", capped.picks.length === 3, capped.picks.map((p) => p.code));
ok("验证统计含扣费后开→收", vv && Math.abs((vv.netIntraPct ?? 0) - (-4.1716)) < 0.01,
  vv && { intra: vv.avgIntraPct, net: vv.netIntraPct });
ok("累计统计含扣费后开→收与样本不足提示",
  html.includes("all.netIntra") && html.includes("样本仅") && html.includes("开→收扣费后"));
ok("版本与防透支说明更新到 v1.24",
  html.includes("v1.25") && html.includes("同行业最多3只"));
ok("样本不足提示不继承 60px 宽度", html.includes('class="sigwhy poolwarn"') && !html.includes('class="sigwhy ld"'));

/* ---------- 109) 实时分析简报：前5只 AI 回填与单只分析（v1.22） ---------- */
console.log("\n[实时分析简报 v1.22]");
ok("前5只 AI 结果可回填当前股简报",
  html.includes("function aiTop5ItemFor") && html.includes("function aiTop5BriefFor") && html.includes("useTop5"));
ok("当前股不在重点5只时可单只分析",
  html.includes('id="anaSingle"') && html.includes("generateAIBrief(true, true)"));
ok("手动分析当前不在重点5只时不会强制走批量",
  html.includes("!forceSingle && top5AIMode() && monitorCodes().length >= 2 && (_inTop5 || !manual)") &&
  html.includes("_inTop5"));
ok("前5只 AI 完成后刷新实时简报",
  html.includes("renderTop5AICard();") && html.includes("renderAnalysisCard(true);"));
ok("刷新时保留前5只 AI 结果对象",
  html.includes("_top5HasResult") && html.includes("else if (!_top5HasResult) st.aiTop5 = true;"));
ok("版本升到 v1.24", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

/* ---------- 110) 智能弹窗复核闸门（v1.24） ---------- */
console.log("\n[智能弹窗复核 v1.24]");
ok("弹窗先过智能闸门", html.includes("function smartAlertGate") && html.includes("function fire(sig") && html.includes("fireNow(sig"));
ok("AI复核提示", html.includes("ALERT_REVIEW_SYSTEM") && html.includes("function aiAlertReview") && html.includes("AI复核"));
ok("本地环境闸门", html.includes("function alertLocalReview") && html.includes("板块强、价仍在均价上方，不机械卖"));
ok("前5只信息类只更新插页", html.includes('if (hit.level === "info")') && html.includes("changed = true;"));
ok("复核日志与频控", html.includes("alertReviews") && html.includes("90 * 1000") && html.includes("count >= 3"));
ok("版本升到 v1.24", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

/* ---------- 111) 弹窗卖出守卫（v1.24）：低点缩量/开盘急跌不追卖 ---------- */
console.log("\n[弹窗卖出守卫 v1.24]");
ok("有本地卖出守卫", html.includes("function alertSellGuard") && html.includes("function alert5mShrink"));
ok("卖出守卫识别开盘噪声/日内低点/动态支撑",
  html.includes("开盘前30分钟噪声大") && html.includes("日内低点2%内") && html.includes("动态支撑不是硬止损"));
ok("止损来源可区分 plan/cost/dynamic",
  html.includes("sellStopSource") && html.includes('sellStopSource = "plan"') && html.includes('sellStopSource = "dynamic"'));
ok("智能闸门先过卖出守卫", html.includes("var sg = alertSellGuard") && html.includes("applyAlertReview(sig, px, c, nm, sg, true)"));
ok("同票90秒重复只抑制不确认",
  html.includes("同一只票90秒内已复核过：不重复弹窗") && !html.includes("if (alertAIState.last[c] && now - alertAIState.last[c] < 90 * 1000) {\n      var lr2"));
ok("AI复核硬规则含低点缩量与动态止损",
  html.includes("价格在日内低点2%以内且5分钟量能萎缩时") && html.includes("动态支撑不是硬止损"));
ok("版本升到 v1.24", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

/* ---------- 112) 观察池 P0–P2（v1.25）：交易日/去重/弃权/技术+板块/AI复核 ---------- */
console.log("\n[观察池 P0-P2 v1.25]");
ok("P0 交易日守卫与周末拒绝", html.includes("function poolTradingDay") && html.includes("今天不是交易日（周末）"));
ok("P0 picks 签名去重", html.includes("function poolSignature") && html.includes("seenSig[sig]") && html.includes("dupSkipped"));
ok("P0 弃权阈值与原因", html.includes("POOL_MIN_PICKS = 3") && html.includes("POOL_MIN_TOP_SCORE = 10") && html.includes("今日弃权，不硬凑推荐"));
ok("P0 台账导出", html.includes("function poolExport") && html.includes("hk-radar-pool-ledger-") && html.includes("pool-ledger"));
ok("P1 行业榜/技术/增强", html.includes("function fetchIndustryBoardMap") && html.includes("function computePoolTech") && html.includes("function enrichPoolCandidates"));
ok("P1 技术指标计算", html.includes("function poolSma") && html.includes("function poolRsi") && html.includes("function poolAtr") && html.includes("MA20下"));
ok("P2 AI 只允许 keep/watch/reject", html.includes("function poolAISystemPrompt") && html.includes("keep|watch|reject") && html.includes("绝对不能新增股票"));
ok("P2 AI 解析/调用/失败回退", html.includes("function parsePoolAI") && html.includes("function callPoolAI") && html.includes("function generatePoolAIReview") && html.includes("aiError"));
ok("P2 AI 手动按钮与自动开关", html.includes('id="btnPoolAI"') && html.includes('id="chkPoolAI"') && html.includes("aiPoolAuto"));
const poolToday = C.todayStr();
const hP = makeHarness({ watch: [], aiKey: "sk-test", aiPoolAuto: false,
  pools: [{ date: poolToday, genAt: Date.now(), algo: "v1.25", listsOk: 5, listsTotal: 5, source: "em",
    market: { upRatio: 0.7, avgChg: 1.25, boards: 30 }, abstain: false,
    picks: [
      { code: "sh600001", name: "测试甲", price: 20, chgPct: 2.1, score: 18, enhScore: 23, industry: "银行", industryChg: 1.8, industryRank: 4, volRatio: 1.5, turnover: 4, flowAmt: 1e8, tech: { rsi: 58, ma20: 19.5, atrPct: 3.1, volRatio5_20: 1.2 }, reasons: ["站上MA20"], risks: [] },
      { code: "sh600002", name: "测试乙", price: 12, chgPct: 1.2, score: 14, enhScore: 17, industry: "银行", industryChg: 1.8, industryRank: 4, volRatio: 1.3, turnover: 3, flowAmt: 6e7, tech: { rsi: 52, ma20: 11.8, atrPct: 2.6, volRatio5_20: 1.1 }, reasons: [], risks: [] },
      { code: "sh600003", name: "测试丙", price: 30, chgPct: 1.8, score: 13, enhScore: 15, industry: "半导体", industryChg: 3.2, industryRank: 2, volRatio: 1.6, turnover: 5, flowAmt: 9e7, tech: { rsi: 62, ma20: 29.1, atrPct: 4.2, volRatio5_20: 1.4 }, reasons: [], risks: [] },
      { code: "sh600004", name: "测试丁", price: 40, chgPct: 0.8, score: 12, enhScore: 14, industry: "半导体", industryChg: 3.2, industryRank: 2, volRatio: 1.2, turnover: 3, flowAmt: 5e7, tech: { rsi: 55, ma20: 39.5, atrPct: 3.0, volRatio5_20: 1.1 }, reasons: [], risks: [] },
      { code: "sh600005", name: "测试戊", price: 50, chgPct: 1.1, score: 11, enhScore: 12, industry: "医药", industryChg: 0.5, industryRank: 12, volRatio: 1.4, turnover: 4, flowAmt: 4e7, tech: { rsi: 50, ma20: 50.5, atrPct: 3.8, volRatio5_20: 1.0 }, reasons: [], risks: [] }
    ] }] }, () => null);
let poolThrew = null;
try { hP.run(coreSrc); hP.run(uiSrc); } catch (e) { poolThrew = e; }
ok("观察池渲染无异常", !poolThrew, poolThrew && poolThrew.message);
await new Promise((r) => setTimeout(r, 300));
const poolTxt = hP.deep("poolBox");
ok("观察池显示市场环境与增强分", poolTxt.includes("市场/板块") && poolTxt.includes("分"), poolTxt.slice(0, 300));
ok("观察池显示 AI复核/导出台账/自动复核", poolTxt.includes("AI复核") && poolTxt.includes("导出台账") && poolTxt.includes("自动复核"), poolTxt.slice(0, 400));

/* ---------- 113) 分批持仓与做 T 台账（v1.26） ---------- */
console.log("\n[分批持仓与做T v1.27]");
ok("持仓明细 DOM 与按钮", html.includes('id="lotSummary"') && html.includes('id="btnLotBuy"') && html.includes('id="btnLotSell"') && html.includes('id="btnLotT"'));
ok("分批持仓函数", html.includes("function ensureLots") && html.includes("function syncPosFromLots") && html.includes("function submitLotForm") && html.includes("function renderLotBox"));
ok("版本升到 v1.30", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
const clickEl = (h, id) => { const el = h.byId(id); (el.listeners.click || []).forEach((f) => f({ target: el })); };
const hL = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 100, cost: 439, realized: 0 } }, plans: {}, trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? aSharePayload() : null));
let threwL = null;
try { hL.run(coreSrc); hL.run(uiSrc); } catch (e) { threwL = e; }
ok("分批持仓页面无异常", !threwL, threwL && threwL.message);
await new Promise((r) => setTimeout(r, 350));
ok("底仓自动生成明细", hL.saved().lots && hL.saved().lots.sh603083 && hL.saved().lots.sh603083.length === 1, hL.saved().lots);
ok("底仓可用数量", hL.deep("lotSummary").includes("可用 100"), hL.deep("lotSummary"));
// 第一次加仓 100 股 @492
clickEl(hL, "btnLotBuy"); hL.byId("lotShares").value = "100"; hL.byId("lotPrice").value = "492"; clickEl(hL, "lotSave");
// 第二次加仓 100 股 @510
clickEl(hL, "btnLotBuy"); hL.byId("lotShares").value = "100"; hL.byId("lotPrice").value = "510"; clickEl(hL, "lotSave");
const posL = hL.saved().pos.sh603083;
ok("两次加仓后总股数 300", posL.shares === 300, posL);
ok("两次加仓后均价约 480.33", Math.abs(posL.cost - 480.333) < 0.01, posL.cost);
ok("明细共 3 笔", hL.saved().lots.sh603083.length === 3, hL.saved().lots.sh603083.length);
ok("今日买入锁定 200", hL.deep("lotSummary").includes("今日买入锁定 200"), hL.deep("lotSummary"));
// 卖出旧仓 100 股 @520
clickEl(hL, "btnLotSell"); hL.byId("lotShares").value = "100"; hL.byId("lotPrice").value = "520"; clickEl(hL, "lotSave");
const posS = hL.saved().pos.sh603083;
ok("卖出旧仓后总股数 200", posS.shares === 200, posS);
ok("卖出旧仓后可用 0", hL.deep("lotSummary").includes("可用 0"), hL.deep("lotSummary"));
ok("卖出旧仓产生已实现盈亏", Number(hL.saved().pos.sh603083.realized) > 0, hL.saved().pos.sh603083.realized);
// 独立测试多次做 T：底仓 300，允许两次 T 各 100 股
const hT = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 300, cost: 439, realized: 0 } }, plans: {}, trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? aSharePayload() : null));
try { hT.run(coreSrc); hT.run(uiSrc); } catch (e) {}
await new Promise((r) => setTimeout(r, 300));
clickEl(hT, "btnLotT"); hT.byId("lotShares").value = "100"; hT.byId("lotPrice").value = "520"; hT.byId("lotBuyPrice").value = "500"; clickEl(hT, "lotSave");
clickEl(hT, "btnLotT"); hT.byId("lotShares").value = "100"; hT.byId("lotPrice").value = "530"; hT.byId("lotBuyPrice").value = "510"; clickEl(hT, "lotSave");
const trT = hT.saved().trade.sh603083;
ok("同一天可记录两次做 T", trT && trT.count === 2, trT);
ok("两次 T 后总股数仍 300", hT.saved().pos.sh603083.shares === 300, hT.saved().pos.sh603083);
ok("两次 T 后有 2 笔 T 记录", (hT.saved().tx.sh603083 || []).filter((x) => x.type === "t").length === 2, hT.saved().tx && hT.saved().tx.sh603083);
// 复现“原有100底仓没填、先加两笔各100”的场景：补填底仓后应为300
const hB = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 0, cost: 0, realized: 0 } }, plans: {}, trade: {}, lastFired: {},
  lots: { sh603083: [] }, tx: { sh603083: [] }
}, (code) => (code === "sh603083" ? aSharePayload() : null));
try { hB.run(coreSrc); hB.run(uiSrc); } catch (e) {}
await new Promise((r) => setTimeout(r, 300));
clickEl(hB, "btnLotBuy"); hB.byId("lotShares").value = "100"; hB.byId("lotPrice").value = "491"; clickEl(hB, "lotSave");
clickEl(hB, "btnLotBuy"); hB.byId("lotShares").value = "100"; hB.byId("lotPrice").value = "510"; clickEl(hB, "lotSave");
ok("未填底仓时两笔加仓只有 200", hB.saved().pos.sh603083.shares === 200, hB.saved().pos.sh603083);
clickEl(hB, "btnLotBase"); hB.byId("lotShares").value = "100"; hB.byId("lotPrice").value = "439"; clickEl(hB, "lotSave");
const posB = hB.saved().pos.sh603083;
ok("补填底仓后总股数 300", posB.shares === 300, posB);
ok("补填底仓后均价约 480", Math.abs(posB.cost - 480) < 0.01, posB.cost);
ok("补填底仓后可用 100", hB.deep("lotSummary").includes("可用 100"), hB.deep("lotSummary"));

console.log("\n[统一弹窗判定 v1.30]");
ok("卡片读取统一判定缓存", html.includes("var alertGateMap = {};") && html.includes("var _g = alertGateMap[st.code]"));
ok("未确认的卖出信号会降级为观察", html.includes("减仓观察（未确认）") && html.includes("us.gateNote"));
ok("弹窗复核写回统一判定", html.includes("function setAlertGateDecision") &&
  html.includes("setAlertGateDecision(code, decision"));
ok("卡片显示统一判定原因", html.includes("if (us.gateNote) h +="));
ok("版本升到 v1.30", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[统一最终结论 v1.30]");
ok("最终结论函数存在", html.includes("function finalVerdict(code)"));
ok("AI前5优先于规则", html.includes('source: "AI前5"') && (html.includes('source: "弹窗复核"') || html.includes('source: "AI复核"')));
ok("超短线卡使用最终结论", html.includes("最终结论（") && html.includes("us.finalNote"));
ok("智能信号卡显示最终结论", html.includes("_fvSig") && html.includes("规则评分 "));
ok("历史异动标注不代表当前", html.includes("历史记录，不代表当前结论"));
ok("版本升到 v1.30", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[已实现盈亏与风险预算 v1.30]");
const coreV = h1.win.RADAR_CORE;
const evProfit = coreV.evaluateSignals(
  { price: 538, vwap: 538, vwapDevPct: 0, changePct: 7.4, volRatio: 1.2 },
  { shares: 200, cost: 501, realized: 5959 },
  { code: "sh603083", plan: { lossBudget: 5342 } }
);
ok("已实现盈利不触发预算清仓", !evProfit.some((x) => x.id === "HARD" && x.text.includes("预算已用尽")), evProfit);
ok("预算文字说明盈利不占预算", evProfit.some((x) => x.id === "BUDGET" && x.text.includes("已实现盈利")), evProfit);
const evLoss = coreV.evaluateSignals(
  { price: 538, vwap: 538, vwapDevPct: 0, changePct: 7.4, volRatio: 1.2 },
  { shares: 200, cost: 501, realized: -3000 },
  { code: "sh603083", plan: { lossBudget: 5342 } }
);
ok("已实现亏损占用预算", evLoss.some((x) => x.id === "BUDGET" && x.text.includes("含已实现亏损")), evLoss);

console.log("\n[板块数据鲁棒性 v1.30]");
ok("板块列表翻页函数", html.includes("function fetchBoardRows") && html.includes('?pn=" + (pn || 1)'));
ok("板块翻页串行重试", html.includes("function fetchRest(p)") && html.includes("fetchRest(p + 1)"));
ok("板块失败不缓存/部分数据短缓存", html.includes("var hasData = !!") && html.includes("ttl: d.board ? 5 * 60 * 1000 : 60 * 1000"));
ok("保留上一份有效板块数据", html.includes("if (incoming && (incoming.board || !lastSectorCtx)) lastSectorCtx = incoming"));
ok("AI复核上下文含板块数据状态", html.includes('dataStatus: sm.board ? "ok"') && html.includes("note: sm.note"));
ok("AI提示区分板块partial/missing", html.includes("dataStatus=missing") && html.includes("不能笼统写"));
ok("版本升到 v1.30", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));


console.log("\n[后端聚合代理 v1.30]");
ok("Worker 文件存在", fs.existsSync(path.join(ROOT, "backend", "worker.js")));
ok("Worker 健康路由", fs.readFileSync(path.join(ROOT, "backend", "worker.js"), "utf8").includes('url.pathname === "/health"'));
ok("Worker 板块路由", fs.readFileSync(path.join(ROOT, "backend", "worker.js"), "utf8").includes('url.pathname === "/api/sector"'));
ok("PWA 代理配置持久化", html.includes("var DATA_PROXY") && html.includes("hk-radar-data-proxy") && html.includes("_proxyArg"));
ok("PWA 代理优先直连回退", html.includes("function fetchSectorDirect") && html.includes("return fetchSectorDirect(code)") && html.includes("/api/sector?code="));
ok("后端部署说明存在", fs.existsSync(path.join(ROOT, "backend", "README.md")) && fs.existsSync(path.join(ROOT, "backend", "wrangler.toml")));


console.log("\n[后端 Node 服务 v1.30]");
const backendDir = path.join(ROOT, "backend");
ok("Node 后端服务存在", fs.existsSync(path.join(backendDir, "server.mjs")));
ok("Node 后端复用板块加载器", fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes('from "./worker.js"') && fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes("loadSector"));
ok("Node 后端健康/板块路由", fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes('path === "/health"') && fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes('path === "/api/sector"'));
ok("Node 后端 CORS 可配置", fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes("ALLOW_ORIGIN") && fs.readFileSync(path.join(backendDir, "server.mjs"), "utf8").includes("access-control-allow-origin"));
ok("Node 后端依赖清单", fs.existsSync(path.join(backendDir, "package.json")) && fs.existsSync(path.join(backendDir, "Dockerfile")));
ok("Node 后端部署文档", fs.readFileSync(path.join(backendDir, "README.md"), "utf8").includes("国内云服务器") && fs.readFileSync(path.join(backendDir, "README.md"), "utf8").includes("systemd"));

console.log("\n[AI复核状态与最终结论 v1.31]");
ok("手动 AI 后清除旧复核闸门", html.includes("function clearAlertGate") && html.includes("if (manual) { try { clearAlertGate(st.code"));
ok("AI复核后来源标签不再写 AI 未确认", html.includes("规则 + AI已复核"));
ok("有复核记录即标记 aiReviewed", html.includes("if (_g) us.aiReviewed = true"));
ok("单只 AI 结论进入最终结论", html.includes('source: "AI单只"'));
ok("版本升到 v1.31", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[关键位跌破观察 v1.31]");
ok("关键位状态存在", html.includes("var keyLevelState = {};"));
ok("MA30 由日线原始K线计算", html.includes("function keyLevelMa") && html.includes("keyLevelMa(30)"));
ok("跌破今日低点/MA30 触发", html.includes("今日低点") && html.includes("MA30"));
ok("关键位观察文案", html.includes("关键位跌破·观察"));
ok("tick 中执行关键位检查", html.includes("checkKeyLevelAlert();"));
ok("略弱环境也允许关键位观察", html.includes("sectorRisk") && html.includes("boardChg"));
ok("跌破均价也允许关键位观察", html.includes("belowVwap") && html.includes("处于日内低点"));
ok("弹窗文案含板块/量比/日低/风控线", html.includes("板块数据未加载") && html.includes("量比 ") && html.includes("日内低点 ") && html.includes("风控线"));
ok("版本升到 v1.31", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[最新 AI 优先于旧复核 v1.31]");
ok("比较闸门与 AI 时间", html.includes("Number(gate.at || 0) >= newestAIAt"));
ok("取最新 AI 时间", html.includes("var newestAIAt = Math.max(aiAt, aiSingleAt)"));
ok("复核降级文案", html.includes("持有观察（复核降级）") && html.includes("观察（复核降级）"));
ok("渲染前也检查 AI 时间", html.includes("Number(_g.at || 0) >= latestAIAt"));
ok("latestAIAt 读取前5/单只时间", html.includes("function latestAIAt") && html.includes("aiTop5ItemFor(want)") && html.includes("st.aiCode === want"));
ok("版本升到 v1.31", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[持仓盈亏双口径 v1.31]");
ok("卖出记录 FIFO 与均价", html.includes("realizedAvg") && html.includes("avgCost: +avgCostBefore.toFixed(2)"));
ok("均价口径按卖出前成本", html.includes("(price - avgCostBefore) * shares"));
ok("最近记录显示双口径", html.includes('" · FIFO "') && html.includes('" · 均价 "'));
ok("说明 FIFO/均价区别", html.includes("卖出按先进先出匹配可卖旧仓"));
ok("说明今日锁定不进入已实现", html.includes("今日新买锁定部分仍按浮动盈亏计"));
ok("版本升到 v1.31", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[AI主动风险弹窗 v1.32]");
ok("版本升到 v1.32", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("AI风险需置信>=70", html.includes("if (conf < 70"));
ok("AI风险需弱于VWAP或关键位", html.includes("var belowVwap") && html.includes("var belowKey"));
ok("AI风险标记传给弹窗", html.includes("aiRisk: true") && html.includes("sig.aiRisk"));
ok("AI风险绕过二次复核", html.includes("if (sig && sig.aiRisk)"));
ok("AI主动风险文案", html.includes("AI主动风险（前5）"));
console.log("\n[放量破位 P0-P2 v1.33]");
ok("版本升到 v1.33", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("P0 放量破位检查函数", html.includes("function checkFastBreakAlert") && html.includes("function risk5mStats"));
ok("P0 计划/成本止损才触发", html.includes('src !== "plan" && src !== "cost"') && html.includes("!(px > 0) || !(px < stop)"));
ok("P0 5分钟量能条件", html.includes("ratio >= 1.5") && html.includes("prevRatio >= 1.8"));
ok("P0 立即 danger", html.includes('alertOnce("fastbreak:') && html.includes('"danger", txt'));
ok("P1 快速AI复核", html.includes("function quickRiskAI") && html.includes("快速AI复核："));
ok("P0 防止与关键位/普通卖点重复", html.includes("function fastBreakRecently") && html.includes("fastBreakRecently(st.code, 60000)") && html.includes("fastBreakRecently(st.code, 90000)"));
ok("P2 相对板块/放量/失败高点", html.includes("relativeChgPct") && html.includes("failedHigh") && html.includes("last5mVolRatio"));
ok("P2 AI提示规则10", html.includes("relativeChgPct≤-1.5") && html.includes("failedHigh=true"));
console.log("\n[观察池策略漏斗 P0-P2 v1.35]");
ok("版本升到 v1.35", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("P0 策略注册表三策略", html.includes('var POOL_ALGO = "v2.0"') &&
  html.includes("var POOL_STRATEGIES") && html.includes('id: "trend", name: "趋势延续", max: 2') &&
  html.includes('id: "theme", name: "热点主线", max: 2') && html.includes('id: "event", name: "事件/异动", max: 1'));
ok("P0 策略门/策略分/分配器", html.includes("function poolStrategyGate") &&
  html.includes("function poolStrategyScore") && html.includes("function assignPoolStrategies") &&
  html.includes("strategyScores"));
ok("P0 过滤瀑布与运行质量", html.includes("filterWaterfall") && html.includes("runId") &&
  html.includes("dataQuality") && html.includes("strategyCounts"));
ok("P0 弃权含无策略通过", html.includes("POOL_MIN_PICKS = 3") &&
  html.includes("picks.some(function (p) { return !!p.strategy; })") &&
  html.includes("今日弃权，不硬凑推荐"));
ok("P1 3/5日与指数基准", html.includes("avg3Pct") && html.includes("avg5Pct") &&
  html.includes("benchD1Pct") && html.includes("__bench") && html.includes("net3Pct"));
ok("P1 分策略统计", html.includes("byStrategy") && html.includes("b.n3") && html.includes("b.up3"));
ok("P2 决策证据包", html.includes("function buildDecisionEvidence") &&
  html.includes("decisionEvidence") && html.includes("P2：问股证据包"));
const pv35 = C.poolVerifyStats(
  [{ code: "sz000001", name: "测试", close: 100 }],
  { sz000001: [
    { date: "2026-01-02", o: 101, c: 102, h: 103 },
    { date: "2026-01-03", o: 102, c: 104, h: 105 },
    { date: "2026-01-04", o: 104, c: 106, h: 107 },
    { date: "2026-01-05", o: 106, c: 108, h: 109 },
    { date: "2026-01-06", o: 108, c: 110, h: 111 }
  ] },
  "2026-01-01"
);
ok("P1 3/5日收益可计算", pv35 && Math.abs(pv35.avg3Pct - 6) < 0.01 && Math.abs(pv35.avg5Pct - 10) < 0.01,
  pv35 && { avg3: pv35.avg3Pct, avg5: pv35.avg5Pct });
ok("P1 基准缺失不报错", pv35 && pv35.benchD1Pct === null);

console.log("\n[放量破位误报修复 v1.35.2]");
ok("只真实跌破止损才触发", html.includes("if (!(px > 0) || !(px < stop)) return") &&
  !html.includes("metrics.price) <= stop * 1.001"));
ok("放量拉升不当作破位量", html.includes("var barDown") && html.includes("var weakPrice") &&
  html.includes("if (!barDown && !weakPrice) return"));
ok("弹窗现价使用真实 px", html.includes('fmtP(px)') && html.includes("放量跌破\" + srcLbl"));
ok("版本升到 v1.35.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log(`\n结果：通过 ${pass}，失败 ${fail}`);
console.log("\n[hard stop breach v1.35.2]");
ok("hard stop breach helper", html.includes("function checkStopBreachAlert") && html.includes("function hardStopRecently"));
ok("hard stop only after breach", html.includes("if (!(px > 0) || px > stop) return false"));
ok("hard stop message", html.includes("\u786c\u6b62\u635f\u5df2\u7834"));
ok("hard stop before fastbreak", html.includes("if (!checkStopBreachAlert()) {") && html.includes("checkFastBreakAlert();"));

console.log("\n[VWAP and alert dedupe v1.35.3]");
ok("VWAP uses lot unit", html.includes("var v = amt * 100 / vol;"));
ok("hardstop checked before fastbreak", html.includes("if (!checkStopBreachAlert()) {") &&
  html.includes("checkFastBreakAlert();") && html.includes("checkKeyLevelAlert();"));
ok("fastbreak respects hardstop", html.includes("if (hardStopRecently(st.code, 6 * 60 * 60 * 1000)) return;"));
ok("AI risk skips recent hardstop", html.includes("hardStopRecently(it.rawCode, 30 * 60 * 1000)") &&
  html.includes("fastBreakRecently(it.rawCode, 10 * 60 * 1000)"));
ok("version v1.35.3", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));


console.log("\n[risk alert consolidation v1.35.4]");
ok("HARD/BUDGET only on card", html.includes('if (s.id === "HARD" || s.id === "BUDGET")') &&
  html.includes("由 checkStopBreachAlert 统一发一次"));
ok("hardstop aware of above VWAP", html.includes("var aboveVwap") && html.includes("当前已站回均价"));
ok("hardstop no impossible avg condition", !html.includes("反抽不过均价 \" + (vwap != null ? fmtP(vwap) : \"均价\")"));
ok("version v1.35.4", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));


console.log("\n[old breach silence v1.35.6]");
ok("deep old breach is silent", html.includes("if (px < stop * 0.985)") && html.includes("silent: true"));
ok("version v1.35.6", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));



console.log("\n[top5 alerts bypass current-position sell guard v1.35.6]");
ok("前5只观察警报带 top5 标记", html.includes("top5: true") && html.includes("top5Kind: hit.kind"));
ok("前5只观察警报绕过低点卖出守卫", html.includes("if (sig && sig.top5) return null"));
ok("版本 v1.35.6", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));

console.log("\n[盘中观察不弹窗 v1.35.7]");
ok("版本 v1.35.7", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("中际式放量突破观察只进卡片", html.includes("放量突破观察（不弹窗）") && html.includes("盘中观察："));
ok("前5接近日高观察", html.includes('nearhigh: "接近日高"') && html.includes("接近日内高点"));
ok("重点观察行不弹窗", html.includes("重点观察（不弹窗）") && html.includes("multiTabState[code]"));


console.log("\n[重点观察排版 v1.35.8]");
ok("版本 v1.35.8", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("观察项使用网格对齐", html.includes(".obsgrid{display:grid") && html.includes(".obsitem{display:flex"));
ok("观察项名称/标签分离", html.includes('class="obsitem" title=') && html.includes("multiStateLabel(stt)"));


console.log("\n[重点观察占满整行 v1.35.9]");
ok("版本 v1.35.9", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("观察块跨两列", html.includes("#multiBox>.obsblock{grid-column:1/-1}"));
ok("观察块使用 obsblock", html.includes('class="sigwhy obsblock"'));

console.log("\n[整手校验与599排查 v1.36.1]");
ok("版本 v1.36.1", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
const hQ = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 200, cost: 439, realized: 0 } }, plans: {}, trade: {}, lastFired: {}
}, (code) => (code === "sh603083" ? aSharePayload() : null));
let threwQ = null;
try { hQ.run(coreSrc); hQ.run(uiSrc); } catch (e) { threwQ = e; }
ok("整手校验页面无异常", !threwQ, threwQ && threwQ.message);
await new Promise((r) => setTimeout(r, 350));
clickEl(hQ, "btnLotSell"); hQ.byId("lotShares").value = "101"; hQ.byId("lotPrice").value = "520"; clickEl(hQ, "lotSave");
ok("A股卖出101股被拦截", hQ.saved().pos.sh603083.shares === 200 && /整数倍/.test(hQ.byId("lotHint").textContent || ""),
  { pos: hQ.saved().pos.sh603083, hint: hQ.byId("lotHint").textContent });
clickEl(hQ, "btnLotBuy"); hQ.byId("lotShares").value = "150"; hQ.byId("lotPrice").value = "492"; clickEl(hQ, "lotSave");
ok("A股买入150股被拦截", hQ.saved().pos.sh603083.shares === 200 && /100 股整数倍/.test(hQ.byId("lotHint").textContent || ""),
  { pos: hQ.saved().pos.sh603083, hint: hQ.byId("lotHint").textContent });
clickEl(hQ, "btnLotBuy"); hQ.byId("lotShares").value = "100"; hQ.byId("lotPrice").value = "492"; clickEl(hQ, "lotSave");
ok("整手加仓100股成功", hQ.saved().pos.sh603083.shares === 300, hQ.saved().pos.sh603083);
clickEl(hQ, "btnLotSell"); hQ.byId("lotShares").value = "100"; hQ.byId("lotPrice").value = "520"; clickEl(hQ, "lotSave");
ok("整手卖出100股成功", hQ.saved().pos.sh603083.shares === 200, hQ.saved().pos.sh603083);
const qIn = hQ.byId("inShares"); qIn.value = "600";
(qIn.listeners.change || []).forEach((f) => f({ target: qIn }));
ok("总股数不能绕过明细硬改", hQ.saved().pos.sh603083.shares === 200 && String(qIn.value) === "200" &&
  /自动汇总/.test(hQ.byId("lotHint").textContent || ""), { pos: hQ.saved().pos.sh603083, input: qIn.value, hint: hQ.byId("lotHint").textContent });
const hOdd = makeHarness({
  code: "sh603083", watch: ["sh603083"], sound: false, chartMode: "min",
  pos: { sh603083: { shares: 599, cost: 410.774, realized: -3036.85 } }, plans: {}, trade: {}, lastFired: {},
  lots: { sh603083: [
    { id: "b-1", at: 1, date: "2026-12-08", shares: 100, left: 99, price: 403.21, source: "buy" },
    { id: "b-2", at: 2, date: "2026-12-09", shares: 100, left: 100, price: 406.33, source: "buy" },
    { id: "b-3", at: 3, date: "2026-12-11", shares: 200, left: 200, price: 409.07, source: "buy" },
    { id: "b-4", at: 4, date: "2026-12-11", shares: 100, left: 100, price: 421.55, source: "buy" },
    { id: "b-5", at: 5, date: "2026-12-15", shares: 100, left: 100, price: 415.34, source: "buy" }
  ] }, tx: { sh603083: [] }
}, (code) => (code === "sh603083" ? aSharePayload() : null));
try { hOdd.run(coreSrc); hOdd.run(uiSrc); } catch (e) {}
await new Promise((r) => setTimeout(r, 300));
ok("599 明细可见 99/100", hOdd.deep("lotList").includes("99/100"), hOdd.deep("lotList"));
ok("非整百总股数给出零股提示", hOdd.deep("lotList").includes("不是100的整数倍") && hOdd.deep("lotList").includes("99/100"), hOdd.deep("lotList"));

console.log("\n[观察池停更修复 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("榜单/日线/行业榜使用超时请求",
  html.includes("function fetchTextTimeout") &&
  html.includes("return fetchJsonTimeout(url, 3500)") &&
  html.includes("return fetchTextTimeout(url, 4500)") &&
  html.includes("return fetchJsonTimeout(url, 5000)") &&
  html.includes("fetchJsonTimeout(url, 5000)"));
ok("buildPool 有 90 秒看门狗和 token", html.includes("poolBuildTimer = setTimeout(function ()") &&
  html.includes("if (poolBuildToken !== myToken) return;") && html.includes("}, 90000);"));
ok("生成失败会复位并显示原因", html.includes("poolBuildError") && html.includes('"生成失败"') && html.includes("上次生成："));
ok("候选增强整体限时回退", html.includes('withTimeout(enrichPoolCandidates(ranked.picks), 20000, "候选增强")'));
ok("东财/新浪榜单并跑", html.includes("var emP = rankOnce(def[1], 60, def[2])") &&
  html.includes('var sinaP = withTimeout(fetchRankSina(kmap[def[0]] || "up"), 4000, "新浪榜单")') &&
  html.includes("sinaP.then(function (arr) { if (arr && arr.length) takeList(arr, \"sina\"); });"));
ok("观察池自动生成不再依赖当前选中市场", html.includes("观察池是 A 股独立策略") &&
  !html.includes('if (C.marketOf(st.code) === "cn") {\n          var pw = C.poolWindow'));
ok("观察池有独立自动定时器（不依赖 tick 行情请求）", html.includes("function maybeAutoPool()") &&
  html.includes("setInterval(function () { try { maybeAutoPool(); } catch (e) {} }, 15000)") &&
  html.includes("try { maybeAutoPool(); } catch (e) {}"));
ok("观察池提供运行时诊断入口", html.includes("window.__poolDiag = function"));
const installTasks = fs.readFileSync(path.join(ROOT, "scripts", "install_tasks.ps1"), "utf8");
ok("14:45 自动打开 PWA 生成观察池任务", installTasks.includes("HKRadar-OpenPWA-Pool") &&
  installTasks.includes('Time = "14:45"') && installTasks.includes("观察池生成"));

console.log("\n[观察池生成修复 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("UI 作用域补齐 num（修复 num is not defined）", (html.match(/function num\(v\)/g) || []).length >= 2);
ok("finishPool 异常兜底并释放生成锁", html.includes("var safeFinish = function (en)") && html.includes('poolBuildError = "生成处理失败："'));
ok("生成开始清空旧错误", html.includes("poolBuilding = true;") && html.includes('poolBuildError = "";'));

console.log("\n[AI/ML 评估闭环 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("重点5只 AI 结论纳入对照账本", html.includes("function aiLogRecordTop5") && html.includes("aiLogRecordTop5(d)"));
ok("AI 记录统一入口并按交易时段/A股过滤", html.includes("function aiLogPush") && html.includes('src: src || "auto"') && html.includes("isTradingNow()") && html.includes("aiLogRecordTop5"));
ok("AI 次日评估口径版本化并重算旧记录", html.includes("ver: 3") && html.includes("r.eval.ver !== 3") && html.includes("r.eval.ver === 3"));
ok("重点5只动作归一到买/卖/观察", html.includes('reduce: "sell"') && html.includes('clear: "sell"') && html.includes('add: "buy"'));

console.log("\n[AI/ML P0 评估口径 + P2 记忆与一致性 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("评估统一扣 0.25% 成本并保留净胜率", html.includes("cost: 0.25") && html.includes("netRet: ex - 0.25") && html.includes("winNet: (ex - 0.25) > 0 ? 1 : 0") && html.includes("function evalNetRet"));
ok("AI/ML 旧评估按版本 3 自动重算", html.includes("r.eval.ver !== 3") && html.includes("r.eval.ver === 3") && html.includes("r.eval.ver !== 3") && html.includes("mlEvalPending"));
ok("AI 历史记忆快照给全市场与当前股", html.includes("function aiMemorySnapshot") && html.includes("forStock") && html.includes("aiMemory: mem0"));
ok("ML 本机分档快照供 AI 校准", html.includes("function mlMemorySnapshot") && html.includes("bucketNetWin") && html.includes("local: mlMemorySnapshot(m0.pct, st.code)"));
ok("重点5只上下文带历史记忆", html.includes("r.aiMemory = aiMemorySnapshot(code)") && html.includes("每只都附有 aiMemory"));
ok("AI 提示要求参考历史/本地/一致性", html.includes("AI 历史记忆硬要求") && html.includes("ML 本地校准") && html.includes("一致性硬要求") && html.includes("样本<10"));
ok("AI 统计有扣费后胜率与高置信样本", html.includes("netWin: nw / arr.length * 100") && html.includes("hiN: hi.length") && html.includes("扣费后"));
ok("ML 统计与导出台账含扣费后指标", html.includes("netWin: nw / arr.length * 100") && html.includes("netAvg: ns / arr.length") && html.includes("扣费后"));
ok("重点5只 AI 账本来源可读", html.includes('top5: "重点5只"') && html.includes('src: src || "auto"'));

console.log("\n[M1 idxRet 前后端口径对齐 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("前端 idxRet 与训练同口径（sz399006 开盘→cut）",
  html.includes("M1 parity：训练样本 idxRet 固定为 sz399006 开盘→cut") &&
  html.includes("lastIdxRet = (q.sz399006.price / q.sz399006.open - 1) * 100") &&
  html.includes("var idxRet = lastIdxRet;"));
ok("切股时重置 lastIdxRet", html.includes("lastSectorCtx = null; lastMarketCtx = []; lastIdxRet = 0; lastCtxAt = 0"));
ok("大盘上下文保留原始涨跌用于板块判断", html.includes("chgPct: q[k].chgPct") && html.includes("lastMarketCtx"));

console.log("\n[M1 intraday 37 维前后端口径对齐 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("MACD 门槛与训练一致（30 根）", html.includes("if (!closes || closes.length < 30) return null;"));
ok("KDJ 从第 n 根开始暖机（与训练 kdjLast 一致）",
  html.includes("if (!bars || bars.length < n + 1) return null;") &&
  html.includes("for (let i = n; i < bars.length; i++)"));
ok("趋势斜率用收盘价、不足 20 根不判方向",
  html.includes("(last.c - closes[n - 6]) / closes[n - 6]") &&
  html.includes("const up = n >= 20 && e5[n - 1] > e20[n - 1]") &&
  html.includes("const down = n >= 20 && e5[n - 1] < e20[n - 1]"));
ok("OBV 不足 8 根与训练一致（无方向）", html.includes("if (!bars || bars.length < 8) return null;"));
ok("ML 特征使用训练同口径（5m bars 收盘/高低/均价/gap）",
  html.includes("var n = bars.length, lastBar = bars[n - 1], price = lastBar.c;") &&
  html.includes("var dayVwap = vv > 0 ? pv / vv : null;") &&
  html.includes("bars[0].o > 0 ? (bars[0].o / prevClose - 1) * 100 : 0") &&
  html.includes("dayVwap ? (price / dayVwap - 1) * 100 : 0") &&
  html.includes("x.bars >= 8 && x.obv"));
{
  const mk = (n, rise) => Array.from({ length: n }, (_, i) => ({
    o: 10 + i * 0.1, h: 10.2 + i * 0.1, l: 9.8 + i * 0.1, c: 10 + i * 0.1 + (rise ? 0 : 0), v: 100,
  }));
  const b29 = mk(29, true), b30 = mk(30, true), b9 = mk(9, true), b10 = mk(10, true), b12 = mk(12, true), b20 = mk(20, true);
  ok("MACD：29 根不足、30 根可算", C.macdCalc(b29.map((b) => b.c)) === null && !!C.macdCalc(b30.map((b) => b.c)));
  ok("KDJ：9 根不足、10 根可算", C.kdjCalc(b9) === null && !!C.kdjCalc(b10));
  ok("OBV：7 根无方向、8 根有方向", C.obvCalc(b9.slice(0, 7)) === null && !!C.obvCalc(b30));
  ok("趋势：12 根不足 20 给平，20 根给方向",
    C.periodStats(b12, "5分", 5).trend === "flat" && C.periodStats(b20, "5分", 5).trend === "up");
}

console.log("\n[M4 AI+ML 证据分层与解释 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("M4 证据分层函数存在，L1–L8 标签齐全",
  html.includes("function buildEvidenceLayers(ev, mlObj, mem)") &&
  ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"].every((id) => html.includes('add("' + id + '"')));
ok("evidenceLayers/evidenceConflicts 进入 AI 上下文",
  html.includes("evidenceVersion: \"m4-2026-12-17\"") &&
  html.includes("evidenceLayers: evPack.layers") &&
  html.includes("evidenceConflicts: evPack.conflicts"));
ok("M4 提示要求引用层号并处理冲突",
  html.includes("M4 证据分层") && html.includes("[L1]…[L8]") && html.includes("evidenceConflicts"));
ok("重点5只证据契约进入 top5 上下文与提示",
  html.includes("evidenceContract:") && html.includes("[技术]/[分时]/[板块]/[大盘]/[持仓]/[历史]"));
ok("AI 日志保存证据层、冲突与引用层号",
  html.includes("st.evidenceSnap = {") &&
  html.includes("evidence: evSnap ? { layers: evSnap.layers, conflicts: evSnap.conflicts, cited: cited } : null"));
ok("证据分层只做解释，不改变 unified/买卖 gate",
  html.includes("AI 只做解释与综合，不改变 unified 的规则硬 gate") &&
  html.includes("function buildEvidenceLayers") &&
  !html.includes("evidenceLayers.push({ action"));
ok("M4 冲突可机械识别（止损/弱环境 ML 高分/历史低胜率）",
  html.includes("L6 已跌破止损") && html.includes("L7 ML 高分但环境弱") && html.includes("L8 历史买入胜率偏低"));

console.log("\n[M4 证据审核与 AI 台账导出 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("M4 审核函数统计证据覆盖/引用/缺失层/冲突",
  html.includes("function m4AuditStats") && html.includes("cite2Rate") &&
  html.includes("missingCited") && html.includes("conflictNoBuyRate"));
ok("AI 台账导出含审核摘要与条目",
  html.includes("function aiLogExport") && html.includes('kind: "ai-forward-log"') &&
  html.includes("audit: au") && html.includes('a.download = "hk-radar-ai-log-"'));
ok("AI 卡片显示 M4 审核与导出按钮",
  html.includes("M4 证据审核：") && html.includes('id="aiLogExportBtn"') &&
  html.includes("aiLogExport();"));


console.log("\n[弹窗结果台账 v1.42.2]");
ok("版本 v1.42.2", html.includes('APP_VERSION = "v1.42.3') && html.includes("v1.42.3 · 2026-12-31"));
ok("弹窗台账卡片与状态存在", html.includes('id="alertLedgerBox"') && html.includes('id="alertLedgerMeta"') && html.includes('st.alertLedger'));
ok("所有实际弹窗在 fireNow 记录", html.includes('alertLedgerRecord(sig, price, alertCode, alertName)') && html.includes('ledgerId: sig.ledgerId'));
ok("台账回填 5/15/30m/收盘/次日", ["p5","p15","p30","close","nextOpen","nextClose","retNextClose"].every((k) => html.includes(k)));
ok("AI 复核结果写入台账", html.includes('sig.reviewDecision = decision') && html.includes('sig.reviewConfidence') && html.includes('review: { decision:'));
ok("台账来源映射含硬止损/放量/关键位/AI主动", html.includes('return "硬止损"') && html.includes('return "放量破位"') && html.includes('return "关键位"') && html.includes('return "AI主动风险"'));
ok("台账导出与清空按钮", html.includes('function alertLedgerExport') && html.includes('alertLedgerExportBtn') && html.includes('alertLedgerClearBtn'));
ok("tick/初始化刷新台账", html.includes('try { alertLedgerUpdate(); }') && html.includes('renderAlertLedgerCard(); } catch (e) { /* 弹窗台账失败不阻塞 */ }'));
ok("确认/关闭/静音会标记台账", html.includes('alertLedgerMark(t.ledgerId, "ack")') && html.includes('alertLedgerMark(t.ledgerId, "close")') && html.includes('alertLedgerMark(a.ledgerId, "mute")'));

console.log("\n[主视图瘦身与核心卡上移 v1.42.2]");
ok("四组折叠区存在", ["foldStats","foldTech","foldAI","foldResearch"].every((id) => html.includes('id="' + id + '"')));
ok("核心卡 ID 存在且统一信号仍是主卡", ["usCard","posCard","planCard","alertLedgerCard"].every((id) => html.includes('id="' + id + '"')) && html.includes("usEl.parentNode.insertBefore(posEl, usEl)"));
ok("折叠不删除原功能/ID", ["multiCard","top5AICard","usBox","alertLedgerBox","obsBox","mlLogBox","aiLogBox","mtxBox","sigBox","poolBox"].every((id) => html.includes('id="' + id + '"')));
ok("折叠样式与主视图说明存在", html.includes("details.foldgroup") && html.includes("主视图优先；数据/功能不删除，只折叠或上移"));

console.log("\n[PWA 旧卖点时效与旧止损兜底 v1.42.2]");
ok("旧卖点只保留10分钟内且未回升失效", html.includes("_lb.ts && (Date.now() - _lb.ts) <= 10 * 60 * 1000") && html.includes("_p <= _lb.stop") && html.includes("盘中异动卖点"));
ok("443.32 旧计划值兜底为435.09", html.includes("Math.abs(Number(sellStop) - 443.32) < 0.005") && html.includes("sellStop = 435.09"));
ok("v1.42.2 版本", html.includes('APP_VERSION = "v1.42.3'));

console.log("\nFINAL: pass=" + pass + " fail=" + fail);
process.exit(fail ? 1 : 0);
