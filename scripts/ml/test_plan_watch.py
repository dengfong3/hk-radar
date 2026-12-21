# -*- coding: utf-8 -*-
"""计划监控单元测试：午休断档不被拼成连续低于 450.50。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_watch_300308 import analyze  # noqa: E402


def make_rows(start_h, start_m, n, price, step=60):
    rows = []
    total = start_h * 3600 + start_m * 60
    for i in range(n):
        s = total + i * step
        rows.append({"time": "%02d:%02d:%02d" % (s // 3600, (s % 3600) // 60, s % 60), "price": price})
    return rows


def test_lunch_gap_resets_current_window():
    rows = make_rows(10, 17, 74, 449.0) + make_rows(13, 0, 17, 448.0)
    out = analyze(rows)
    assert out["current_below_start"] == "13:00:00", out
    assert out["current_below_seconds"] == 960, out
    assert out["max_below_seconds"] == 4380, out
    assert "reduce_100:below_450.50_for_4380s" in out["triggers"], out
    assert "afternoon_rebreak:below_450.50_for_960s" in out["triggers"], out


def test_above_threshold_no_triggers():
    rows = make_rows(9, 30, 30, 452.0)
    out = analyze(rows)
    assert out["current_below"] is False, out
    assert out["triggers"] == [], out
    assert out["status"] == "watching", out


def test_hard_stop_trigger():
    rows = make_rows(9, 30, 10, 449.0) + [{"time": "09:40:00", "price": 435.0}]
    out = analyze(rows)
    assert any(t.startswith("hard_stop") for t in out["triggers"]), out


if __name__ == "__main__":
    test_lunch_gap_resets_current_window()
    test_above_threshold_no_triggers()
    test_hard_stop_trigger()
    print("plan_watch 3/3 PASS")
