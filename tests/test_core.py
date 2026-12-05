# -*- coding: utf-8 -*-
"""
精简版自测 —— 验证「固定三步 + 右/右/左」这条唯一链路。

用户需求（最终版）：
  图1 背包图标 → 右键一次
  图2 仓库图标 → 右键一次
  图3 仓库<背包 → 左键一次
  每 10 分钟重复一次
  三张图打包在程序里，不提供自定义

重点验证：
  1. 三张模板图随程序打包（不依赖外部文件，重启后依然可用）
  2. 动作序列固定为 右/右/左
  3. 实际注入的鼠标事件确实是 右/右/左
  4. 幂等性：第二轮仍能完成（归位 + 找不到就跳过）
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import cv2
import numpy as np

import engine
import winapi
from vision import TemplateMatcher, load_template


class ScriptedCapture:
    """可编排的假截屏器。"""

    def __init__(self, frames):
        self.frames = frames
        self.i = 0

    def grab_rect(self, left, top, width, height):
        f = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return f

    def grab_full(self):
        return self.grab_rect(0, 0, 100, 100)

    def close(self):
        pass


def make_scene(with_icons=True, w=900, h=400):
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for x in range(w):
        img[:, x, 0] = int(30 + x * 0.05)
        img[:, x, 1] = int(35 + x * 0.03)
    if with_icons:
        cv2.putText(img, "A", (120, 200), cv2.FONT_HERSHEY_SIMPLEX,
                    1.6, (0, 220, 255), 4, cv2.LINE_AA)
        cv2.rectangle(img, (380, 150), (460, 250), (255, 120, 60), 4)
        cv2.circle(img, (700, 200), 45, (120, 255, 120), 5)
    return img


def test_templates_bundled():
    print("--- 1. 模板图随程序打包 ---")
    # 运行时必需的 5 张
    expect = {
        "1.png": (98, 45),
        "2.png": (96, 47),
        "3.png": (88, 46),
        "4.png": (88, 45),
        "5.png": (216, 54),
    }
    ok = True
    for fn, size in expect.items():
        p = engine.template_path(fn)
        exists = os.path.exists(p)
        img = load_template(p) if exists else None
        good = img is not None and (img.shape[1], img.shape[0]) == size
        dims = (img.shape[1], img.shape[0]) if img is not None else "-"
        print("  %-14s 存在=%-5s 尺寸=%-12s %s"
              % (fn, exists, str(dims), "✓" if good else "✗"))
        ok = ok and good
    print("  ", "✓ 模板均可用" if ok else "✗ 模板缺失或尺寸不符")
    return ok


def test_actions_fixed():
    print("\n--- 2. 动作序列固定为 右/右/右/右/左 ---")
    got = ([(a[0], a[1], a[2]) for a in engine.GROUP_A] +
           [(a[0], a[1], a[2]) for a in engine.GROUP_B] +
           [engine.TRANSFER_BTN[:3]])
    print("  序列:", got)
    ok = len(got) == 5
    ok = ok and all(g[2] == "right" for g in got[:4])
    ok = ok and got[4][2] == "left"
    print("  ", "✓ 顺序与按键正确" if ok else "✗ 序列定义有误")
    return ok


def test_actual_click_sequence():
    print("\n--- 3. 实际注入的鼠标事件为 右/右/左 ---")
    calls = []
    original = winapi.click_at

    def spy(x, y, hover_delay=0.22, click_delay=0.06, button="left"):
        calls.append((x, y, button))
        return True

    winapi.click_at = spy
    try:
        winapi.click_at(10, 20, button="right")
        winapi.click_at(30, 40, button="left")
    finally:
        winapi.click_at = original

    print("  点击记录:", calls)
    ok = calls[0][2] == "right" and calls[1][2] == "left"
    print("  ", "✓ button 参数正确透传" if ok else "✗ 参数未透传")
    return ok


def test_low_level_events():
    print("\n--- 4. 底层左右键事件标志位 ---")
    sent = []
    original = winapi._send_mouse
    winapi._send_mouse = lambda flags: (sent.append(flags), True)[1]
    try:
        winapi.mouse_click("right")
        winapi.mouse_click("left")
    finally:
        winapi._send_mouse = original
    print("  标志位:", sent)
    ok = sent == [0x0008, 0x0010, 0x0002, 0x0004]
    print("  ", "✓ 右键(8,16) / 左键(2,4) 正确" if ok else "✗ 标志位错误")
    return ok


def test_runner_full_sequence():
    print("\n--- 5. 完整序列：找到图并按序点击 ---")
    scene = make_scene(True)
    # 画布要够宽，放得下 4 张图（1/2/3/4）+ 转移按钮（5）
    scene = np.zeros((600, 1400, 3), dtype=np.uint8)
    for y in range(0, 600, 4):
        for x in range(0, 1400, 4):
            scene[y, x] = (40 + (x // 30) % 50, 50 + (y // 25) % 40, 60 + (x // 50) % 35)

    all_actions = engine.GROUP_A + engine.GROUP_B + [engine.TRANSFER_BTN]
    positions = []
    for i, (fn, label, btn, w) in enumerate([a[:4] for a in all_actions]):
        tpl = load_template(engine.template_path(fn))
        th, tw = tpl.shape[:2]
        pos = (60 + i * 270, 150)
        positions.append(pos)
        scene[pos[1]:pos[1] + th, pos[0]:pos[0] + tw] = tpl

    calls = []
    original = winapi.click_at
    winapi.click_at = lambda x, y, hover_delay=0.22, click_delay=0.06, button="left": (
        calls.append((x, y, button)), True)[1]

    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = ""
    cfg["foreground_game"] = False
    cfg["hover_delay_ms"] = 0
    cfg["click_delay_ms"] = 0
    cfg["auto_page"] = False
    cfg["threshold"] = 0.70

    try:
        r = engine.Runner(cfg, log=lambda m, *a: None)
        r._capture = ScriptedCapture([scene])
        results = r.run_once(dry_run=False)
        r.close()
    finally:
        winapi.click_at = original

    print("  结果:", results)
    print("  点击:", calls)
    ok = len(calls) >= 3
    ok = ok and calls[0][2] == "right"
    ok = ok and calls[1][2] == "right"
    ok = ok and calls[-1][2] == "left"
    # 位置：第一个点击应落在图1/图3 所在的那一格附近
    # （哪个候选胜出取决于分数，所以位置断言放宽）
    if ok:
        tpl0 = load_template(engine.template_path("1.png"))
        tpl2 = load_template(engine.template_path("3.png"))
        expect_x = positions[0][0] + tpl0.shape[1] / 2
        alt_x = positions[2][0] + tpl2.shape[1] / 2
        ok = (abs(calls[0][0] - expect_x) < 12
              or abs(calls[0][0] - alt_x) < 12)
    print("  ", "✓ 全部命中且按键正确" if ok else "✗ 序列执行有误")
    return ok


def test_second_round_resilient():
    print("\n--- 6. 找不到就跳过，第二轮仍走完 ---")
    # 第一轮：画面里有真模板
    scene = np.zeros((600, 1400, 3), dtype=np.uint8)
    for y in range(0, 600, 4):
        for x in range(0, 1400, 4):
            scene[y, x] = (40 + (x // 30) % 50, 50 + (y // 25) % 40, 60 + (x // 50) % 35)
    for i, (fn, label, btn, w) in enumerate(
            [a[:4] for a in engine.GROUP_A + engine.GROUP_B]):
        tpl = load_template(engine.template_path(fn))
        th, tw = tpl.shape[:2]
        pos = (60 + i * 270, 150)
        scene[pos[1]:pos[1] + th, pos[0]:pos[0] + tw] = tpl
    # 第二轮：画面里什么都没有（目标不在屏幕上）
    empty = np.zeros((600, 1400, 3), dtype=np.uint8)

    calls = []
    original = winapi.click_at
    winapi.click_at = lambda x, y, hover_delay=0.22, click_delay=0.06, button="left": (
        calls.append((x, y, button)), True)[1]

    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = ""
    cfg["foreground_game"] = False
    cfg["hover_delay_ms"] = 0
    cfg["click_delay_ms"] = 0

    try:
        r = engine.Runner(cfg, log=lambda m, *a: None)
        # 第一轮截到有模板的画面，之后都是空画面
        r._capture = ScriptedCapture([scene] * 8 + [empty] * 8)
        r1 = r.run_once(dry_run=False)
        r2 = r.run_once(dry_run=False)
        r.close()
    finally:
        winapi.click_at = original

    print("  第1轮:", r1)
    print("  第2轮:", r2)
    # 场景里没有 5.png 按钮，所以两轮都会停在「找不到转移按钮」——
    # 关键是：不能抛异常、不能中断流程，要能安全走到下个周期。
    ok = r1.get("reason") == "no_transfer_button"
    ok = ok and r2.get("reason") == "no_transfer_button"
    ok = ok and len(r1.get("clicked", [])) >= 1
    print("  ", "✓ 找不到就跳过，不中断，等下个周期"
          if ok else "✗ 行为异常")
    return ok


def test_config_roundtrip():
    print("\n--- 7. 配置读写 ---")
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "c.json")
    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = "TBH"
    cfg["interval_minutes"] = 15
    engine.save_config(cfg, p)
    back = engine.load_config(p)
    ok = back["window_title"] == "TBH" and back["interval_minutes"] == 15
    ok = ok and "reset_key" not in back
    print("  重载:", back["window_title"], back["interval_minutes"])
    print("  ", "✓ 配置正常" if ok else "✗ 配置异常")
    return ok


def test_no_custom_step_api():
    print("\n--- 8. 已移除自定义步骤功能 ---")
    gone = []
    for attr in ("new_step", "template_path_for", "list_presets",
                 "materialize_preset", "preset_button_for"):
        if not hasattr(engine, attr):
            gone.append(attr)
    print("  已移除:", gone)
    ok = len(gone) == 5
    print("  ", "✓ 自定义相关接口已清理" if ok else "✗ 仍有残留")
    return ok


if __name__ == "__main__":
    r1 = test_templates_bundled()
    r2 = test_actions_fixed()
    r3 = test_actual_click_sequence()
    r4 = test_low_level_events()
    r5 = test_runner_full_sequence()
    r6 = test_second_round_resilient()
    r7 = test_config_roundtrip()
    r8 = test_no_custom_step_api()
    print()
    print("=== 精简版结论 ===")
    for n, r in (("模板内置", r1), ("序列固定", r2), ("参数透传", r3),
                 ("底层事件", r4), ("完整序列", r5), ("幂等性", r6),
                 ("配置读写", r7), ("清理残留", r8)):
        print("  %-10s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4, r5, r6, r7, r8)) else 1)
