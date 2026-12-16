"""M2 interim diagnostic: regime + feature-direction stability on full-A 58d samples.

Reads research/samples_em5.json (interim, not M1 acceptance) and reports:
  - per-fold market regime mix (index 5d return buckets)
  - base win rate / net return by regime
  - single-feature AUC by fold, and features whose direction flips between wf1 and holdout

No model is trained or deployed here. Pure diagnostic.
"""
from __future__ import annotations

import io
import json
import os
import time
import numpy as np
from sklearn.metrics import roc_auc_score

BASE = r"E:\12-1-good\hk-radar-pwa\research"
PATH = os.path.join(BASE, "samples_em5.json")
OUT = os.path.join(BASE, "ml_v5")
DOC = r"E:\12-1-good\hk-radar-pwa\docs\ML_v5_interim_regime.md"
COST = 0.25

FEATS = [
    "dayRet", "gap", "dayPos", "vwapDev", "ret30", "ret60", "volRatio", "amp",
    "t5", "t15", "t30", "t60", "m5", "m15", "m30", "m60",
    "k5", "k15", "k30", "k60", "r5", "r15", "r30", "r60",
    "b5", "b15", "b30", "b60", "o5", "o15", "o30", "o60",
    "d5", "d15", "d30", "d60", "multi", "idxRet", "idxRet30",
    "idxPrevRet", "idxMaDev", "idx5Ret",
]
KEY_FEATS = ["dayRet", "gap", "dayPos", "vwapDev", "ret30", "volRatio",
             "idxRet", "idxMaDev", "idx5Ret", "idxPrevRet"]
REGIME_BOUND = 1.0  # index 5d return percent: > +1 up, < -1 down, else chop

t0 = time.time()
data = json.load(io.open(PATH, encoding="utf-8"))
ss = data["samples"]
print("loaded", len(ss), round(time.time() - t0, 1), flush=True)

n = len(ss)
codes = np.empty(n, dtype=object)
dates = np.empty(n, dtype=object)
y = np.empty(n, dtype=np.int8)
ret = np.empty(n, dtype=np.float32)
X = np.empty((n, len(FEATS)), dtype=np.float32)
for i, s in enumerate(ss):
    codes[i] = s["code"]
    dates[i] = s["date"]
    y[i] = 1 if s.get("win") else 0
    ret[i] = float(s.get("exitRet", 0.0))
    f = s.get("f", {})
    for j, k in enumerate(FEATS):
        v = f.get(k, 0.0)
        try:
            v = float(v)
        except Exception:
            v = 0.0
        X[i, j] = v if np.isfinite(v) else 0.0
del ss
print("matrix", X.shape, round(time.time() - t0, 1), flush=True)

ud = sorted(set(dates.tolist()))
fi = {k: FEATS.index(k) for k in FEATS}
print("dates", len(ud), ud[0], ud[-1], "codes", len(set(codes.tolist())), flush=True)

# expanding walk-forward test windows, identical to train_interim_fullA.py
n_d = len(ud)
folds = [
    ("wf1", int(n_d * 0.45), int(n_d * 0.62)),
    ("wf2", int(n_d * 0.62), int(n_d * 0.80)),
    ("holdout", int(n_d * 0.80), n_d),
]


def regime_of(v: float) -> str:
    if v > REGIME_BOUND:
        return "up"
    if v < -REGIME_BOUND:
        return "down"
    return "chop"


def fold_stats(mask: np.ndarray) -> dict:
    yy = y[mask]
    rr = ret[mask]
    out = {
        "n": int(mask.sum()),
        "base_win": round(float(yy.mean()) * 100, 2),
        "base_net_pct": round(float(rr.mean() - COST), 3),
        "dates": [str(dates[mask].min()), str(dates[mask].max())],
    }
    regs = {}
    for reg in ("up", "chop", "down"):
        rm = mask & (np.array([regime_of(v) for v in X[:, fi["idx5Ret"]]]) == reg)
        if rm.sum() == 0:
            regs[reg] = {"n": 0}
            continue
        regs[reg] = {
            "n": int(rm.sum()),
            "share_pct": round(float(rm.sum()) / float(mask.sum()) * 100, 2),
            "base_win": round(float(y[rm].mean()) * 100, 2),
            "base_net_pct": round(float(ret[rm].mean() - COST), 3),
        }
    out["regimes"] = regs
    return out


