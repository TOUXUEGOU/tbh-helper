# -*- coding: utf-8 -*-
"""
序列执行引擎 —— TBH 背包清仓专用。

一轮完整流程
------------
  1. 右键点「图1」—— 背包/英雄图标
  2. 右键点「图2」—— 仓库图标
  （若 1、2 找不到，改点「图3」「图4」——同一元素的另一种形态；
    若 3、4 也找不到，则回头再试 1、2）
  3. 找「仓库 < 背包」按钮（5.png）——它是仓库面板的锚点
  4. 检查仓库右下角那一格：
       空着  → 直接点「仓库 < 背包」，把背包物品存进仓库
       占满  → 点页签 2，再看第 2 页的右下角；
                还满 → 点页签 3 … 最多翻到第 7 页
  5. 每 15 分钟重复

全程只用鼠标点击，不发送任何键盘按键。
"""

import json
import os
import sys
import time

import cv2

import winapi
from vision import ScreenCapture, TemplateMatcher, load_template

# 打包成 exe 后代码解压到临时目录 _MEIxxxx。
# 模板图是只读资源，跟着 exe 打包，从 _MEIPASS 读。
# 配置和日志是要长期保存的，写在 exe 所在目录。
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RES_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = BASE_DIR

CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_PATH = os.path.join(BASE_DIR, "run.log")
RES_DIR_PRESETS = os.path.join(RES_DIR, "presets")

# --------------------------------------------------------------------------
# 固定动作序列
# --------------------------------------------------------------------------
# 每个位置有多个候选模板，按顺序尝试，命中第一个就点。
#
# 图1/图3 是同一个 UI 元素的两种外观（背包图标：普通态 / 带物品态），
# 图2/图4 同理（仓库图标：普通态 / 带物品态）。
# 实测游戏当前状态下图3 的分数比图1 还高，所以必须按位置逐个回退，
# 不能整组切换 —— 整组切换会出现「图1 命中了但图2 在另一组」的错位。
#
#   (主模板, 显示名, 鼠标键, 点击后等待毫秒, [候选模板...])
GROUP_A = [
    ("1.png", "图1", "right", 800, ["1.png", "3.png"]),
    ("2.png", "图2", "right", 800, ["2.png", "4.png"]),
]
# 备用组（用户要求的「1、2 找不到就点 3、4」）：
# 上面已经按位置回退过了，这组用于「整组都试完仍失败」时的二次尝试。
GROUP_B = [
    ("3.png", "图3", "right", 800, ["3.png", "1.png"]),
    ("4.png", "图4", "right", 800, ["4.png", "2.png"]),
]
# 最后一步：仓库 < 背包 按钮
TRANSFER_BTN = ("5.png", "仓库<背包", "left", 1000, ["5.png"])

# 仓库面板的页签数量
WAREHOUSE_PAGES = 7

# 「仓库 < 背包」按钮 → 仓库面板各元素的相对位置。
#
# 全部以「按钮的实际宽度」为单位 —— 按钮是横条，宽度方向的缩放最可靠，
# 且与分辨率无关（两张参考图 609x859 / 602x854 差 1%，推算位置只差 7px）。
#
# 标定依据 presets/ref_empty.png 与 presets/ref_full.png：
#   按钮框 (296,792)-(512,846) 宽 216
#   页签1 中心 (134,130)     → dx = -0.750,  dy = -3.065
#   页签间距 70px            → 0.324
#   右下角格 (505..585, 676..746) → dx 0.968~1.338, dy -0.537~-0.213
LAST_CELL_DX = (0.968, 1.338)   # 相对按钮宽
LAST_CELL_DY = (-0.537, -0.213)  # 相对按钮宽
TAB1_DX = -0.750                # 第 1 个页签中心，相对按钮左边
TAB1_DY = -3.065                # 第 1 个页签中心，相对按钮上边
TAB_STEP = 0.324                # 页签间距

# 判定「格子被占满」的阈值：格子区域里高饱和像素的占比。
# 实测：空格子 0.0%，有物品 23%~50%，取 8% 分界。
OCCUPIED_SAT_THRESHOLD = 0.08

