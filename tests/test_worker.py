# -*- coding: utf-8 -*-
"""
Worker 线程时序自测 —— 验证「开始运行」的行为符合直觉。

用户反馈：「点立即执行有反应，但是点开始运行就不行」。

根因：Worker 循环写成了「先睡满间隔 → 再执行」，
所以点开始后要干等 15 分钟才有第一次动作。

正确行为：
  点「开始运行」→ 立即执行一次 → 之后每隔 N 分钟执行一次
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import engine
import tbh_helper
import winapi


class FakeRunner:
    """记录执行时刻的假 Runner。"""

    calls = []

    def __init__(self, cfg, log=None):
        pass

    def run_once(self, dry_run=None, on_hit=None):
        FakeRunner.calls.append(time.time())
        return []

    def close(self):
        pass


def test_immediate_first_run():
    print("--- 1. 点开始后应立即执行一次 ---")
    FakeRunner.calls = []

    class FakeApp:
        def __init__(self):
            self.cfg = engine.load_config()
            self.cfg["interval_minutes"] = 15
            self._stop = __import__("threading").Event()
            self._next_run = 0.0

    app = FakeApp()
    original = tbh_helper.Runner
    tbh_helper.Runner = FakeRunner
    try:
        w = tbh_helper.Worker(app)
        w.start()
        time.sleep(2.0)          # 只等 2 秒
        n_after_2s = len(FakeRunner.calls)
        app._stop.set()
        w.join(timeout=3)
    finally:
        tbh_helper.Runner = original

    print("  启动 2 秒内执行次数:", n_after_2s)
    ok = n_after_2s >= 1
    print("  ", "✓ 立即执行了" if ok else "✗ 没有立即执行（要干等一个间隔）")
    return ok


def test_periodic_after_first():
    print("\n--- 2. 运行中改间隔能生效 ---")
    FakeRunner.calls = []

    class FakeApp:
        def __init__(self):
            self.cfg = engine.load_config()
            self.cfg["interval_minutes"] = 15
            self._stop = __import__("threading").Event()
            self._next_run = 0.0

    app = FakeApp()
    original = tbh_helper.Runner
    tbh_helper.Runner = FakeRunner
    try:
        w = tbh_helper.Worker(app)
        w.start()
        time.sleep(2.0)
        first_count = len(FakeRunner.calls)
        before = app._next_run - time.time()

        # 改成 1 分钟，倒计时应该跟着变短
        app.cfg["interval_minutes"] = 1
        time.sleep(3.0)
        after = app._next_run - time.time()

        app._stop.set()
        w.join(timeout=3)
    finally:
        tbh_helper.Runner = original

    print("  启动 2 秒内执行次数:", first_count, "(应为 1)")
    print("  改间隔前倒计时: %.0f 秒" % before)
    print("  改间隔后倒计时: %.0f 秒" % after)
    ok = first_count == 1 and after < before - 5
    print("  ", "✓ 改间隔立即生效" if ok else "✗ 间隔改动未生效")
    return ok


def test_stop_is_responsive():
    print("\n--- 3. 停止响应要及时 ---")
    FakeRunner.calls = []

    class FakeApp:
        def __init__(self):
            self.cfg = engine.load_config()
            self.cfg["interval_minutes"] = 60
            self._stop = __import__("threading").Event()
            self._next_run = 0.0

    app = FakeApp()
    original = tbh_helper.Runner
    tbh_helper.Runner = FakeRunner
    try:
        w = tbh_header.Worker(app) if False else tbh_helper.Worker(app)
        w.start()
        time.sleep(1.5)
        t0 = time.time()
        app._stop.set()
        w.join(timeout=3)
        elapsed = time.time() - t0
    finally:
        tbh_helper.Runner = original

    print("  停止耗时: %.2f 秒" % elapsed)
    ok = not w.is_alive() and elapsed < 2.0
    print("  ", "✓ 2 秒内停止" if ok else "✗ 停止迟缓")
    return ok


def test_next_run_display():
    print("\n--- 4. 倒计时显示 ---")
    app = tbh_helper.App()
    app.update()
    try:
        app.var_title.set("TaskBarHero")
        app._toggle_run()
        app.update()
        time.sleep(0.8)
        app.update()
        status = app.var_status.get()
        print("  状态栏:", status)
        ok = "运行中" in status
        app._toggle_run()
        app.update()
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    finally:
        app._stop.set()
        time.sleep(0.3)
        app.destroy()
    print("  ", "✓ 显示运行状态" if ok else "✗ 状态显示异常")
    return ok


if __name__ == "__main__":
    r1 = test_immediate_first_run()
    r2 = test_periodic_after_first()
    r3 = test_stop_is_responsive()
    r4 = test_next_run_display()
    print()
    print("=== Worker 时序结论 ===")
    for n, r in (("立即首执行", r1), ("按间隔重复", r2),
                 ("停止响应", r3), ("倒计时显示", r4)):
        print("  %-12s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4)) else 1)