fold_auc = {}
fold_base = {}
for name, a, b in folds:
    mask = np.array([d in set(ud[a:b]) for d in dates])
    fold_base[name] = fold_stats(mask)
    aucs = {}
    for k in FEATS:
        v = X[:, fi[k]]
        if float(np.std(v)) == 0:
            continue
        try:
            aucs[k] = round(float(roc_auc_score(y[mask], v[mask])), 4)
        except Exception:
            pass
    fold_auc[name] = aucs
    print(name, fold_base[name], flush=True)

# features whose direction flips between wf1 and holdout
flips = []
for k in FEATS:
    if k not in fold_auc["wf1"] or k not in fold_auc["holdout"]:
        continue
    a1 = fold_auc["wf1"][k]
    a2 = fold_auc["wf2"][k]
    a3 = fold_auc["holdout"][k]
    strength = abs(a3 - a1)
    flips.append({
        "feature": k,
        "auc_wf1": a1, "auc_wf2": a2, "auc_holdout": a3,
        "flip": bool((a1 - 0.5) * (a3 - 0.5) < 0),
        "abs_diff": round(strength, 4),
    })
flips.sort(key=lambda d: -d["abs_diff"])

# per-date regime / breadth / base rate
date_rows = []
for d in ud:
    m = dates == d
    if not m.any():
        continue
    x5 = float(np.mean(X[m, fi["idx5Ret"]]))
    br = float(np.mean(X[m, fi["dayRet"]] > 0)) * 100
    date_rows.append({
        "date": str(d),
        "n": int(m.sum()),
        "idx5Ret_mean": round(x5, 3),
        "breadth_pct": round(br, 2),
        "base_win": round(float(y[m].mean()) * 100, 2),
        "mean_ret": round(float(ret[m].mean()), 3),
        "regime": regime_of(x5),
    })

# single-feature AUC by regime within all OOS (wf1+wf2+holdout)
oos = np.zeros(n, dtype=bool)
for _, a, b in folds:
    oos |= np.isin(dates, ud[a:b])
reg_arr = np.array([regime_of(v) for v in X[:, fi["idx5Ret"]]])
reg_auc = {}
for reg in ("up", "chop", "down"):
    rm = oos & (reg_arr == reg)
    if rm.sum() < 100:
        reg_auc[reg] = {"n": int(rm.sum())}
        continue
    aa = {}
    for k in KEY_FEATS:
        try:
            aa[k] = round(float(roc_auc_score(y[rm], X[rm, fi[k]])), 4)
        except Exception:
            pass
    reg_auc[reg] = {"n": int(rm.sum()), "base_win": round(float(y[rm].mean()) * 100, 2),
                    "auc": aa}

