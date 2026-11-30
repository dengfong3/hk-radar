# HK Radar 数据聚合后端

这是一个可选的**后端聚合层**，只做一件事：把 PWA 最容易失败的「板块/热点」数据放到服务端抓取，并做多主机回退、翻页、重试和缓存。

它不保存任何个人数据，不需要 API Key，不执行交易。

## 部署方式怎么选

| 方式 | 适合 | 说明 |
|---|---|---|
| **国内云服务器 + Node（推荐）** | 家庭长期使用 | 阿里云/腾讯云轻量服务器即可；配 HTTPS 域名后 PWA 直接调用 |
| Cloudflare Worker | 有海外网络/自定义域名 | `workers.dev` 在国内常被 DNS 污染/阻断，不作为首选 |

> 当前已部署过 Cloudflare Worker，但 `workers.dev` 在本机网络不可达；因此国内家庭使用请走下面的 **Node 服务**。

## 方式一：国内云服务器（推荐）

### 1. 服务器要求

- 任意国内云服务器/轻量应用服务器（阿里云、腾讯云等），1 核 1G 即可；
- Linux（Ubuntu/Debian/CentOS 均可）；
- Node.js **18+**；
- 一个已解析到该服务器的域名（大陆服务器通常需要 ICP 备案；香港服务器可免备案但延迟略高）；
- 用 Caddy/Nginx 配 HTTPS；**不要用 HTTP 直接给 GitHub Pages 调用**，浏览器会拦截混合内容。

### 2. 上传后端

只需 `backend/` 目录：

```bash
# 本地
scp -r backend user@你的服务器:/opt/hk-radar-backend
```

服务器上：

```bash
cd /opt/hk-radar-backend
node -v          # 需要 >= 18
node server.mjs  # 前台先试运行
```

另开终端测试：

```bash
curl http://127.0.0.1:8787/health
curl "http://127.0.0.1:8787/api/sector?code=sz300308"
```

### 3. 配置 HTTPS（Caddy 示例）

安装 Caddy 后，`/etc/caddy/Caddyfile`：

```text
data.example.com {
    reverse_proxy 127.0.0.1:8787
}
```

```bash
sudo systemctl reload caddy
```

把 `data.example.com` 换成你的域名；Caddy 会自动申请证书。

### 4. 常驻运行（systemd）

`/etc/systemd/system/hk-radar-backend.service`：

```ini
[Unit]
Description=HK Radar data backend
After=network.target

[Service]
WorkingDirectory=/opt/hk-radar-backend
ExecStart=/usr/bin/node /opt/hk-radar-backend/server.mjs
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now hk-radar-backend
sudo systemctl status hk-radar-backend
```

### 5. 让 PWA 使用

打开一次：

```text
https://dengfong3.github.io/hk-radar/?proxy=https://data.example.com
```

之后 PWA 会优先走该后端；后端失败自动回退东财直连。

清除代理：

```js
localStorage.removeItem("hk-radar-data-proxy");
```

### 6. 可选安全项

```bash
# 只允许自己的 PWA 域名
ALLOW_ORIGIN=https://dengfong3.github.io

# 可选 token（PWA 的 proxy 地址要带 ?token=...）
ACCESS_TOKEN=一串随机字符
```

如果不设 `ACCESS_TOKEN`，接口是公开只读的；不要把它当成私密数据源。

## 方式二：Cloudflare Worker

Worker 代码仍在 `worker.js`，适合有海外网络或自定义域名的场景。

详见下方原有说明；`workers.dev` 在当前网络不可用时，PWA 会自动回退直连。

## 为什么需要它

PWA 直连东财板块接口会遇到：

- `clist` 单页最多 100 条，行业约 496 个、概念约 560 个，浏览器要串行翻 5–6 页；
- 东财 `push2` 偶尔 `Remote end closed connection without response`；
- GitHub Pages 的跨域请求受限流/反爬影响；
- 浏览器被限流后，AI 复核只能拿到空板块，写“板块数据缺失”。

Worker 放在 Cloudflare 边缘，换主机重试更稳，并缓存 120 秒，减少东财压力。

## 部署（需要 Cloudflare 免费账号）

```powershell
cd E:\12-1-good\hk-radar-pwa\backend
npx wrangler login
npx wrangler deploy
```

部署成功后会得到类似：

```text
https://hk-radar-data.<你的子域>.workers.dev
```

先测健康检查：

```text
https://hk-radar-data.<你的子域>.workers.dev/health
```

再测板块（`300308` 或 `sz300308` 都可以）：

```text
https://hk-radar-data.<你的子域>.workers.dev/api/sector?code=sz300308
```

返回：

```json
{
  "ok": true,
  "code": "sz300308",
  "data": {
    "industry": "通信设备",
    "board": { "name": "通信设备", "chgPct": 4.60, "rank": 7, "total": 496 },
    "hotConcepts": [ ... ],
    "conceptBoards": [ ... ],
    "source": "cf-worker",
    "fetchedAt": "..."
  }
}
```

## 让 PWA 使用 Worker

打开一次带 `?proxy=` 的 PWA 地址即可（会写入 localStorage，之后不用再带）：

```text
https://dengfong3.github.io/hk-radar/?proxy=https://hk-radar-data.<你的子域>.workers.dev
```

恢复直连（清除代理）：

在浏览器控制台执行：

```js
localStorage.removeItem("hk-radar-data-proxy");
```

然后刷新页面。

## 路由

| 路由 | 说明 |
|---|---|
| `GET /health` | 健康检查 |
| `GET /api/sector?code=...` | 行业、概念、热点、行业排名、匹配概念 |
| `OPTIONS *` | CORS 预检 |

## 缓存与限流

- 同一代码的板块结果缓存 **120 秒**（Cloudflare 边缘缓存）；
- 上游请求超时 7–8 秒，失败重试 1 次，再换主机；
- 板块列表最多取行业 5 页、概念 6 页；
- Worker 免费版每天 10 万次请求，家庭使用足够；如果公开给很多人用，应加自己的限流/鉴权。

## 安全边界

- 只读公开行情数据，不接触券商账户，不下单；
- 不接收、不存储任何用户凭证；
- `Access-Control-Allow-Origin: *` 是为了让 GitHub Pages 能访问；如果只想给自己的域名用，可改成固定 Origin；
- 数据仅供研究，不构成投资建议。

## 本机测试（可选）

```powershell
node --input-type=module -e "import('./worker.js').then(async m => { const r = await m.default.fetch(new Request('https://x/health')); console.log(await r.text()); })"
```

完整板块测试需要外网访问东财；如果本机网络访问东财不稳定，以部署后的 `/health` 与 `/api/sector` 为准。
