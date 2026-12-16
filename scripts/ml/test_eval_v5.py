#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small dependency-free regression tests for the M0 scorecard evaluator."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eval_v5 as E


def approx(a, b, tol=1e-6):
    return a is not None and abs(a - b) <= tol


def test_tree_orientation():
    t = {"f": [-2], "t": [-2.0], "l": [-1], "r": [-1], "v": [0.3]}
    x = [0.0]
    # 旧导出：v 是 class0 概率 -> 胜率 0.7；新导出带 vClass=1 -> 0.3。
    assert approx(E.rf_predict({"trees": [t]}, x), 0.7)
    assert approx(E.rf_predict({"trees": [t], "vClass": 1}, x), 0.3)


def test_tree_split():
    # root f0 <= 1 -> left leaf 0.2(class0) or 0.8(class1); else right leaf 0.9(class0).
    t = {"f": [0, -2, -2], "t": [1.0, -2.0, -2.0], "l": [1, -1, -1], "r": [2, -1, -1],
         "v": [0.5, 0.2, 0.9]}
    assert approx(E.rf_predict({"trees": [t]}, [0.5]), 0.8)
    assert approx(E.rf_predict({"trees": [t]}, [2.0]), 0.1)


def test_wilson_and_limits():
    lo, hi = E.wilson(85, 100)
    assert 75 < lo < 80 and 90 < hi < 93
    assert E.limit_pct("300001") == 20.0
    assert E.limit_pct("920725") == 30.0
    assert E.limit_pct("600000") == 10.0
    assert E.is_one_word((10, 10, 10, 10))
    assert not E.is_one_word((10, 11, 9, 10))


def test_auc_and_gate():
    rows = [
        {"p": 0.9, "winNet": True, "net": 1.0, "eligible": True, "regime": "neutral", "date": "2026-01-01", "code": "1",
         "winTarget": 1, "winOpenNet": 0, "winCloseNet": 1},
        {"p": 0.8, "winNet": True, "net": 1.0, "eligible": True, "regime": "neutral", "date": "2026-01-02", "code": "2",
         "winTarget": 1, "winOpenNet": 0, "winCloseNet": 1},
        {"p": 0.4, "winNet": False, "net": -1.0, "eligible": True, "regime": "neutral", "date": "2026-01-03", "code": "3",
         "winTarget": 0, "winOpenNet": 0, "winCloseNet": 0},
        {"p": 0.3, "winNet": False, "net": -1.0, "eligible": True, "regime": "neutral", "date": "2026-01-04", "code": "4",
         "winTarget": 0, "winOpenNet": 0, "winCloseNet": 0},
    ]
    m = E.metrics(rows, 0.7)
    assert m["n"] == 2 and m["winNet"] == 100.0 and m["auc"] is None
    b = E.metrics(rows, None)
    assert b["n"] == 4 and b["winNet"] == 50.0 and approx(b["auc"], 1.0)
    assert not E.gate_ok(m, {"primary": {"sample_min": 100, "coverage_min": 0.05, "precision_min": 0.9,
                                        "wilson_lower_min": 85, "regimes_min": 3}})


if __name__ == "__main__":
    test_tree_orientation()
    test_tree_split()
    test_wilson_and_limits()
    test_auc_and_gate()
    print("test_eval_v5: OK (4 tests)")
