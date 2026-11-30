# HK Radar 数据聚合后端

这是一个可选的**后端聚合层**，只做一件事：把 PWA 最容易失败的「板块/热点」数据放到服务端抓取，并做多主机回退、翻页、重试和缓存。

它不保存任何个人数据，不需要 API Key，不执行交易。

## 部署方式怎么选

| 方式 | 适合 | 说明 |
|---|---|---|
| **国内云服务器 + Node（推荐）** | 家庭长期使用 | 阿里云/腾讯云轻量服务器即可；配 HTTPS 域名后 PWA 直接调用 |
| Cloudflare Worker | 有海外网络/自定义域名 | `workers.dev` 在国内常被 DNS 污染/阻断，不作为首选 |

> 当前已部署过 Cloudflare Worker，但 `workers.dev` 在本机网络不可达；因此国内家庭使用请走下面的 **Node 服务**。

## 方式一：NAS Docker（有 NAS 时优先）

适用于群晖 DSM 7 Container Manager、DSM 6 Docker 套件、威联通 Container Station。

> 前提：NAS 能访问东财；家宽有公网 IP；域名可加子域名；PWA 必须通过 **HTTPS 反向代理**访问容器，不能直接从 HTTPS 页面调用 `http://内网IP:8787`。

### 1. 上传后端

把 `backend/` 整个目录传到 NAS，例如：

```text
/volume1/docker/hk-radar-backend
```

### 2. 构建并启动

SSH 登录 NAS：

```bash
cd /volume1/docker/hk-radar-backend
docker compose up -d --build
# DSM 6 若没有 docker compose：
# docker-compose up -d --build
```

测试：

```bash
curl http://127.0.0.1:8787/health
curl "http://127.0.0.1:8787/api/sector?code=sz300308"
```

局域网浏览器也可以打开 `http://NAS局域网IP:8787/health`。

### 3. 群晖反向代理

DSM 7：**控制面板 → 登录门户 → 高级 → 反向代理 → 新增**

| 项 | 值 |
|---|---|
| 来源协议 | HTTPS |
| 来源主机名 | `data.你的域名.com` |
| 来源端口 | 443（若家宽 443 被封，改用 8443） |
| 目标协议 | HTTP |
| 目标主机名 | `localhost` |
| 目标端口 | 8787 |

DSM 6 在 **控制面板 → 应用程序门户 → 反向代理**。

容器只绑定 `127.0.0.1:8787`，公网只能通过反向代理进入，不直接暴露 8787。

### 4. 域名与证书

1. 在腾讯云 DNSPod 给 `data` 加 A 记录，指向家里公网 IP（如 `113.76.20.102`）；
2. 在腾讯云 SSL 证书控制台申请 `data.你的域名.com` 免费证书（DNS 验证，加 TXT 记录）；
3. 下载 Nginx 格式证书，在 DSM **控制面板 → 安全性 → 证书 → 新增 → 导入**；
4. 把证书分配给 `data.你的域名.com` 的反向代理服务。

不建议只依赖群晖自带 Let's Encrypt：家宽 80 端口常被封，HTTP 验证容易失败。腾讯云免费证书用 DNS 验证更稳。

### 5. 路由器端口转发

| 外网端口 | 协议 | 内网目标 |
|---|---|---|
| 443（或 8443） | TCP | NAS 的 443（或反向代理监听端口） |

- 先用手机 4G/5G 访问 `https://data.你的域名.com/health` 验证外网；
- 如果 443 不通、8443 通，PWA 地址要写 `https://data.你的域名.com:8443`；
- 动态公网 IP 要用 DDNS：DNSPod 的 `data` 改成 CNAME 指向 DDNS 主机名，或定时更新 A 记录。

### 6. 让 PWA 使用

```text
https://dengfong3.github.io/hk-radar/?proxy=https://data.你的域名.com
```

如果用了高位端口：

```text
https://dengfong3.github.io/hk-radar/?proxy=https://data.你的域名.com:8443
```

清除代理：

```js
localStorage.removeItem("hk-radar-data-proxy");
```

### 7. 从 NAS 验证东财是否可达

如果 NAS 的 IP 被东财限流，`/api/sector` 会返回 502。进入容器测试：

```bash
docker exec hk-radar-backend node -e "fetch('https://push2.eastmoney.com/api/qt/stock/get?secid=0.300308&fields=f57,f58,f127,f129').then(r=>console.log('HTTP',r.status)).catch(e=>console.error('ERR',e.message))"
```

返回 `HTTP 200` 才说明板块后端可用；如果失败，需要换出口网络或加腾讯/新浪备用源。

### 8. 安全

- 不要 port-forward DSM 5000/5001，只暴露反向代理的 HTTPS 端口；
- NAS 防火墙只放行该端口；
- 建议在 `docker-compose.yml` 设置 `ACCESS_TOKEN`，PWA 代理地址带 `?token=...`；
- 家宽上传带宽有限，不要把接口公开给大量用户；
- 只读行情服务，不接券商账户、不下单。

## 方式二：国内云服务器（可选）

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

## 方式三：Cloudflare Worker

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
