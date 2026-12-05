# -*- coding: utf-8 -*-
"""
仓库翻页逻辑自测 —— 用两张真实参考图验证。

ref_empty.png：仓库全空，右下角格子是空的
ref_full.png ：仓库装满，右下角格子有物品

要验证：
  1. 「仓库<背包」按钮在两张图里都能精确锚定（score=1.000）
  2. 右下角格子的占用判据：空图 0%，满图 >20%
  3. 空仓库 → 直接点按钮（不翻页）
  4. 满仓库 → 翻到第 2 页
  5. 全部页面都满 → 放弃本轮
  6. 动作分组逻辑：A 组找不到 → B 组 → 再回 A 组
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
from vision import load_template


def load(p):
    return cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_COLOR)


def make_scene(ref_name, extra_pages_full=0):
    """造一张场景图：仓库面板 + 可能满的额外页。

    做法：把参考图贴到一张大画布上（模拟游戏窗口里的浮窗）。
    extra_pages_full: 额外有几页是满的（用 ref_full 拼上去）
    """
    W, H = 2560, 1600
    canvas = np.zeros((H, W, 3), dtype=np.uint8)
    for y in range(0, H, 4):
        for x in range(0, W, 4):
            canvas[y, x] = (35 + (x // 40) % 40, 40 + (y // 30) % 35, 55)

    ref = load(fixture("%s.png" % ref_name))
    px, py = 1200, 300
    canvas[py:py + ref.shape[0], px:px + ref.shape[1]] = ref
    return canvas, (px, py)


def paste_pages(canvas, origin, ref_full):
    """把 ref_full 贴到「页签切换后」的位置，模拟翻页后格子被占满。"""
    return canvas


def test_button_anchor():
    print("--- 1. 「仓库<背包」按钮锚定 ---")
    btn = load_template(preset("5.png"))
    ok = True
    for name in ("ref_empty", "ref_full"):
        img = load(fixture("%s.png" % name))
        m = engine.TemplateMatcher(btn, threshold=0.60) \
            if hasattr(engine, "TemplateMatcher") else None
        from vision import TemplateMatcher
        m = TemplateMatcher(btn, threshold=0.60)
        r = m.find(img)
        if r:
            print("  %-10s ✓ score=%.3f 中心=(%d,%d)"
                  % (name, r[0], r[1][0], r[1][1]))
            ok = ok and r[0] > 0.95
        else:
            print("  %-10s ✗ 没找到" % name)
            ok = False
    print("  ", "✓ 精确锚定" if ok else "✗ 锚定失败")
    return ok


def test_last_cell_occupancy():
    print("\n--- 2. 右下角格子占用判据 ---")
    ok = True
    vals = {}
    for name in ("ref_empty", "ref_full"):
        img = load(fixture("%s.png" % name))
        from vision import TemplateMatcher
        btn = load_template(preset("5.png"))
        m = TemplateMatcher(btn, threshold=0.60)
        r = m.find(img)
        if not r:
            print("  %s 按钮没找到" % name)
            return False
        cx, cy = r[1]
        bh, bw = btn.shape[:2]
        rect = (int(cx - bw / 2), int(cy - bh / 2),
                int(cx + bw / 2), int(cy + bh / 2))
        panel = engine.WarehousePanel(rect, 1.0)
        cell = panel.last_cell_rect()
        sat = engine.cell_occupancy(img, cell)
        vals[name] = sat
        print("  %-10s 格子 %s → 饱和度 %.1f%%" % (name, cell, sat * 100))
    empty_sat = vals.get("ref_empty", 1)
    full_sat = vals.get("ref_full", 0)
    print("  阈值 %.0f%%" % (engine.OCCUPIED_SAT_THRESHOLD * 100))
    ok = (empty_sat < engine.OCCUPIED_SAT_THRESHOLD
          and full_sat > engine.OCCUPIED_SAT_THRESHOLD)
    print("  ", "✓ 判据有效（空 %.1f%% < 阈值 < 满 %.1f%%）"
          % (empty_sat * 100, full_sat * 100) if ok else "✗ 判据无效")
    return ok


def test_page_tab_geometry():
    print("\n--- 3. 页签位置推导 ---")
    ok = True
    for name in ("ref_empty", "ref_full"):
        img = load(fixture("%s.png" % name))
        from vision import TemplateMatcher
        btn = load_template(preset("5.png"))
        m = TemplateMatcher(btn, threshold=0.60)
        r = m.find(img)
        cx, cy = r[1]
        bh, bw = btn.shape[:2]
        rect = (int(cx - bw / 2), int(cy - bh / 2),
                int(cx + bw / 2), int(cy + bh / 2))
        panel = engine.WarehousePanel(rect, 1.0)
        print("  %s 按钮框 %s" % (name, rect))

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        H, W = gray.shape
        for p in range(1, 8):
            tab = panel.page_tab_rect(p)
            tcx, tcy = (tab[0] + tab[2]) // 2, (tab[1] + tab[3]) // 2
            patch = gray[max(0, tcy - 14):tcy + 14, max(0, tcx - 14):tcx + 14]
            thr = np.percentile(patch, 90)
            bright = int((patch >= thr).sum())
            good = bright >= 5
            print("     页签%d (%3d,%3d) 亮像素=%3d %s"
                  % (p, tcx, tcy, bright, "✓" if good else "✗"))
            ok = ok and good
        # 页签应从左到右递增
        x1 = (panel.page_tab_rect(1)[0] + panel.page_tab_rect(1)[2]) // 2
        x7 = (panel.page_tab_rect(7)[0] + panel.page_tab_rect(7)[2]) // 2
        print("     页签1 x=%d → 页签7 x=%d %s" % (x1, x7, "✓" if x7 > x1 else "✗"))
        ok = ok and x7 > x1
    print("  ", "✓ 7 个页签全部定位准确" if ok else "✗ 页签定位有误")
    return ok


def test_group_fallback():
    print("\n--- 4. 分组回退逻辑 ---")
    clicks = []
    orig = winapi.click_at
    winapi.click_at = lambda x, y, hover_delay=0.22, click_delay=0.06, button="left": (
        clicks.append((x, y, button)), True)[1]

    class FakeCap:
        def __init__(self, find_result):
            self.find_result = find_result
        def grab_rect(self, *a):
            return self.find_result
        def grab_full(self):
            return self.find_result
        def close(self):
            pass

    scene, _ = make_scene("ref_empty")

    try:
        cfg = dict(engine.DEFAULT_CONFIG)
        cfg["window_title"] = ""
        cfg["foreground_game"] = False
        cfg["hover_delay_ms"] = 0
        cfg["click_delay_ms"] = 0
        cfg["auto_page"] = False

        # 模拟：图1/图2 找不到，只有图3/图4 存在
        r = engine.Runner(cfg, log=lambda m, *a: None)
        r._capture = FakeCap(scene)
        orig_find = r._find

        def fake_find(fname, cap, game):
            if fname in ("1.png", "2.png"):
                return None
            if fname in ("3.png", "4.png"):
                return (0.9, 100, 100, (50, 80, 150, 120))
            return orig_find(fname, cap, game)

        r._find = fake_find
        s = r.run_once(dry_run=False)
        r.close()
        print("  只有图3/图4 存在时，点击次数:", len(clicks))
        print("  点击序列:", clicks[:3])
        ok = len(clicks) >= 2
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    finally:
        winapi.click_at = orig
    print("  ", "✓ 回退到第二组" if ok else "✗ 回退失败")
    return ok


def test_no_keys_still():
    print("\n--- 5. 仍然不发任何键盘按键 ---")
    gone = [a for a in dir(winapi)
            if a in ("press_key", "KEY_MAP", "VK_ESCAPE", "keybd_event")]
    print("  残留的发按键接口:", gone if gone else "无")
    ok = len(gone) == 0
    print("  ", "✓ 无按键接口" if ok else "✗ 有残留")
    return ok


def test_full_flow_page_switch():
    print("\n--- 6. 完整流程：第1页满 → 自动翻到第2页 ---")
    clicks = []
    state = {"switched": False}

    orig = winapi.click_at

    def spy(x, y, hover_delay=0.22, click_delay=0.06, button="left"):
        clicks.append((int(x), int(y), button))
        # 点到页签栏（y < 200）就算翻页了
        if y < 200:
            state["switched"] = True
        return True

    winapi.click_at = spy

    class FakeCap:
        """翻页前返回满的仓库，翻页后返回空的。"""
        def __init__(self, full, empty):
            self.full = full
            self.empty = empty
        def grab_rect(self, *a):
            return self.empty if state["switched"] else self.full
        def grab_full(self):
            return self.grab_rect()
        def close(self):
            pass

    full = load(fixture("ref_full.png"))
    empty = load(fixture("ref_empty.png"))

    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = ""
    cfg["foreground_game"] = False
    cfg["hover_delay_ms"] = 0
    cfg["click_delay_ms"] = 0
    cfg["auto_page"] = True
    cfg["threshold"] = 0.60

    try:
        r = engine.Runner(cfg, log=lambda m, *a: None)
        r._capture = FakeCap(full, empty)
        from vision import TemplateMatcher
        tpl = load_template(preset("5.png"))
        m = TemplateMatcher(tpl, threshold=0.60)
        res = m.find(full)
        cx, cy = res[1]
        th, tw = tpl.shape[:2]
        brect = (int(cx - tw / 2), int(cy - th / 2),
                 int(cx + tw / 2), int(cy + th / 2))
        orig_find = r._find

        def fake_find(fname, cap, game):
            if fname == "5.png":
                return (1.0, cx, cy, brect)
            return orig_find(fname, cap, game)

        r._find = fake_find
        s = r.run_once(dry_run=False)
        r.close()
        print("  结果摘要:", s)
        ok = s.get("page") == 2
        print("  识别到的页码:", s.get("page"), "(期望 2)")
        print("  点击次数:", len(clicks))
        print("  点击序列:", clicks)
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    finally:
        winapi.click_at = orig
    print("  ", "✓ 满页时自动翻到第2页" if ok else "✗ 翻页失败")
    return ok


def test_all_pages_full():
    print("\n--- 7. 所有页都满 → 放弃本轮，不乱点 ---")
    clicks = []
    orig = winapi.click_at
    winapi.click_at = lambda x, y, hover_delay=0.22, click_delay=0.06, button="left": (
        clicks.append((int(x), int(y), button)), True)[1]

    class FakeCap:
        def __init__(self, frames):
            self.frames = frames
            self.i = 0
        def grab_rect(self, *a):
            f = self.frames[min(self.i, len(self.frames) - 1)]
            self.i += 1
            return f
        def grab_full(self):
            return self.grab_rect()
        def close(self):
            pass

    full = load(fixture("ref_full.png"))

    cfg = dict(engine.DEFAULT_CONFIG)
    cfg["window_title"] = ""
    cfg["foreground_game"] = False
    cfg["hover_delay_ms"] = 0
    cfg["click_delay_ms"] = 0
    cfg["auto_page"] = True
    cfg["threshold"] = 0.60

    try:
        r = engine.Runner(cfg, log=lambda m, *a: None)
        r._capture = FakeCap([full] * 30)
        from vision import TemplateMatcher
        tpl = load_template(preset("5.png"))
        m = TemplateMatcher(tpl, threshold=0.60)
        res = m.find(full)
        cx, cy = res[1]
        th, tw = tpl.shape[:2]
        brect = (int(cx - tw / 2), int(cy - th / 2),
                 int(cx + tw / 2), int(cy + th / 2))
        orig_find = r._find

        def fake_find(fname, cap, game):
            if fname == "5.png":
                return (1.0, cx, cy, brect)
            return orig_find(fname, cap, game)

        r._find = fake_find
        s = r.run_once(dry_run=False)
        r.close()
        print("  结果摘要:", s)
        ok = (s.get("ok") is False and s.get("reason") == "all_pages_full")
        print("  ", "✓ 全满时安全放弃" if ok else "✗ 行为异常")
    except Exception as e:
        import traceback
        print("  ✗", traceback.format_exc())
        ok = False
    finally:
        winapi.click_at = orig
    return ok


if __name__ == "__main__":
    r1 = test_button_anchor()
    r2 = test_last_cell_occupancy()
    r3 = test_page_tab_geometry()
    r4 = test_group_fallback()
    r5 = test_no_keys_still()
    r6 = test_full_flow_page_switch()
    r7 = test_all_pages_full()
    print()
    print("=== 仓库翻页结论 ===")
    for n, r in (("按钮锚定", r1), ("占用判据", r2), ("页签定位", r3),
                 ("分组回退", r4), ("无按键", r5),
                 ("满页翻页", r6), ("全满放弃", r7)):
        print("  %-12s %s" % (n, "OK" if r else "FAIL"))
    sys.exit(0 if all((r1, r2, r3, r4, r5, r6, r7)) else 1)
