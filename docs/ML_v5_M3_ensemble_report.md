# ML v5 · M3 集成实验报告（2026-12-17）

> 目标：用户已把目标下调为 `tier_60_70`（扣费胜率≥60%、覆盖≥0.5%、Wilson 95% 下界≥55%、单 fold 最大回撤≤20%、wf1/wf2/holdout 三折全过；见 `docs/ML_v5_V2_target.md`）。  
> 本轮只做固定口径集成测试，**不做 holdout 调参、不部署、不改线上**。

## 1. M3a：base HGB（63 特征）+ M2c 横截面 rank HGB（81 特征）

脚本：`research/train_tdx_m3_ensemble.py`；明细：`research/ml_v5/m3_ensemble_result.json`。
两个模型都只用测试窗口之前的数据训练；集成权重固定为 0.5/0.5 与 0.4/0.6，输出按分数取 top0.5%/1%/2%。

| fold | base AUC | rank AUC | base top1 胜率 | rank top1 胜率 | 集成后最好 top1 |
|---|---:|---:|---:|---:|---:|
| wf1 | 0.5800 | 0.5796 | 54.27% | 45.93% | 53.93% |
| wf2 | 0.6002 | 0.5865 | 32.47% | 33.03% | 48.84% |
| holdout | 0.5767 | 0.5733 | 68.74% | 60.08% | 64.91% |

- 没有任何集成候选三折全过；top1 只在 holdout 过，top0.5 也只在 holdout 过。
- base 模型在 holdout top0.5 达到 79.49%，但 wf2 只有 27.29%；**期间/regime 稳定性问题没有因为简单集成而消失**。

## 2. M3b：M2b 滚动校准概率 + base 全窗口概率

脚本：`research/train_tdx_m3b_rolling_ensemble.py`；明细：`research/ml_v5/m3b_rolling_ensemble_result.json`。
M2b 每月用前 120 交易日重训 + isotonic；base 用测试起点前全部数据。先分别按日转百分位 rank，再固定 0.5/0.5 等权。

| 候选 | wf1 | wf2 | holdout | 过 fold |
|---|---:|---:|---:|---:|
| rolling_cal top0.5 | 68.05% / 0.50% ✅ | 71.69% / 0.50% ✅ | 50.44% / 0.50% ❌ | 2/3 |
| rolling_cal top1.0 | 68.85% / 1.00% ✅ | 62.20% / 1.00% ✅ | 38.18% / 1.00% ❌ | 2/3 |
| base top0.5 | 54.73% / 0.50% ❌ | 27.29% / 0.50% ❌ | 79.49% / 0.50% ✅ | 1/3 |
| base top1.0 | 54.27% / 1.00% ❌ | 32.47% / 1.00% ❌ | 68.74% / 1.00% ✅ | 1/3 |
| base_plus_cal w50 top0.5 | 54.49% / 0.50% ❌ | 48.36% / 0.50% ❌ | 38.55% / 0.50% ❌ | 0/3 |
| base_plus_cal w50 top1.0 | 53.22% / 1.00% ❌ | 48.17% / 1.00% ❌ | 39.23% / 1.00% ❌ | 0/3 |

**结论：M3a/M3b/M3c 均无候选满足 `tier_60_70` 三折全过。** 简单平均/排名平均反而把 holdout 的优势抹掉；滚动校准在 wf1/wf2 过、holdout 不过，base 反过来，二者在 holdout 上不是互补而是互相拖累。

## 3. M3c：按 regime 混合 base / 滚动校准

脚本：`research/train_tdx_m3c_regime_mix.py`；明细：`research/ml_v5/m3c_regime_mix_result.json`。
规则只在 wf1/wf2 上选择（按“两折中较差一折的胜率”最大），然后看 holdout。

| 规则选择 | wf1 | wf2 | holdout | 过 fold |
|---|---:|---:|---:|---:|
| 选中 mix4_q2.0（强=base，中=base，弱=cal，top2%） | 61.83% | 49.80% | 31.80% | 1/3 |

各 regime 单独 top1% 的胜率（更直观地显示翻转）：

| regime | wf1 base / cal | wf2 base / cal | holdout base / cal |
|---|---:|---:|---:|
| strong | 63.84 / 56.16 | 39.32 / 31.43 | 74.69 / 86.11 |
| neutral | 56.82 / 69.59 | 46.09 / 7.35 | 15.38 / 26.45 |
| weak | 31.66 / 89.34 | 23.14 / 77.60 | 72.94 / 38.23 |

- 强 regime 在 holdout 很好（base 74.69%、cal 86.11%），但 wf2 两模型都只有 31–39%；
- 弱 regime 在 wf1/wf2 cal 89%/77.6%，holdout 反而 base 72.94%、cal 38.23%；
- neutral 在 holdout 全部失效；
- **当前 regime 标签（20 日指数收益）不能稳定指示个股可预测性**；M3c 没有候选三折全过。

## 4. 诊断

1. 三个窗口的**有效信号方向不稳定**：同一模型在 wf2 与 holdout 的 top 分位胜率可以差 20–40 个百分点；这不是阈值问题，是 regime/样本分布问题。
2. 目前特征只有 5 分钟量价 + 日线 + 行业/横截面 rank（63/81 维），**没有全市场资金流、盘口、大单、真实可成交价**；模型对 regime 的暴露无法被稳定识别。
3. 现有证据下，**把目标定成 60%–70% 三折全过仍然偏乐观**；能稳定验证的是“辅助排序弱能力”，不是“可部署的 60% 胜率策略”。
4. 因此本轮**不改线上模型、不改阈值、不部署**；线上仍 v1.39.3。

## 5. 下一步

- **M3c（可选，若继续无新数据）**：只做 regime 条件化/不确定度门控的研究，不把 holdout 当调参集；若仍无三折全过，明确维持“研究候选”状态。
- **M4**：AI+ML 证据分层与解释（AI 输出作为证据/风险解释，不进入数值胜率 gate）。
- **数据补齐**：4 年 5 分钟、全市场资金流/盘口/大单、真实可成交价；补齐后再重跑同一目标契约，提升 60%–70% 目标才有基础。
- 目标契约不变：`scripts/ml/scorecard_targets_v2.json`；不达 gate 不部署。

## 6. 复现

```powershell
cd E:\12-1-good\hk-radar-pwa
python -X utf8 research\train_tdx_m3_ensemble.py
python -X utf8 research\train_tdx_m3b_rolling_ensemble.py
python -X utf8 scripts\ml\score_v2_candidates.py
```
