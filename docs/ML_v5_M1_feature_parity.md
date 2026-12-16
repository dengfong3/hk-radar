# ML v5 · M1 数据与特征对齐（第一版，2026-12-16）

> 目标：先消除训练/线上的静默错配，再谈模型。本文只记录可复现的对齐结果，
> 不宣称胜率提升；M0 的 90% 门禁与 ml2 不变。

## 1. 本轮修了什么

### 1.1 `idxRet` 前后端口径对齐（P0 维护）

- 训练（`research/build_samples.mjs:187`）：
  `idxRet = (sz399006 的 cut 前最后一根 5 分钟 close / 当日第一根 5 分钟 open - 1) * 100`
  **固定创业板指、开盘→cut**。
- 旧前端（`index.html` `mlBuildFeatures`）：
  `idxRet = indexData.pct`，取映射指数（`6/5/9/1 → sh000001`，其余 → `sz399001`）的
  **昨收→cut**；指数不同、基准不同，当前 ml2 实际输入分布与训练不一致。
- v1.39.2 修复：
  - `fetchMarketCtx()` 用腾讯 `sz399006` 的 `open` 与 `price` 计算
    `lastIdxRet = (price / open - 1) * 100`；
  - `mlBuildFeatures()` 改为 `var idxRet = lastIdxRet;`；
  - 切股时重置 `lastIdxRet = 0`，避免跨股票残留；
  - 大盘板块判断仍使用原来的 `lastMarketCtx` 涨跌，不再混入 ML 特征。

### 1.2 可复跑的对齐脚本

`scripts/ml/parity_v5.py`（纯标准库，无新依赖；输出 `research/ml_v5/parity_result.json`）：

- `idxRet`：逐样本对照训练文件里的 `f.idxRet`；
- 12 个日线特征：按前端 `mlDailyFeats` 的公式重算并与 `samples_v2` 的 `d*` 对照；
- `tod`：检查 `14:45:00 → 315` 的截断公式。

### 1.3 37 个 intraday 特征对齐（v1.39.3）

用 `scripts/ml/parity_intraday_v5.mjs` 直接加载 PWA 的 `RADAR_CORE`，对
`research/samples_v2.json` 的 5 分钟 bars 重放 4,000 个样本 × 37 个特征
（base 8 + 7 指标 × 4 周期 + multi）。修复前发现并修复了 4 类静默错配：

| 错配 | 训练口径 | 修复前前端 | 修复 |
|---|---|---|---|
| 趋势斜率 | `closes[n-6]` 收盘价；`<20` 根不给方向 | `bars[n-6].o` 开盘价；`>=5` 根即判方向 | `periodStats` 改收盘价；trend 仅 `n>=20` |
| KDJ | 从第 `n` 根开始暖机（k=d=50） | 从第 0 根开始 | `kdjCalc` 从 `i=n` 开始；门槛 `n+1` |
| OBV | `<8` 根恒为 0 | `>=3` 根就给方向 | `obvCalc` 门槛改 8 |
| ML base | 5m bars 最后收盘/最高/最低/5m VWAP/首 bar 开盘 | 实时 quote 的 price/high/low/分钟 VWAP/开盘 | `mlBuildFeatures` 统一改用 5m bars |

最终结果（`research/ml_v5/intraday_parity_result.json`）：

```text
checked = 4,000 samples × 37 keys = 148,000 comparisons
max_abs_diff = 0
mismatches = {}
ok = true
```

说明：该脚本验证的是核心指标公式与训练侧冻结特征的一致性；`mlBuildFeatures`
中 8 个 base 特征与训练同公式，`idxRet`/日线/tod 仍由 `parity_v5.py` 覆盖。
前端公式路径由 `test/pwa.mjs` 的 M1 intraday 用例做静态 + 数值断言
（`MACD 29/30`、`KDJ 9/10`、`OBV 7/8`、`trend 12/20`）。

## 2. 本轮验证结果

```text
samples = 129,441
idxRet: checked 129,228, uncovered_before_bars5 213, max_abs_diff 0.0
daily:  checked 399 samples (12 features each), max_abs_diff 0.0
tod:    checked 129,441, max_abs_diff 0.0
PWA tests: 1013 pass / 0 fail
intraday: 4,000 samples × 37, max_abs_diff 0
```

说明：213 条是 `research/data/IDX_sz399006.json` 的 5 分钟序列开始前的样本
（bars5 从 2026-07-06 起），不参与本次对齐，不能算通过。