res = {
    "dataset": "research/samples_em5.json",
    "note": "interim M2 regime diagnostic; 58 trading days of 5m; not M1 acceptance",
    "samples": int(n), "codes": int(len(set(codes.tolist()))), "dates": len(ud),
    "date_range": [ud[0], ud[-1]], "regime_bound_pct": REGIME_BOUND,
    "folds": fold_base,
    "feature_auc": fold_auc,
    "top_flips": [d for d in flips if d["flip"]][:15],
    "top_abs_diff": flips[:15],
    "regime_auc_oos": reg_auc,
    "dates": date_rows,
}
json.dump(res, io.open(os.path.join(OUT, "interim_regime.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

md = [
    "# ML v5 · 全 A 58 日 interim 市场阶段与特征方向稳定性诊断",
    "",
    "> 诊断对象：`research/samples_em5.json`（1.12M 条，58 个交易日 5 分钟数据；interim，不是 M1 验收）。",
    "> 目的：解释 M2 三个 fold 的 AUC/高置信胜率剧烈反转，判断是模型问题还是市场阶段/特征方向问题。",
    "",
    "## 1. 市场阶段定义",
    "",
    f"- 用 sample 中的 `idx5Ret`（指数 5 日收益，%）分桶：> +{REGIME_BOUND}% = up，< -{REGIME_BOUND}% = down，其余 chop；",
    "- 市场宽度 breadth = 当日样本中 `dayRet > 0` 的股票占比；",
    "- 标签：T+1 目标 +2% / 止损 -1.5%；成本 0.25%/笔。",
    "",
    "## 2. 三个测试窗口的市场阶段与基准",
    "",
    "| Fold | 测试日期 | n | 基准胜率 | 基准净收益/笔 | up 占比/胜率 | chop 占比/胜率 | down 占比/胜率 |",
    "|:--|:--|--:|--:|--:|:--|:--|:--|",
]
for name, _, _ in folds:
    f = fold_base[name]
    r = f["regimes"]
    def fmt(reg):
        d = r.get(reg, {})
        if not d.get("n"):
            return "-"
        return f"{d.get('share_pct', 0)}% / {d.get('base_win')}%（{d.get('base_net_pct')}%）"
    md.append(f"| {name} | {f['dates'][0]} → {f['dates'][1]} | {f['n']} | {f['base_win']}% | {f['base_net_pct']}% | {fmt('up')} | {fmt('chop')} | {fmt('down')} |")
md += ["", "## 3. 单特征方向稳定性（AUC，>0.5 表示特征值越高越容易赢）", "",
       "| 特征 | wf1 AUC | wf2 AUC | holdout AUC | 方向翻转 | 最大差 |",
       "|:--|--:|--:|--:|:--:|--:|"]
for d in flips[:15]:
    md.append(f"| {d['feature']} | {d['auc_wf1']} | {d['auc_wf2']} | {d['auc_holdout']} | {'是' if d['flip'] else '否'} | {d['abs_diff']} |")
md += ["", "## 4. 分阶段单特征 AUC（三个测试窗口合并）", "",
       "| 阶段 | n | 基准胜率 | " + " | ".join(KEY_FEATS) + " |",
       "|:--|--:|--:|" + "|".join(["--:"] * len(KEY_FEATS)) + "|"]
for reg in ("up", "chop", "down"):
    r = reg_auc.get(reg, {})
    if not r.get("n"):
        continue
    md.append(f"| {reg} | {r['n']} | {r.get('base_win')}% | " + " | ".join(str(r.get("auc", {}).get(k, "-")) for k in KEY_FEATS) + " |")

md += ["", "## 5. 解读", "",
       "1. 如果三个窗口的 up/chop/down 占比差异很大，且同一特征在 wf1 与 holdout 的 AUC 方向相反，则 M2 的不稳定主要来自**市场阶段切换**，不是单一模型复杂度问题；",
       "2. 如果某些特征在 chop/down 中反向、在 up 中正向，说明它们本质上是**趋势/动量因子**，不能在全市场全阶段直接线性使用；",
       "3. 下一步（M2）：按 regime 分层训练/评估，或把 regime 作为门控；仍然必须通过“高置信档 ≥90%、覆盖、样本、成本、回撤”四门才可部署；",
       "4. 本诊断不训练新模型、不改变线上 v1.39.3 的 ml2 辅助模型。",
       "", "## 6. 逐日明细（前/后各 10 日）", "",
       "| 日期 | n | idx5Ret均值 | 宽度% | 基准胜率% | 均值收益% | 阶段 |",
       "|:--|--:|--:|--:|--:|--:|:--|"]
for row in date_rows[:10] + date_rows[-10:]:
    md.append(f"| {row['date']} | {row['n']} | {row['idx5Ret_mean']} | {row['breadth_pct']} | {row['base_win']} | {row['mean_ret']} | {row['regime']} |")
io.open(DOC, "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
print("saved", DOC, "elapsed", round(time.time() - t0, 1), flush=True)
print("top flips", json.dumps([d for d in flips if d["flip"]][:8], ensure_ascii=False), flush=True)
