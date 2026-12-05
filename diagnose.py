# -*- coding: utf-8 -*-
"""
实时诊断：截图 + 报告每张模板的匹配情况 + 标出命中位置。

用法：
  C:\\py\\python.exe diagnose.py            # 只报告
  C:\\py\\python.exe diagnose.py --save     # 同时存 diagnose.png

排查「点了没反应」这类问题最快的工具。
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cv2
import numpy as np

import engine
import winapi
from vision import ScreenCapture, TemplateMatcher, load_template


def main():
    save = "--save" in sys.argv
    cfg = engine.load_config()

    cap = ScreenCapture()
    full = cap.grab_full()
    vx, vy, vw, vh = winapi.virtual_desk_rect()
    print("屏幕: %dx%d  偏移 (%d,%d)" % (vw, vh, vx, vy))

    game = None
    title = (cfg.get("window_title") or "").strip()
    if title:
        game = winapi.find_window_by_title(title)
    if game:
        l, t, r, b = game.rect
        margin = int(cfg.get("search_margin", 200))
        region = (max(0, l - margin), max(0, t - margin),
                  min(vw, r - l + margin * 2), min(vh, b - t + margin * 2))
        print("游戏窗口 %r rect=%s" % (game.title, game.rect))
        print("搜索区域: x %d~%d, y %d~%d"
              % (region[0], region[0] + region[2], region[1], region[1] + region[3]))
    else:
        region = None
        print("游戏窗口: 未找到，搜索整个屏幕")

    vis = full.copy()
    thr = float(cfg.get("threshold", 0.70))
    print()
    for fname, label, btn, _w, _c in (
        list(engine.GROUP_A) + list(engine.GROUP_B) + [engine.TRANSFER_BTN]
    ):
        path = engine.template_path(fname)
        if not os.path.exists(path):
            print("  %-8s 模板缺失" % fname)
            continue
        tpl = load_template(path)
        th, tw = tpl.shape[:2]
        m = TemplateMatcher(tpl, threshold=0.0)
        res = m.find_in_screen(cap, region)
        if not res:
            print("  %-8s %-10s 没找到" % (fname, label))
            continue
        score, (x, y) = res
        mark = "✓" if score >= thr else " "
        print("  %-8s %-10s %s score=%.3f at (%d,%d)"
              % (fname, label, mark, score, x, y))
        col = (0, 255, 0) if score >= thr else (0, 0, 255)
        cv2.rectangle(vis, (int(x - tw / 2), int(y - th / 2)),
                      (int(x + tw / 2), int(y + th / 2)), col, 2)
        cv2.putText(vis, "%s %.2f" % (label, score),
                    (int(x - tw / 2), int(y - th / 2) - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1)

    # 仓库面板状态
    tpl5 = load_template(engine.template_path("5.png"))
    m5 = TemplateMatcher(tpl5, threshold=0.60)
    r5 = m5.find_in_screen(cap, region)
    print()
    if r5:
        score, (cx, cy) = r5
        th, tw = tpl5.shape[:2]
        brect = (int(cx - tw / 2), int(cy - th / 2),
                 int(cx + tw / 2), int(cy + th / 2))
        panel = engine.WarehousePanel(brect, 1.0)
        cell = panel.last_cell_rect()
        if region:
            sub = full[region[1]:region[1] + region[3],
                       region[0]:region[0] + region[2]]
            local = (cell[0] - region[0], cell[1] - region[1],
                     cell[2] - region[0], cell[3] - region[1])
            sat = engine.cell_occupancy(sub, local)
        else:
            sat = engine.cell_occupancy(full, cell)
        state = "已占满" if sat >= engine.OCCUPIED_SAT_THRESHOLD else "空的"
        print("  仓库面板: 找到按钮 score=%.3f  右下角格 %s → 饱和度 %.1f%% (%s)"
              % (score, cell, sat * 100, state))
        print("  → 第 1 页%s" % ("已满，会自动翻页" if state == "已占满" else "可用，直接点按钮"))
        cv2.rectangle(vis, (cell[0], cell[1]), (cell[2], cell[3]), (0, 255, 255), 2)
    else:
        print("  仓库面板: 没找到「仓库<背包」按钮（仓库窗口可能没打开）")

    if save:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagnose.png")
        cv2.imwrite(out, vis)
        print("\n已保存: %s" % out)
    cap.close()


if __name__ == "__main__":
    main()
