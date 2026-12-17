# -*- coding: utf-8 -*-
"""Focus report regression checks (no network; uses local generated files).

Run: python scripts\\ml\\test_focus_reports.py
"""
import io
import os
import re
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FOCUS = os.path.join(BASE, "research", "focus", "300308")
REVIEW = os.path.join(FOCUS, "review_20261217.md")
PREMARKET = os.path.join(FOCUS, "20261218_premarket.md")


def read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


class TestFocusReports(unittest.TestCase):
    def test_premarket_uses_last_close_as_next_day_gap_reference(self):
        self.assertTrue(os.path.exists(PREMARKET), PREMARKET)
        txt = read(PREMARKET)
        self.assertIn("昨收（次日基准） | 457.99", txt)
        self.assertIn("高开 +1.5% 约 464.86", txt)
        self.assertIn("低开 -1.5% 约 451.12", txt)
        # The old bug used the previous day's prev close 445; do not regress.
        self.assertNotIn("高开 +1.5% 约 451.67", txt)
        self.assertNotIn("低开 -1.5% 约 438.32", txt)

    def test_review_has_market_and_cpo_breadth(self):
        self.assertTrue(os.path.exists(REVIEW), REVIEW)
        txt = read(REVIEW)
        self.assertIn("CPO 同行环境：6 只中上涨", txt)
        self.assertIn("市场环境", txt)
        self.assertIn("上证指数", txt)
        self.assertIn("创业板指", txt)
        self.assertIn("科创50", txt)

    def test_review_has_premarket_auction_and_ledger_sections(self):
        txt = read(REVIEW)
        self.assertIn("盘前/竞价文件", txt)
        self.assertIn("弹窗结果台账", txt)
        self.assertIn("今日暂无弹窗记录", txt)

    def test_auction_script_uses_auction_record_only(self):
        p = os.path.join(BASE, "scripts", "ml", "focus_auction.py")
        txt = read(p)
        self.assertIn('"auction"', txt)
        self.assertIn("gap =", txt)
        self.assertIn("不构成投资建议", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