前端公式路径由 `test/pwa.mjs` 的 M1 用例做静态断言；`idxRet` 的真实数值由本脚本
用同一份 5 分钟数据重算，误差 0。

## 3. 暴露出的 regime 问题（M0 门禁为何不能在本窗口通过）

当前 `scorecard_targets.json` 的 regime：

```text
index sz399006, lookback 20, >= +3% strong, <= -3% weak, else neutral
```

holdout 2026-10-15..11-04 的 20 日收益全在 **-26.61% ~ -16.63%**，15 天全部是
`weak`；即使把规则改成“20 日趋势 + 5 日方向”的 v2，15 天仍全部是 `weak`
（`scripts/ml/regime_diag_v5.py`，输出 `research/ml_v5/regime_diag.json`）。
因此要求“跨 ≥3 个 regime”的 gate 在这个固定 holdout 上**永远不可能满足**；
这不是 ml2 的胜率问题，而是**评估窗口只覆盖了单一弱市状态**。

全样本 95 个交易日按 v2 规则的分布：strong 15、neutral 20、weak 47、rebound 13；
说明跨 regime 的 OOS 需要走更长的 walk-forward，而不是这个 15 日窗口。

M1/M2 的处理原则：
1. 不为了让 gate 变绿而把 weak 硬拆成三个标签；
2. 预注册一个覆盖多种市场状态的 OOS 方案（更长的滚动窗口 + 每折 train-only 重训），
   不能用固定 ml2 在训练期内的数据冒充 OOS；
3. 新 regime 必须用 cut 时可得的市场信息（指数趋势/波动/宽度）定义，先写规则再跑；
4. 在拿到真正的多 regime OOS 之前，90% 高置信档继续不成立、不部署新模型。

预注册草案见 `scripts/ml/registry/ml_v5_walkforward_plan.json`（状态：
proposed-not-approved；依赖 M1 数据扩展和 51 维 parity 完成后才可执行；
每折必须 train-only 重训，不能拿固定 ml2 在训练期内冒充 OOS）。

## 4. M1 尚未完成的部分

- 全 A + 至少 2 年日线、5 分钟数据扩展（当前 research/data：397 只，bars5 4000 根
  ≈ 83 个交易日，daily 300 根；不是“2 年全 A”验收口径）；
- 真实板块/资金/公告数据的时点对齐与缺失处理测试；
- 预注册 walk-forward / 多 regime 评估窗口。

**结论：M1 完成的是“先修静默错配 + 可复跑对齐基线”，M1 本身尚未验收完成，
M2 的模型候选更不能提前启动。**

## 5. 线上验证

- 版本：`v1.39.3 · 2026-12-16`
- 提交：`7c13664`（`v1.39.3: M1 intraday 37-feature parity + replay`）
- 线上：`1,524,533` bytes，SHA256 `3573cc757da77f8719ffbbd26f18b9344a26d37434d320d4aa41c8bafabf348d`
  （与本地 `index.html` 字节一致）
- PWA 测试：`1013 pass / 0 fail`

## 6. 5 分钟历史数据源实测（2026-12-16）

为确认 M1 的全 A + 2 年 5 分钟数据是否可取得，实测了以下来源（以 300308 为例）：

| 来源 | 实测深度 / 限制 | 结论 |
|---|---|---|
| 本机东财 Min5 | 37 个日文件，约 32 个交易日 | 不足 |
| 东财 5 分钟 K 线 API | 单次最多 1,536 根；`dktotal=3401`，最早只到 2026-09-16；更早日期返回空 | 不足 |
| 腾讯 `ifzq.gtimg.cn` 5 分钟 | 约 320 根（约 7 个交易日） | 不足 |
| 新浪 5 分钟 K 线 API | `datalen=4000` 得 4000 根（2026-08-13 起）；8000/12000/20000 最多 5001 根（2026-07-15 起） | 最多约 83 个交易日 |
| Baostock | 安装成功；登录/查询 180 秒无响应（网络端口不可用） | 不可用 |
| 通达信 pytdx | 可连通 180.153.18.170:7709 / 115.238.56.198:7709，但 5 分钟、日线、报价查询均返回空 | 不可用 |

**结论：现有免费/本机来源无法提供“全 A + ≥2 年”的 5 分钟历史。**
当前全 A 日线本地数据可覆盖约 2.4 年，但 5 分钟只覆盖约 83 个交易日；
因此 M1 数据扩展需要二选一：

