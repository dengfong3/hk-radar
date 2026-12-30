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
sys.path.insert(0, os.path.join(BASE, "scripts", "ml"))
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

    def test_review_corrections_are_recorded(self):
        txt = read(os.path.join(FOCUS, "20261217.md"))
        self.assertIn("4,737", txt)
        self.assertIn("454.95", txt)
        self.assertIn("09:25", txt)
        self.assertNotIn("上午缺失", txt)

    def test_focusopen_task_and_output_exist(self):
        plan = read(os.path.join(BASE, "scripts", "ml", "focus_review.py"))
        installer = read(os.path.join(BASE, "scripts", "install_tasks.ps1"))
        wrapper = read(os.path.join(BASE, "scripts", "run_scheduled_task.ps1"))
        self.assertIn("--open", plan)
        self.assertIn("HKRadar-FocusOpen", installer)
        self.assertIn("focusopen", wrapper)
        self.assertIn("open_", plan)
        self.assertIn("latest_open", plan)

    def test_account_section_uses_confirmed_basis(self):
        mod = read(os.path.join(BASE, "scripts", "ml", "focus_account.py"))
        self.assertIn("393.5876", mod)
        self.assertIn("205917.60", mod)
        self.assertIn("163018.10", mod)
        self.assertIn("171598.0", mod)
        self.assertIn("457.99", mod)
        self.assertIn("549.59", mod)
        self.assertIn("435.09", mod)
        self.assertIn("历史成本", mod)
        self.assertIn("不作考核", mod)
        self.assertIn("考核基准", mod)
        self.assertIn("主考核=股价", mod)
        self.assertIn("本轮账户收益", mod)
        self.assertIn("本轮股价涨跌", mod)
        self.assertIn("距 +20%% 股价目标", mod)

    def test_baseline_price_has_zero_performance(self):
        from focus_account import account_lines
        txt = "\n".join(account_lines(457.99))
        self.assertIn("基准（12-17 收盘）", txt)
        self.assertIn("**+0.00%**", txt)
        self.assertIn("**+0.00%**", txt)
        self.assertIn("还差 **34,320 元**", txt)
        self.assertIn("缓冲 **8,580 元**", txt)
        self.assertIn("549.59", txt)
        self.assertIn("435.09", txt)

    def test_price_plus_20_is_not_account_plus_20(self):
        from focus_account import account_lines
        txt = "\n".join(account_lines(549.59))
        # price +20% from 457.99, but 80k cash makes account only about +10.68%
        self.assertIn("**+10.68%**", txt)
        self.assertIn("**+20.00%**", txt)
        self.assertIn("还差 **16,000 元**", txt)
        self.assertIn("缓冲 **26,900 元**", txt)

    def test_actual_position_section_uses_confirmed_user_trade(self):
        from focus_account import actual_lines
        acct = {
            "base_equity": 171598.0,
            "actual": {
                "updated_at": "2026-12-22T10:28:00+08:00",
                "shares": 0, "old_shares": 0, "new_shares": 0, "new_locked_today": 0,
                "cost_old": 393.5876, "cost_new": 454.99, "cost_fifo": 0.0, "total_cost": 0.0,
                "sales": [
                    {"shares": 100, "price": 447.58, "cost": 393.5876, "time": "10:43"},
                    {"shares": 100, "price": 445.22, "cost": 393.5876, "time": "14:54"},
                    {"shares": 100, "price": 440.65, "cost": 454.99, "time": "10:28"},
                ],
                "sale_price": 440.65,
                "cash": 167846.0, "realized": 9128.48,
            },
        }
        txt = "\n".join(actual_lines(448.0, acct))
        self.assertIn("实际持仓", txt)
        self.assertIn("447.58", txt)
        self.assertIn("445.22", txt)
        self.assertIn("440.65", txt)
        self.assertIn("167,846", txt)
        self.assertIn("9128.48", txt)
        self.assertIn("当前总持仓 | **0 股**", txt)
        self.assertIn("100% 现金", txt)
        self.assertIn("167,846 元 / -2.19%", txt)
        self.assertIn("已清仓", txt)
        self.assertIn("不是当前实盘", txt)

    def test_t1_lock_expires_on_next_day(self):
        """2026-12-21 new shares lock on 12/21; on 12/22 they are sellable."""
        import json
        import tempfile
        import focus_account as fa

        old_file = fa.ACCOUNT_FILE
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            actual = {
                "updated_at": "2026-12-21T14:54:00+08:00",
                "shares": 100, "old_shares": 0, "new_shares": 100,
                "new_locked_today": 100,
                "cost_old": 393.5876, "cost_new": 454.99,
                "cost_fifo": 454.99, "total_cost": 45499.0,
                "sales": [
                    {"shares": 100, "price": 447.58, "cost": 393.5876, "time": "10:43"},
                    {"shares": 100, "price": 445.22, "cost": 393.5876, "time": "14:54"},
                ],
                "cash": 123781.0, "realized": 10562.48,
            }
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump({"actual": actual}, f, ensure_ascii=False)
            fa.ACCOUNT_FILE = path
            txt = "\n".join(fa.account_lines(448.0))
            self.assertIn("今日可卖 / 锁定 | **100 股 / 0 股**", txt)
            self.assertIn("已解锁", txt)
            self.assertNotIn("今日可卖 / 锁定 | **0 股 / 100 股**", txt)
        finally:
            fa.ACCOUNT_FILE = old_file
            try:
                os.remove(path)
            except OSError:
                pass

    def test_auction_crosschecks_tencent_open(self):
        p = os.path.join(BASE, "scripts", "ml", "focus_auction.py")
        txt = read(p)
        self.assertIn("def tencent_quote", txt)
        self.assertIn("腾讯 09:26 实盘核对", txt)
        self.assertIn("数据差异提示", txt)
        self.assertIn("0.2", txt)

    def test_premarket_refuses_late_overwrite_without_force(self):
        p = os.path.join(BASE, "scripts", "ml", "focus_premarket.py")
        txt = read(p)
        self.assertIn("--force", txt)
        self.assertIn("existing, skip", txt)
        self.assertIn("妙想 MCP 基本面/估值", txt)

    def test_mcp_label_uses_miaoxiang(self):
        p = os.path.join(BASE, "scripts", "ml", "focus_review.py")
        txt = read(p)
        self.assertIn("妙想 MCP 快照交叉核验", txt)
        self.assertNotIn("同花顺 MCP 快照交叉核验", txt)

    def test_shadow_evaluator_is_daily_and_wired(self):
        p = os.path.join(BASE, "scripts", "ml", "alert_shadow_1218.py")
        shadow = read(p)
        wrapper = read(os.path.join(BASE, "scripts", "run_scheduled_task.ps1"))
        self.assertIn('"--date"', shadow)
        self.assertIn("%s_alert_shadow.json", shadow)
        self.assertIn("alert_shadow_1218.py", wrapper)
        self.assertIn("focusreview", wrapper)

    def test_shadow_summary_requires_five_days(self):
        p = os.path.join(BASE, "scripts", "ml", "alert_shadow_summary.py")
        txt = read(p)
        wrapper = read(os.path.join(BASE, "scripts", "run_scheduled_task.ps1"))
        self.assertIn("min_days_for_decision", txt)
        self.assertIn("ready_for_decision", txt)
        self.assertIn("alert_shadow_summary.py", wrapper)

    def test_live_shadow_is_shadow_only_and_wired(self):
        p = os.path.join(BASE, "scripts", "ml", "alert_shadow_live.py")
        txt = read(p)
        wrapper = read(os.path.join(BASE, "scripts", "run_scheduled_task.ps1"))
        installer = read(os.path.join(BASE, "scripts", "install_tasks.ps1"))
        self.assertIn("Shadow only", txt)
        self.assertIn("shadow_only", txt)
        self.assertIn("shadowlive", wrapper)
        self.assertIn("HKRadar-ShadowLive", installer)

    def test_focus_review_surfaces_shadow_live(self):
        txt = read(os.path.join(BASE, "scripts", "ml", "focus_review.py"))
        self.assertIn("影子规则（仅观察，不改生产弹窗）", txt)
        self.assertIn("shadow_live.json", txt)
        self.assertIn("不替代生产弹窗", txt)

    def test_monday_power_on_schedule_is_after_0830(self):
        installer = read(os.path.join(BASE, "scripts", "install_tasks.ps1"))
        # 2026-12-30：盘前链已前移到 08:15 盘前稿 / 08:18 体检 / 08:20 PWA / 08:25 前交付结论；
        # 仍在 09:15 开盘前完成，满足“周一 08:30 后再开机也能补跑”的设计目的。
        self.assertIn('HKRadar-FocusPremarket"; Task = "focuspremarket"; Time = "08:15"', installer)
        self.assertIn('HKRadar-OpenPWA-Pre";   Task = "openPWA";       Time = "08:20"', installer)
        self.assertIn('HKRadar-DataHealth";    Task = "datahealth";    Time = "08:18"', installer)

    def test_l2_today_requires_today_mtime(self):
        """2026-12-30：昨日遗留的 0_300308.dat 不得被误算成今日采集，也不得被 L2Watch 冒名归档。"""
        health = read(os.path.join(BASE, "scripts", "data_health_check.py"))
        watch = read(os.path.join(BASE, "scripts", "watch_l2_focus.py"))
        self.assertIn("def live_today", health)
        self.assertIn("now.date()", health)
        self.assertIn("STALE_SKIP", watch)
        self.assertIn('src_day != args.date', watch)

    def test_plan_watch_prefers_today_forward_quotes(self):
        """2026-12-22 事故：09:20 ticks_auto 是昨日分笔；计划监控必须优先读当日 forward 行情。"""
        txt = read(os.path.join(BASE, "scripts", "ml", "plan_watch_300308.py"))
        self.assertIn("load_forward_quotes", txt)
        self.assertIn("forward_quotes", txt)
        self.assertIn("ticks_auto 把昨日分笔贴今日日期", txt)
        self.assertIn("source", txt)

    def test_ticks_auto_guards_against_previous_day(self):
        """2026-12-22 事故：09:20 backfill 返回上一交易日；日期不匹配时不得写入今日。"""
        txt = read(os.path.join(BASE, "research", "collect_ticks_auto.py"))
        self.assertIn("latest date={d} != today={today}", txt)
        self.assertIn('now().strftime("%H:%M") >= "09:30"', txt)
        self.assertIn("if s.date != today:", txt)

    def test_watch_levels_300308_boundaries(self):
        """2026-12-22 用户未卖出场景：441 破位、447 反弹、435.09 硬止损与 450.50 上沿。"""
        from watch_levels_300308 import classify

        def q(price):
            return {"price": price}

        cases = [
            (435.09, "ALERT_HARD_STOP"),
            (441.0, "ALERT_BREAK_441"),
            (440.99, "ALERT_BREAK_441"),
            (447.0, "ALERT_REBOUND_447"),
            (450.50, "ALERT_REBOUND_447"),
            (450.51, "ABOVE_450_5"),
            (444.70, "WATCH"),
        ]
        for price, want in cases:
            self.assertEqual(classify(q(price), 441.0, 447.0, 435.09, 450.5)[0], want, "price=%s" % price)

    def test_flat_account_after_third_sale(self):
        """2026-12-22 10:28 清仓 100@440.65：账户应为 0 股、现金 167,846、已实现 9,128.48。"""
        from focus_account import actual_lines
        acct = {
            "base_equity": 171598.0,
            "actual": {
                "updated_at": "2026-12-22T10:28:00+08:00",
                "shares": 0, "old_shares": 0, "new_shares": 0, "new_locked_today": 0,
                "cost_old": 393.5876, "cost_new": 454.99, "cost_fifo": 0.0, "total_cost": 0.0,
                "sales": [
                    {"shares": 100, "price": 447.58, "cost": 393.5876, "time": "10:43"},
                    {"shares": 100, "price": 445.22, "cost": 393.5876, "time": "14:54"},
                    {"shares": 100, "price": 440.65, "cost": 454.99, "time": "10:28"},
                ],
                "sale_price": 440.65,
                "cash": 167846.0, "realized": 9128.48,
            },
        }
        txt = "\n".join(actual_lines(440.65, acct))
        self.assertIn("当前总持仓 | **0 股**", txt)
        self.assertIn("100% 现金", txt)
        self.assertIn("167,846", txt)
        self.assertIn("+9,128.48", txt)

    def test_new_position_375_65_has_t1_and_new_stop_plan(self):
        """2026-12-23 14:38 空仓后买入 100@375.65：新仓 T+1 锁定，370/365 新纪律。"""
        from focus_account import actual_lines
        from datetime import date
        acct = {
            "base_equity": 171598.0,
            "actual": {
                "updated_at": date.today().isoformat() + "T14:38:00+08:00",
                "shares": 100, "old_shares": 0, "new_shares": 100, "new_locked_today": 100,
                "cost_old": 393.5876, "cost_new": 375.65, "cost_fifo": 375.65, "total_cost": 37565.0,
                "sales": [
                    {"shares": 100, "price": 447.58, "cost": 393.5876, "time": "10:43"},
                    {"shares": 100, "price": 445.22, "cost": 393.5876, "time": "14:54"},
                    {"shares": 100, "price": 440.65, "cost": 454.99, "time": "10:28"},
                ],
                "buys": [{"shares": 100, "price": 375.65, "time": "14:38"}],
                "cash": 130281.0, "realized": 9128.48,
                "stop_plan": {"warn": 370.0, "hard": 365.0},
            },
        }
        txt = "\n".join(actual_lines(375.83, acct))
        self.assertIn("375.65", txt)
        self.assertIn("当前总持仓 | **100 股**", txt)
        self.assertIn("0 股 / 100 股", txt)
        self.assertIn("130,281", txt)
        self.assertIn("370.00", txt)
        self.assertIn("365.00", txt)
        self.assertIn("不再用于新仓", txt)

    def test_close_flash_t1_unlocks_next_day(self):
        """12/30 买入的新仓在 12/31 应解锁；close_flash 不能沿用昨日锁定数。"""
        import close_flash_300308 as cf
        act = {"updated_at": "2026-12-30T13:25:00+08:00", "shares": 200, "new_locked_today": 100}
        self.assertEqual(cf.sellable_for_date(act, "2026-12-30"), (100, 100))
        self.assertEqual(cf.sellable_for_date(act, "2026-12-31"), (200, 0))
        self.assertEqual(cf.sellable_for_date(act, "2027-01-01"), (200, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
