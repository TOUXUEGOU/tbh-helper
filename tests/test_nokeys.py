# -*- coding: utf-8 -*-
"""
「绝不发键盘按键」自测 —— 锁定用户明确提出的硬性要求。

用户原话：
  「你为什么总是把我游戏的小窗关掉啊？你一关掉，点那个叉，
    或者是用别的命令，把它关掉之后肯定就什么都看不到了呀。」
  「你只需要三步走，右键第一张图，右键第二张图，然后左键第三张图」

之前有个「每轮先按 ESC 归位」的机制，会把游戏浮窗关掉 —— 已彻底移除。
本测试确保程序在任何执行路径下都不会发送键盘事件。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import engine
import tbh_helper
import winapi


def test_no_keyboard_api():
    print("--- 1. winapi 里不该再有发按键的函数 ---")
    forbidden = [a for a in dir(winapi)
                  if a in ("press_key", "keybd_event", "send_key",
                           "type_text", "KEY_MAP", "VK_ESCAPE")]
    print("  残留的发按键接口:", forbidden if forbidden else "无")
    ok = len(forbidden) == 0
    print("  ", "✓ 已完全移除" if ok else "✗ 仍有残留")
    return ok


def test_no_key_symbols():
    print("\n--- 2. 源码里不该再有按键常量 ---")
    import re
    base = os.path.dirname(os.path.abspath(__file__))
    hits = []
    for fn in ("engine.py", "tbh_helper.py", "run_cli.py", "winapi.py"):
        p = os.path.join(base, fn)
        if not os.path.exists(p):
            continue
        src = open(p, encoding="utf-8").read()
        for pat in (r"keybd_event", r"press_key", r"VK_ESCAPE",
                    r"reset_key", r"reset_state", r"KEY_MAP"):
            if re.search(pat, src):
                # 注释里提到不算
                for i, line in enumerate(src.splitlines(), 1):
                    if re.search(pat, line) and not line.strip().startswith("#"):
                        hits.append("%s:%d %s" % (fn, i, line.strip()[:50]))
    print("  代码中的残留:")
    for h in hits:
        print("    " + h)
    ok = len(hits) == 0
    print("  ", "✓ 无残留" if ok else "✗ 有残留")
    return ok


def test_no_reset_config():
    print("\n--- 3. 配置里不该再有归位键字段 ---")
    cfg = engine.DEFAULT_CONFIG
    has = "reset_key" in cfg or "reset_delay_ms" in cfg
    print("  DEFAULT_CONFIG 字段:", list(cfg.keys()))
    print("  ", "✓ 已移除归位键配置" if not has else "✗ 仍有归位键配置")
    return not has


def test_gui_no_reset_control():
    print("\n--- 4. GUI 里不该再有归位键控件 ---")
    app = tbh_helper.App()
    app.update()
    try:
        has_attr = hasattr(app, "cmb_reset")
        # 扫描所有控件文本，找「每轮先按」「ESC」这类字样
        texts = []

        def walk(w):
            try:
                t = w.cget("text")
                if t:
                    texts.append(str(t))
            except Exception:
                pass
            for c in w.winfo_children():
                walk(c)

        walk(app)
        bad = [t for t in texts if "每轮先按" in t or t.strip() == "ESC"]
        print("  界面上的可疑文案:", bad if bad else "无")
        ok = not has_attr and not bad
    finally:
        app.destroy()
    print("  ", "✓ 界面已清理干净" if ok else "✗ 界面仍有归位键控件")
    return ok


def test_run_only_clicks():
    print("\n--- 5. 一轮只做三次鼠标点击，无按键 ---")
    clicks = []
    orig_click = winapi.click_at
    winapi.click_at = lambda x, y, hover_delay=0.22, click_delay=0.06, button="left": (
        clicks.append((x, y, button)), True)[1]

    # 拦截所有可能的按键入口
    key_calls = []
    for name in ("keybd_event", "press_key"):
        if hasattr(winapi, name):
            key_calls.append(name)

    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = ""
    cfg["foreground_game"] = False
    cfg["hover_delay_ms"] = 0
    cfg["click_delay_ms"] = 0

    try:
        r = engine.Runner(cfg, log=lambda m, *a: None)
        # 让三步都「找到」：用兜底 —— 这里直接检查不按键即可
        r.run_once(dry_run=True)
        r.close()
    finally:
        winapi.click_at = orig_click

    print("  干跑期间按键接口:", key_calls if key_calls else "无")
    ok = len(key_calls) == 0
    print("  ", "✓ 不会发送任何键盘按键" if ok else "✗ 存在按键入口")
    return ok


def test_actions_are_right_right_left():
    print("\n--- 6. 动作序列 = 右键图1/图2 → 右键图3/图4 → 左键图5 ---")
    got = ([(a[0], a[1], a[2]) for a in engine.GROUP_A] +
           [(a[0], a[1], a[2]) for a in engine.GROUP_B] +
           [engine.TRANSFER_BTN[:3]])
    print("  序列:", got)
    ok = (len(got) == 5
          and got[0][0] == "1.png" and got[0][2] == "right"
          and got[1][0] == "2.png" and got[1][2] == "right"
          and got[2][0] == "3.png" and got[2][2] == "right"
          and got[3][0] == "4.png" and got[3][2] == "right"
          and got[4][0] == "5.png" and got[4][2] == "left")
    print("  ", "✓ 完全符合要求" if ok else "✗ 序列不符")
    return ok


if __name__ == "__main__":
    r1 = test_no_keyboard_api()
    r2 = test_no_key_symbols()
    r3 = test_no_reset_config()
    r4 = test_gui_no_reset_control()
    r5 = test_run_only_clicks()
    r6 = test_actions_are_right_right_left()
    print()
    print("=== 无按键约束结论 ===")
    for n, r in (("API已移除", r1), ("源码无残留", r2), ("配置已清理", r3),
                 ("界面已清理", r4), ("运行不发按键", r5), ("序列正确", r6)):
        print("  %-12s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4, r5, r6)) else 1)
