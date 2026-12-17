# M4：AI + ML 证据分层与解释（v1.40.1）

> 日期：2026-12-17　线上版本：v1.40.1　测试：1025 通过 0 失败  
> 目标：让 AI 的结论“有层可查、有冲突可解释”，而不是把 ML/规则/AI 混成一句模糊结论。  
> **边界：M4 只做证据组织与解释，不进入数值胜率 gate，不改 tier_60_70 冻结结论，不部署模型。**

## 1. 分层契约（L1–L8）

| 层 | 名称 | 来源 | 典型状态 |
|---|---|---|---|
| L1 | 技术面 | 日线趋势/MA/MACD/RSI | ok / partial |
| L2 | 分时量价 | VWAP 偏离、日内位置、量比、5 分钟量比 | ok / missing |
| L3 | 板块/热点 | 行业板块涨跌、环境分、概念匹配 | ok / partial / missing |
| L4 | 大盘环境 | 主要指数涨跌 | ok / partial |
| L5 | 持仓/T+1 | 持仓、成本、浮盈、今日可卖 | ok / none |
| L6 | 风险/止损 | 成本/计划止损、T+1 约束 | ok / partial |
| L7 | ML 参考 | `ml2-2026-11-06` 概率、环境、弱环境不可用 | aux / missing |
| L8 | 历史记忆 | 该股/全市场 AI 历史结论与次日结果 | ok / partial / missing |

状态语义：

- `ok`：数据完整；`partial`：部分数据缺失；`missing`：无数据，**AI 不得引用/编造**；
- `aux`：ML 仅辅助；`none`：空仓（不是缺失）。

机械冲突（系统先算，不依赖 AI）：

1. `L3 板块弱 vs L2 分时强` → 不追高；
2. `L6 已跌破止损` → 纪律优先，不用 ML/AI 翻多；
3. `L7 ML 高分但环境弱` → ML 不加强看多；
4. `L8 历史买入胜率偏低 vs L7 ML 高分` → 降置信；
5. `L1 日线空头 vs L7 ML 高分` → 只作反弹，不追。

## 2. 代码落地

- `index.html`：`buildEvidenceLayers(ev, mlObj, mem)` 生成 `evidenceLayers` / `evidenceConflicts`；
- `buildAIContext()`：新增 `evidenceVersion: "m4-2026-12-17"`、`evidenceLayers`、`evidenceConflicts`，并把 ML/历史记忆只计算一次；
- `aiSystemPrompt()`：新增 M4 硬规则——`brief`/`reason` 用 `[L1]…[L8]` 至少引用 2 条核心证据；`missing/none` 不得引用；必须处理 `evidenceConflicts`；无法解释冲突倾向 wait/降仓；**不改变 unified 规则硬 gate**；
- 重点 5 只：`buildTop5AIContext()` 增加 `evidenceContract`，`top5AISystemPrompt()` 要求 `reason` 用 `[技术]/[分时]/[板块]/[大盘]/[持仓]/[历史]` 标注至少 2 类证据，冲突优先 watch/减仓；
- `generateAIBrief()`：把本轮 `evidenceSnap` 挂到 `st.evidenceSnap`；
- `aiLogPush()`：单只 AI 日志新增 `evidence: { layers, conflicts, cited }`，`cited` 从 `[Lx]` 提取，供后续审核；重点 5 只走轻量契约，不写入单只证据快照。

## 3. M4 审核指标（前向）

> 旧 AI 账本没有证据字段，不能回填；只对 v1.40.0 之后的新记录统计。

| 指标 | 定义 | 目标 |
|---|---|---:|
| 证据覆盖率 | 一次单只 AI 中 `status=ok/partial/aux` 的层数 / 8 | ≥6/8 |
| 层引用率 | `evidence.cited` 至少 2 个合法层号的记录占比 | ≥90% |
| 冲突确认率 | 有 `evidence.conflicts` 时，AI 文本出现对应层号/冲突说明的占比 | ≥80% |
| 缺失层误引 | 引用 `status=missing/none` 层号的次数 | 0 |
| 解释与规则一致 | AI 方向与 unified 不矛盾（wait/减仓允许保守） | 100% |

这些指标衡量“解释质量”，**不等于预测胜率**；不得拿解释分替代 `tier_60_70` 的数值 gate。

### M4 自动审核工具（v1.40.1）

- `m4AuditStats()` 在 AI 台账卡片内实时统计：带证据包记录数、`[Lx]`≥2 引用率、引用 `missing/none` 层次数、冲突条数、冲突时未看多率；
- `aiLogExport()` 导出 `hk-radar-ai-log-*.json`，含 `audit` 摘要与 `entries`，供离线复核；
- 当前“冲突处理”自动审核采用**行为口径**（有冲突时 AI 方向不得为 buy），对应指标名 `冲突未看多率`；
  文本级“冲突确认率”需要保存完整 `brief` 并解析引用，暂不纳入自动统计，避免把截断的 `reason` 当完整文本。

## 4. 验证

- `node test/pwa.mjs`：1025 通过 / 0 失败（M4 分层 9 项 + M4 审核/导出 4 项静态测试）；
- 旧 v1.39.3 的 `APP_VERSION` / 历史断言已全部更新到 v1.40.1；
- v1.40.1 新增 `m4AuditStats` / `aiLogExport` 与台账导出按钮；
- 未改 `unifiedSignal`、买卖 gate、ML 模型或阈值；模型仍不部署。

## 5. 仍未完成

- M1 正式数据：需要 4 年全 A 5 分钟 + 全市场资金流/盘口/大单；当前 TDX 454 日、4 年日线只能支撑 60%–70% 的证据；
- M4 前向日志需要真实交易日累积，当前只有契约、代码与审核/导出工具；
- 未来数据补齐后再重跑 M1/M2、M3 与 `tier_60_70`，不提前改目标。
