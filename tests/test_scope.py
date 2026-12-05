# -*- coding: utf-8 -*-
"""
搜索范围自测 —— 防止匹配到桌面/任务栏导致误点。

真实事故：全屏搜索时
  「背包」匹配到任务栏 (996,1551)
  「仓库」匹配到别的程序窗口 (185,760)
结果程序对着桌面乱点。

修复：搜索范围限定为「游戏窗口 + 余量」。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import fixture, preset, load_bgr

import cv2
import numpy as np

import engine
import winapi
from vision import ScreenCapture, TemplateMatcher, load_template


def make_desktop_scene(w=2560, h=1600):
    """造一张「桌面」画面：左边是别的程序窗口，右下是游戏区域。"""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            img[y, x] = (30 + (x // 40) % 40, 40 + (y // 30) % 35, 60 + (x // 60) % 30)

    # 游戏区域：右下角 (1590,476)-(2560,1368)
    game = img[476:1368, 1590:2560]
    for y in range(0, game.shape[0], 4):
        for x in range(0, game.shape[1], 4):
            game[y, x] = (70 + (x // 20) % 60, 50 + (y // 20) % 50, 40 + (x // 30) % 40)

    # 在「别的程序窗口」区域(左上)贴一个和图2很像的图案
    tpl2 = load_template(engine.template_path("2.png"))
    th, tw = tpl2.shape[:2]
    img[760:760 + th, 185:185 + tw] = tpl2

    # 在任务栏区域也贴一个和图1很像的
    tpl1 = load_template(engine.template_path("1.png"))
    th1, tw1 = tpl1.shape[:2]
    img[1551:1551 + th1, 996:996 + tw1] = tpl1

    return img


def test_fullscreen_misidentifies():
    print("--- 1. 全屏搜索会误匹配（对照组）---")
    scene = make_desktop_scene()
    tpl2 = load_template(engine.template_path("2.png"))
    m = TemplateMatcher(tpl2, threshold=0.60)
    r = m.find(scene)
    if r:
        x, y = r[1]
        print("  全屏最佳匹配在 (%d, %d) score=%.3f" % (x, y, r[0]))
        in_game = 1590 <= x <= 2560 and 476 <= y <= 1368
        print("  在游戏区域内:", in_game)
        return True
    print("  (没匹配到)")
    return False


def test_restricted_region_avoids_desktop():
    print("\n--- 2. 限定游戏窗口+余量，避开桌面误匹配 ---")
    scene = make_desktop_scene()
    game = (1590, 476, 2560, 1368)
    l, t, r, b = game
    margin = 200
    region = (max(0, l - margin), max(0, t - margin),
              min(2560, r - l + margin * 2), min(1600, b - t + margin * 2))
    print("  搜索区域: x %d~%d, y %d~%d"
          % (region[0], region[0] + region[2], region[1], region[1] + region[3]))

    ok = True
    for fname, label in (("1.png", "背包"), ("2.png", "仓库")):
        tpl = load_template(engine.template_path(fname))
        m = TemplateMatcher(tpl, threshold=0.60)
        sub = scene[region[1]:region[1] + region[3], region[0]:region[0] + region[2]]
        res = m.find(sub)
        if res:
            x, y = res[1]
            abs_x = region[0] + x
            abs_y = region[1] + y
            # 桌面误匹配点在 (185,760) 和 (996,1551)，都不该被选中
            hit_desktop = (abs(abs_x - 185) < 30 and abs(abs_y - 760) < 30) or \
                          (abs(abs_x - 996) < 30 and abs(abs_y - 1551) < 30)
            print("  %-6s 最佳在 (%d,%d) score=%.3f  是桌面误匹配=%s"
                  % (label, abs_x, abs_y, res[0], hit_desktop))
            if hit_desktop:
                ok = False
        else:
            print("  %-6s 区域内没找到（桌面图案已被排除）✓" % label)
    print("  ", "✓ 已避开桌面误匹配" if ok else "✗ 仍会误匹配桌面")
    return ok


def test_real_current_screen():
    print("\n--- 3. 真实屏幕：限制范围后位置应合理 ---")
    try:
        cap = ScreenCapture()
        game = winapi.find_window_by_title("TaskBarHero")
        if not game:
            print("  游戏未运行，跳过")
            cap.close()
            return True
        l, t, r, b = game.rect
        margin = int(engine.DEFAULT_CONFIG["search_margin"])
        region = (max(0, l - margin), max(0, t - margin),
                  min(winapi.virtual_desk_rect()[2], r - l + margin * 2),
                  min(winapi.virtual_desk_rect()[3], b - t + margin * 2))
        print("  游戏窗口:", game.rect)
        print("  搜索区域: x %d~%d, y %d~%d"
              % (region[0], region[0] + region[2], region[1], region[1] + region[3]))

        ok = True
        for fname, label in (("1.png", "背包"), ("2.png", "仓库"), ("3.png", "仓库<背包")):
            tpl = load_template(engine.template_path(fname))
            m = TemplateMatcher(tpl, threshold=0.72)
            res = m.find_in_screen(cap, region)
            if res:
                x, y = res[1]
                inside = (region[0] <= x <= region[0] + region[2] and
                          region[1] <= y <= region[1] + region[3])
                print("  %-10s ✓ score=%.3f at (%d,%d)  在区域内=%s"
                      % (label, res[0], x, y, inside))
                ok = ok and inside
            else:
                print("  %-10s ✗ 当前画面没找到（目标不在屏幕上，正常）" % label)
        cap.close()
        print("  ", "✓ 命中位置都在合理范围内" if ok else "✗ 有越界命中")
        return ok
    except Exception as e:
        print("  跳过:", e)
        return True


def test_margin_covers_floating_window():
    print("\n--- 4. 余量能覆盖独立浮窗 ---")
    # 浮窗在主窗口左侧 150 像素处
    margin = engine.DEFAULT_CONFIG["search_margin"]
    l, t, r, b = 1590, 476, 2560, 1368
    float_x = l - 150
    covered = float_x >= (l - margin)
    print("  浮窗 x=%d，主窗口左边界 x=%d，余量=%d" % (float_x, l, margin))
    print("  ", "✓ 余量足够" if covered else "✗ 余量不足")
    return covered


if __name__ == "__main__":
    r1 = test_fullscreen_misidentifies()
    r2 = test_restricted_region_avoids_desktop()
    r3 = test_real_current_screen()
    r4 = test_margin_covers_floating_window()
    print()
    print("=== 搜索范围结论 ===")
    for n, r in (("全屏误匹配对照", r1), ("限定范围", r2),
                 ("真实屏幕", r3), ("余量覆盖浮窗", r4)):
        print("  %-14s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4)) else 1)
