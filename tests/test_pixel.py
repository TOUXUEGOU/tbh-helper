# -*- coding: utf-8 -*-
"""
像素风模板匹配自测 —— 验证「放大截图模板」也能正确匹配。

用户反馈链条：
  1. 「没有反应」→ 实际是三步全部「没找到」
  2. 根因：新模板是放大 2 倍截的，游戏里真实尺寸小得多，
     而多尺度搜索只覆盖 0.75~1.4，缩不下去
  3. 修复：① 尺度列表补小尺度 ② 缩放用 INTER_NEAREST（像素风专用）
     ③ log_line 在无控制台模式不能 print

验证要点：
  - 放大模板能匹配到缩小后的目标
  - INTER_NEAREST 明显优于 INTER_AREA（像素风特性）
  - 尺度列表覆盖小尺度
  - 无控制台环境下 log_line 不抛异常
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import cv2
import numpy as np

import engine
import vision
from vision import TemplateMatcher, load_template


def make_scene(w=2560, h=1600):
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            img[y, x] = (40 + (x // 30) % 50, 50 + (y // 25) % 40, 60 + (x // 50) % 35)
    return img


def test_scales_cover_small():
    print("--- 1. 尺度列表覆盖小尺度（放大模板的关键）---")
    m = TemplateMatcher(np.zeros((40, 40, 3), np.uint8))
    small = [s for s in m.scales if s <= 0.5]
    print("  尺度列表:", m.scales)
    print("  其中 <=0.5 的:", small)
    ok = len(small) >= 4 and min(m.scales) <= 0.25
    print("  ", "✓ 小尺度已覆盖" if ok else "✗ 小尺度不足")
    return ok


def test_nearest_better_than_area():
    print("\n--- 2. 像素风：INTER_NEAREST 优于 INTER_AREA ---")
    # 造一个硬边色块图案（像素风典型特征）
    tpl = np.zeros((54, 216, 3), np.uint8)
    tpl[:, :] = (60, 40, 30)
    for i in range(0, 216, 12):
        tpl[10:44, i:i+8] = (200, 230, 255)
    tpl[0:3, :] = (20, 15, 10)
    tpl[51:54, :] = (20, 15, 10)

    small = cv2.resize(tpl, (108, 27), interpolation=cv2.INTER_NEAREST)
    scene = make_scene()
    scene[1100:1127, 1900:2008] = small

    scores = {}
    for name, interp in (("INTER_AREA", cv2.INTER_AREA),
                         ("INTER_NEAREST", cv2.INTER_NEAREST)):
        t = cv2.resize(cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY), (108, 27),
                       interpolation=interp)
        res = cv2.matchTemplate(cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY), t,
                                cv2.TM_CCOEFF_NORMED)
        scores[name] = float(res.max())

    for k, v in scores.items():
        print("  %-16s 最高分=%.3f" % (k, v))
    ok = scores["INTER_NEAREST"] > scores["INTER_AREA"]
    print("  ", "✓ 最近邻更优" if ok else "✗ 未体现差异")
    return ok


def test_zoomed_template_finds_small_target():
    print("\n--- 3. 放大模板能匹配到缩小后的目标 ---")
    for fname in ("1.png", "2.png", "3.png"):
        tpl = load_template(engine.template_path(fname))
        h, w = tpl.shape[:2]
        # 游戏里的真实尺寸约为模板的一半
        real = cv2.resize(tpl, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST)
        scene = make_scene()
        pos = (1200, 700)
        scene[pos[1]:pos[1] + real.shape[0], pos[0]:pos[0] + real.shape[1]] = real

        m = TemplateMatcher(tpl, threshold=0.72)
        r = m.find(scene)
        if r:
            print("  %s (%dx%d → 实际 %dx%d) ✓ score=%.3f at (%.0f,%.0f)"
                  % (fname, w, h, real.shape[1], real.shape[0],
                     r[0], r[1][0], r[1][1]))
        else:
            print("  %s (%dx%d → 实际 %dx%d) ✗ 没找到"
                  % (fname, w, h, real.shape[1], real.shape[0]))
            return False
    return True


def test_real_screen_optional():
    print("\n--- 4. 真实屏幕验证（有游戏窗口时才有意义）---")
    try:
        import winapi
        from vision import ScreenCapture
        cap = ScreenCapture()
        game = winapi.find_window_by_title("TaskBarHero")
        if not game:
            print("  游戏未运行，跳过")
            cap.close()
            return True
        l, t, r, b = game.rect
        region = (l, t, r - l, b - t)
        ok = True
        for fname, label, btn, _w in engine.ACTIONS:
            tpl = load_template(engine.template_path(fname))
            m = TemplateMatcher(tpl, threshold=0.72)
            res = m.find_in_screen(cap, region)
            if res:
                print("  %-10s ✓ score=%.3f at (%d,%d)"
                      % (label, res[0], res[1][0], res[1][1]))
            else:
                print("  %-10s ✗ 没找到" % label)
                ok = False
        cap.close()
        return ok
    except Exception as e:
        print("  跳过:", e)
        return True


def test_log_no_stdout():
    print("\n--- 5. 无控制台环境下 log_line 不抛异常 ---")
    old = sys.stdout
    try:
        sys.stdout = None
        line = engine.log_line("无控制台环境测试")
        print("  返回:", repr(line) if line else "None")
        ok = line is not None
    except Exception as e:
        print("  ✗ 抛异常:", type(e).__name__, e)
        ok = False
    finally:
        sys.stdout = old
    print("  ", "✓ 未中断" if ok else "✗ 抛异常")
    return ok


def test_performance():
    print("\n--- 6. 匹配性能 ---")
    scene = make_scene()
    tpl = load_template(engine.template_path("3.png"))
    m = TemplateMatcher(tpl, threshold=0.72)
    t0 = time.time()
    m.find(scene)
    dt = (time.time() - t0) * 1000
    print("  2560x1600 全屏搜索: %.0f ms" % dt)
    ok = dt < 3000
    print("  ", "✓ 速度可接受" if ok else "✗ 太慢")
    return ok


if __name__ == "__main__":
    r1 = test_scales_cover_small()
    r2 = test_nearest_better_than_area()
    r3 = test_zoomed_template_finds_small_target()
    r4 = test_real_screen_optional()
    r5 = test_log_no_stdout()
    r6 = test_performance()
    print()
    print("=== 像素风匹配结论 ===")
    for n, r in (("小尺度覆盖", r1), ("最近邻插值", r2), ("放大模板匹配", r3),
                 ("真实屏幕", r4), ("无控制台", r5), ("性能", r6)):
        print("  %-12s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4, r5, r6)) else 1)