1. 提供/采购更长历史 5 分钟数据（QMT、PTrade、Wind、Tushare 或数据商）；
2. 经确认后将 M1 临时降级为“全 A + 约 83 个交易日”的 interim 验证，
   但必须明确标注：不满足 2 年覆盖，不作为最终 M1 验收。

在数据方案确认前，M1 的 5 分钟数据验收项保持未完成，不启动正式 M2，也不部署新模型。

## 7. 2026-12-16 晚间新下载数据核对

用户用东方财富客户端下载后，实际解析结果（`research/parse_em_min5.py`）：

| 数据 | 股票数 | 时间范围 | 说明 |
|---|---:|---|---|
| 5 分钟 `Min5Data_*_V43.dat` | 5,225 只 A 股（SH 2,319 / SZ 2,906） | 2026-09-18 → 2026-12-16 | 58 个交易日；每只最多 2,768 根；不是近 4 年 |
| 日线 `DayData_*_V43.dat` | 5,441 只 A 股（SH 2,407 / SZ 3,034） | 最早到 2003 年；600519 5,665 根 | 日线确实覆盖 4 年以上 |

`D:\eastmoney\swc8\data\DownloadDataInfo.xml` 同时勾选了 Type 0 / Type 1（1980–2026），
但实际 5 分钟文件只保存了最近约 3 个月；`Min5Data` 文件大小 297.6MB + 411.7MB，
按 40B/条计算约 1,800 万条，只够 5,225 只 × 58 天，不可能包含 4 年 5 分钟。

**当前可用的真实口径：**
- 日线：全 A 4 年+（可直接用于日线特征/市场环境）；
- 5 分钟：全 A 58 个交易日（5,225 只），比原来的 397 只 × 83 天覆盖更广，但时间更短；
- 仍不满足 M1 的“全 A + ≥2 年 5 分钟”。

需要一个明确选择：
1. 重新在东方财富/Choice/QMT 等导出真正的 4 年 5 分钟（若客户端只给近 3 个月，则需数据商）；
2. 先用 5,225 只 × 58 天 5 分钟 + 4 年日线做 **full-A interim** walk-forward；
   结果只作 interim，不作为 M1 2 年验收，也不因此部署模型。

## 8. 通达信 5 分钟数据核验（2026-12-17 00:20）

来源：`D:\new_tdx\vipdoc\{sh,sz,bj}\fzline\*.lc5`；解析器 `scripts/ml/parse_tdx_lc5.py`（已剔除北证 899xxx 指数）。

| 项目 | 结果 |
|---|---:|
| A 股文件/股票 | 5,581 只（SH 2,318 / SZ 2,904 / BJ 359） |
| 5 分钟 bars | 118,552,752 根 |
| 交易日 | 454 天，2025-02-07 → 2026-12-16 |
| 每日根数 | 完整股票均为 48 根；缺失 bar = 0 |
| 全期 454 日股票 | 4,641 只；其余为停牌/次新，最少 4 日 |
| 覆盖口径 | 454 交易日 ≈ 1.86 年（22 个月），略短于 M1 原定“≥2 年”，但覆盖用户指定区间 |
| 北证 | 359 只，含 920725；899050/899601 两个指数已排除 |

**价格/复权核验（2026-12-16 收盘）：**

| 股票 | TDX 5m 聚合收盘 | 腾讯现价 | 结论 |
|---|---:|---:|---|
| 300308 | 445.00 | 445.00 | 一致 |
| 688018 | 166.06 | 166.06 | 一致 |
| 600519 | 1514.02 | 1514.02 | 一致 |
| 920725 | 56.48 | 56.48 | 一致 |

**成交口径：**
- 300308 2026-12-16 TDX 5m 合计成交量 47,495,200 股、成交额 206.26 亿，与腾讯行情 `474952 手 / 206.26 亿` 完全一致；
- 与 EM 日线 `v` 相比，TDX 5m 合计历史上偏大 5%–13%（例：300308 2025-02-07 85,080,800 vs EM 76,269,859），差异约等于首根 09:35 bar 的量，判断为“集合竞价/统计口径”差异；
- 因此 M1 的 5 分钟与日线上下文统一用 **TDX 5m 聚合日线**，不混用 EM 日线 volume；价格/复权无差异。
- 之前“300308 末根 951.0”是误读，原始 lc5 末根 close 为 445.00，已更正。

**结论：** 数据完整、价格未复权且与现价一致，可用于 M1 正式样本；唯一偏差是 454 天略短于严格 2 年。下一步需恢复 goal 后按 TDX 5m + TDX 聚合日线重建 M1 样本与 walk-forward；不达 gate 不部署。
