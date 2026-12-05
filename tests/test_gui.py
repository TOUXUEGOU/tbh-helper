# -*- coding: utf-8 -*-
"""
GUI 交互自测 —— 模拟真实用户点击，定位「点了没反应」的问题。

对应用户反馈：「点击立即执行和试运行什么的都不行」。

关键检查点：
  1. GUI 能否正常启动（模拟 --windowed 无控制台环境）
  2. 点「立即执行一次」按钮，回调是否真的执行
  3. 点「试运行」勾选框，变量是否同步
  4. 点「开始运行」按钮，线程是否启动
  5. 窗口标题下拉是否正确回填到 cfg
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import tkinter as tk

import engine
import tbh_helper


def test_no_stdout_env():
    print("--- 1. 模拟 --windowed 无控制台环境 ---")
    old = sys.stdout
    try:
        sys.stdout = None          # PyInstaller windowed 模式就是这样
        line = engine.log_line("模拟无控制台下的日志写入")
        print("  log_line 在 sys.stdout=None 时返回:", repr(line))
        ok = line is not None and line.startswith("[")
    except Exception as e:
        print("  ✗ log_line 抛异常:", type(e).__name__, e)
        ok = False
    finally:
        sys.stdout = old
    print("  ", "✓ 未抛异常" if ok else "✗ 会中断调用方")
    return ok


def test_gui_starts():
    print("\n--- 2. GUI 能否启动 ---")
    try:
        app = tbh_helper.App()
        app.update()
        app.update_idletasks()
        time.sleep(0.5)
        app.update()
        print("  窗口标题:", app.title())
        print("  状态栏:", app.var_status.get())
        ok = app.winfo_exists() and app.var_status.get() == "就绪"
        app.destroy()
    except Exception as e:
        import traceback
        print("  ✗ 启动失败:\n", traceback.format_exc())
        return False
    print("  ", "✓ 正常启动" if ok else "✗ 启动异常")
    return ok


def test_click_run_once():
    print("\n--- 3. 点「立即执行一次」---")
    app = tbh_helper.App()
    app.update()

    # 记录是否真的执行了
    called = {"n": 0}
    orig = tbh_helper.Runner.run_once

    def spy(self, dry_run=None, on_hit=None):
        called["n"] += 1
        return []

    tbh_helper.Runner.run_once = spy
    try:
        app._run_once()
        app.update()
        # 等线程跑完
        for _ in range(40):
            app.update()
            time.sleep(0.05)
            if called["n"] > 0:
                break
        print("  run_once 被调用次数:", called["n"])
        print("  状态栏:", app.var_status.get())
        ok = called["n"] == 1
    except Exception as e:
        import traceback
        print("  ✗ 点击回调抛异常:\n", traceback.format_exc())
        ok = False
    finally:
        tbh_helper.Runner.run_once = orig
        app.destroy()
    print("  ", "✓ 按钮回调正常执行" if ok else "✗ 按钮无响应")
    return ok


def test_dry_run_checkbox():
    print("\n--- 4. 勾选「试运行」---")
    app = tbh_helper.App()
    app.update()
    try:
        app.var_dry.set(True)
        app._collect()
        print("  cfg['dry_run'] =", app.cfg.get("dry_run"))
        ok = app.cfg.get("dry_run") is True
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    app.destroy()
    print("  ", "✓ 变量同步正常" if ok else "✗ 勾选无效")
    return ok


def test_start_button():
    print("\n--- 5. 点「开始运行」---")
    app = tbh_helper.App()
    app.update()
    try:
        app.var_title.set("TaskBarHero")
        app.var_interval.set("10")
        app._toggle_run()
        app.update()
        alive = bool(app.worker and app.worker.is_alive())
        print("  worker 线程存活:", alive)
        print("  按钮文字:", app.btn_start.cget("text"))
        ok = alive and app.btn_start.cget("text") == "■ 停止运行"
        # 停掉
        app._toggle_run()
        app.update()
        print("  停止后按钮文字:", app.btn_start.cget("text"))
        ok = ok and app.btn_start.cget("text") == "▶ 开始运行"
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    finally:
        app._stop.set()
        time.sleep(0.3)
        app.destroy()
    print("  ", "✓ 启动/停止正常" if ok else "✗ 启动失败")
    return ok


def test_window_combo_parse():
    print("\n--- 6. 窗口下拉回填 ---")
    app = tbh_helper.App()
    app.update()
    try:
        # 模拟下拉里的值带 "  [宽x高]" 后缀
        app.var_title.set("TaskBarHero  [1920x1080]")
        app._collect()
        print("  cfg['window_title'] =", repr(app.cfg.get("window_title")))
        ok = app.cfg.get("window_title") == "TaskBarHero"
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    app.destroy()
    print("  ", "✓ 后缀已剥离" if ok else "✗ 解析错误")
    return ok


def test_log_display():
    print("\n--- 7. 日志面板显示 ---")
    app = tbh_helper.App()
    app.update()
    try:
        app._log_pos = 0
        app._tick()
        app.update()
        content = app.txt_log.get("1.0", "end")
        print("  日志区字符数:", len(content))
        ok = len(content) > 0
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    app.destroy()
    print("  ", "✓ 日志可读" if ok else "✗ 日志读取失败")
    return ok


if __name__ == "__main__":
    r1 = test_no_stdout_env()
    r2 = test_gui_starts()
    r3 = test_click_run_once()
    r4 = test_dry_run_checkbox()
    r5 = test_start_button()
    r6 = test_window_combo_parse()
    r7 = test_log_display()
    print()
    print("=== GUI 交互结论 ===")
    for n, r in (("无控制台环境", r1), ("启动", r2), ("立即执行", r3),
                 ("试运行勾选", r4), ("开始运行", r5),
                 ("窗口解析", r6), ("日志显示", r7)):
        print("  %-12s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4, r5, r6, r7)) else 1)