DEFAULT_CONFIG = {
    "window_title": "",
    "interval_minutes": 15,
    "keep_awake": True,        # 阻止系统睡眠
    "keep_display_on": True,   # 保持屏幕常亮
    "foreground_game": True,   # 点击前把游戏切到前台
    "search_scope": "screen",  # screen=游戏窗口+余量  full=整个屏幕（易误匹配）
    "search_margin": 200,       # 游戏窗口外扩的像素，覆盖独立浮窗
    "hover_delay_ms": 250,     # 移到目标后停顿（等悬停态生效）
    "click_delay_ms": 80,
    "dry_run": False,          # 试运行：只识别不点击
    "threshold": 0.72,         # 匹配阈值（0.70 会误匹配 UI 文字，实测有误报）
    "max_clicks_per_day": 0,   # 每日点击上限，0 = 不限
    "auto_page": True,         # 仓库满了自动翻页
}


def load_config(path=None):
    path = path or CONFIG_PATH
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    return cfg


def save_config(cfg, path=None):
    path = path or CONFIG_PATH
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def log_line(msg, level="INFO"):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "[%s] [%s] %s" % (ts, level, msg)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    # GUI 版用 --windowed 打包，没有控制台，sys.stdout 是 None。
    # 此时 print 会抛 AttributeError，必须包起来，否则会把调用方整个打断。
    try:
        print(line, flush=True)
    except Exception:
        pass
    return line


def template_path(filename):
    """模板图的实际路径。随 exe 打包，从 _MEIPASS 读。"""
    return os.path.join(RES_DIR_PRESETS, filename)


class WarehousePanel:
    """仓库面板的定位信息。

    以「仓库 < 背包」按钮为锚点，由此推出右下角格子的屏幕坐标。
    """

    def __init__(self, btn_rect, scale):
        self.btn_rect = btn_rect      # (x0, y0, x1, y1) 按钮在屏幕上的框
        self.scale = scale            # 按钮实际宽 / 模板宽

    def last_cell_rect(self):
        """右下角格子在屏幕上的框。"""
        x0, y0, x1, y1 = self.btn_rect
        bw = x1 - x0
        cx0 = int(x0 + LAST_CELL_DX[0] * bw)
        cx1 = int(x0 + LAST_CELL_DX[1] * bw)
        cy0 = int(y0 + LAST_CELL_DY[0] * bw)
        cy1 = int(y0 + LAST_CELL_DY[1] * bw)
        return (cx0, cy0, cx1, cy1)

    def page_tab_rect(self, page):
        """第 n 页页签的框（1 起算）。

        位置由「仓库 < 背包」按钮按比例推出（见模块顶部标定说明）。
        """
        x0, y0, x1, y1 = self.btn_rect
        bw = x1 - x0
        tab_cx = x0 + TAB1_DX * bw + (page - 1) * TAB_STEP * bw
        tab_cy = y0 + TAB1_DY * bw
        half_w = 0.16 * bw
        half_h = 0.09 * bw
        return (int(tab_cx - half_w), int(tab_cy - half_h),
                int(tab_cx + half_w), int(tab_cy + half_h))


def cell_occupancy(screen_bgr, rect):
    """格子区域的「被占用程度」= 高饱和像素占比。

    实测：空格 0.0%，有物品 23%~50%。
    """
    x0, y0, x1, y1 = rect
    H, W = screen_bgr.shape[:2]
    x0 = max(0, min(x0, W - 1))
    x1 = max(x0 + 1, min(x1, W))
    y0 = max(0, min(y0, H - 1))
    y1 = max(y0 + 1, min(y1, H))
    patch = screen_bgr[y0:y1, x0:x1]
    if patch.size == 0:
        return 0.0
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    return float((hsv[:, :, 1] > 60).mean())


class Runner:
    """执行一轮完整流程。"""

    def __init__(self, cfg, log=None):
        self.cfg = cfg
        self._log = log or log_line
        self._capture = None
        self.clicks_today = 0

    def capture(self):
        if self._capture is None:
            self._capture = ScreenCapture()
        return self._capture

    def close(self):
        if self._capture is not None:
            self._capture.close()
            self._capture = None

    def find_game(self):
        title = (self.cfg.get("window_title") or "").strip()
        if not title:
            return None
        return winapi.find_window_by_title(title)

    def _region(self, game):
        """搜索范围：游戏窗口 + 一圈余量。

        不能全屏搜 —— 桌面图标、任务栏、其他程序窗口里都有相似图案，
        实测「背包」会匹配到任务栏 (996,1551)，结果对着桌面乱点。
        也不能严格限制在主窗口内 —— 「仓库」是独立浮窗，会超出主窗口 rect。
        """
        if self.cfg.get("search_scope") == "full":
            return None
        if game is None:
            return None
        l, t, r, b = game.rect
        margin = int(self.cfg.get("search_margin", 200))
        vx, vy, vw, vh = winapi.virtual_desk_rect()
        return (max(0, l - margin), max(0, t - margin),
                min(vw, r - l + margin * 2), min(vh, b - t + margin * 2))

    def _find(self, fname, cap, game):
        """在屏幕上找一张模板图。

        返回 (score, 中心x, 中心y, 模板框) 或 None。
        这里**不做阈值过滤**（阈值判定交给调用方），
        因为同一位置有多个候选模板，需要比较谁的分数更高。
        """
        path = template_path(fname)
        if not os.path.exists(path):
            return None
        tpl = load_template(path)
        if tpl is None:
            return None
        # 阈值设 0 只取最佳位置，是否可用由调用方判断
        matcher = TemplateMatcher(tpl, threshold=0.0)
        found = matcher.find_in_screen(cap, self._region(game))
        if not found:
            return None
        score, (cx, cy) = found
        th, tw = tpl.shape[:2]
        return score, int(cx), int(cy), (int(cx - tw / 2), int(cy - th / 2),
                                         int(cx + tw / 2), int(cy + th / 2))

    def _click(self, x, y, button="left"):
        winapi.click_at(
            x, y,
            hover_delay=self.cfg.get("hover_delay_ms", 250) / 1000.0,
            click_delay=self.cfg.get("click_delay_ms", 80) / 1000.0,
            button=button,
        )

    def _click_group(self, group, cap, game, dry_run, done_mask=None):
        """执行一组动作，返回 (找到的个数, 尝试的个数, 已点位置索引集合)。

        每个位置会按 candidates 顺序尝试所有模板，取**分数最高**的那个
        （而不是第一个过阈值的）—— 同一元素的两种形态分数会有差别，
        取最高更准。

        所有候选都低于阈值 → 该位置跳过，继续下一个位置。

        done_mask: 已经点过的位置索引，第二组只点还没点过的位置，
                   避免同一个图标被点两次。
        """
        found = 0
        total = 0
        thr = float(self.cfg.get("threshold", 0.72))
        done = done_mask if done_mask is not None else set()
        for idx, entry in enumerate(group):
            fname, label, button, wait_ms = entry[:4]
            candidates = entry[4] if len(entry) > 4 else [fname]
            total += 1

            if idx in done:
                # 这个位置上一组已经点过了，别重复点
                self._log("  %s 上一组已点过，跳过" % label)
                found += 1
                continue

            best = None      # (score, cx, cy, used)
            for cand in candidates:
                hit = self._find(cand, cap, game)
                if hit is None:
                    continue
                score, cx, cy, _rect = hit
                if best is None or score > best[0]:
                    best = (score, cx, cy, cand)

            if best is None or best[0] < thr:
                self._log("  %s 没找到（试过 %s），跳过"
                          % (label, "/".join(candidates)), "WARN")
                continue

            score, cx, cy, used = best
            found += 1
            done.add(idx)
            suffix = "" if used == fname else "（用 %s 命中）" % used
            self._log("  %s 找到%s，相似度 %.3f 位置 (%d, %d)"
                      % (label, suffix, score, cx, cy))
            if not dry_run:
                self._click(cx, cy, button)
                self.clicks_today += 1
                time.sleep(max(0, wait_ms) / 1000.0)
        return found, total, done

    def _focus_game(self, game):
        if self.cfg.get("foreground_game", True) and game is not None:
            if not winapi.is_foreground(game.hwnd):
                winapi.force_foreground(game.hwnd)
                time.sleep(0.25)

    def run_once(self, dry_run=None, on_hit=None):
        """跑一遍完整流程。返回结果摘要。"""
        if dry_run is None:
            dry_run = bool(self.cfg.get("dry_run", False))

        cap = self.capture()
        game = self.find_game()
        if game is None and (self.cfg.get("window_title") or "").strip():
            self._log("未找到游戏窗口「%s」，本轮跳过"
                      % self.cfg["window_title"], "WARN")
            return {"ok": False, "reason": "no_window"}

        self._focus_game(game)
        summary = {"ok": True, "page": None, "clicked": []}

        # ---- 1) 点 图1 / 图2（每个位置内部已按候选列表回退）----
        self._log("【第一组】图1 / 图2")
        fa, ta, done = self._click_group(GROUP_A, cap, game, dry_run)
        summary["clicked"].append(("A", fa))

        # ---- 2) 仍有没有找全的位置 → 整组换第二组再试 ----
        if fa < ta:
            self._log("【第二组】还有 %d/%d 个位置没识别到，改点图3/图4"
                      % (ta - fa, ta))
            self._focus_game(self.find_game() or game)
            fb, tb, done = self._click_group(
                GROUP_B, cap, self.find_game() or game, dry_run, done_mask=done)
            summary["clicked"].append(("B", fb))

        # ---- 4) 找「仓库 < 背包」按钮，作为仓库面板锚点 ----
        self._focus_game(self.find_game() or game)
        game = self.find_game() or game
        fname, label, button, wait_ms = TRANSFER_BTN[:4]
        hit = self._find(fname, cap, game)
        thr = float(self.cfg.get("threshold", 0.72))
        if hit is None or hit[0] < thr:
            self._log("「%s」按钮没找到，本轮结束" % label, "WARN")
            summary["ok"] = False
            summary["reason"] = "no_transfer_button"
            return summary
        score, cx, cy, rect = hit
        self._log("【仓库】找到「%s」相似度 %.3f 位置 (%d, %d)"
                  % (label, score, cx, cy))

        panel = WarehousePanel(rect, 1.0)

        # ---- 5) 检查右下角格子，空就点按钮，满了就翻页 ----
        page = 1
        if self.cfg.get("auto_page", True):
            page = self._find_available_page(panel, cap, game, dry_run)
            if page is None:
                self._log("仓库 1~%d 页都满了，本轮结束"
                          % WAREHOUSE_PAGES, "WARN")
                summary["ok"] = False
                summary["reason"] = "all_pages_full"
                return summary
            if page > 1:
                self._log("  仓库已满，切换到第 %d 页" % page)
                summary["page"] = page
        else:
            summary["page"] = 1

        # 点「仓库 < 背包」
        if not dry_run:
            self._click(cx, cy, button)
            self.clicks_today += 1
            time.sleep(max(0, wait_ms) / 1000.0)
        self._log("  → 已%s点击「%s」" % ("左" if button == "left" else "右", label))
        summary["clicked"].append(("transfer", 1))
        return summary

    def _find_available_page(self, panel, cap, game, dry_run):
        """找一个还有空格的页。

        从第 1 页开始，看右下角格子：
          空着 → 就用这页
          满了 → 点下一页页签，看下一页
        返回页号；全都满了返回 None。
        """
        for page in range(1, WAREHOUSE_PAGES + 1):
            if page > 1:
                # 点第 page 页的页签
                tab = panel.page_tab_rect(page)
                tcx = (tab[0] + tab[2]) // 2
                tcy = (tab[1] + tab[3]) // 2
                self._log("  翻到第 %d 页（页签位置 %d,%d）" % (page, tcx, tcy))
                if not dry_run:
                    self._click(tcx, tcy, "left")
                    # 等界面切换完成再截图，否则拍到的还是上一页
                    time.sleep(0.6)
                game = self.find_game() or game
                self._focus_game(game)

            # 看这一页的右下角格子
            cell = panel.last_cell_rect()
            screen = cap.grab_rect(*self._region(game)) if self._region(game) \
                else cap.grab_full()
            # grab_rect 返回的是区域内的图，需要换算到屏幕坐标
            region = self._region(game)
            if region:
                x0, y0 = region[0], region[1]
                local = (cell[0] - x0, cell[1] - y0, cell[2] - x0, cell[3] - y0)
                sat = cell_occupancy(screen, local)
            else:
                sat = cell_occupancy(screen, cell)

            if sat < OCCUPIED_SAT_THRESHOLD:
                self._log("  第 %d 页右下角是空的（饱和度 %.1f%%），可用"
                          % (page, sat * 100))
                return page
            self._log("  第 %d 页右下角已占满（饱和度 %.1f%%）"
                      % (page, sat * 100))
        return None
