# -*- coding: utf-8 -*-
"""
屏幕捕获 + 模板匹配。

设计要点：
  * 用 mss 做硬件级截图，比 PIL.ImageGrab 快一个数量级（毫秒级 vs 数百毫秒）
  * 模板匹配用 OpenCV 的 TM_CCOEFF_NORMED，对亮度整体变化不敏感
  * 支持多尺度搜索：游戏分辨率/DPI 变化后模板依然能命中
"""

import os

import cv2
import mss
import numpy as np

from winapi import virtual_desk_rect


class ScreenCapture:
    """屏幕捕获器。mss 实例不能跨线程共享，所以每个线程各建一个。"""

    def __init__(self):
        self._sct = mss.mss()

    def close(self):
        try:
            self._sct.close()
        except Exception:
            pass

    def grab_rect(self, left, top, width, height):
        """抓取指定物理矩形区域，返回 BGR ndarray。"""
        width = max(1, int(width))
        height = max(1, int(height))
        monitor = {
            "left": int(left),
            "top": int(top),
            "width": width,
            "height": height,
        }
        raw = self._sct.grab(monitor)
        # mss 返回 BGRA
        img = np.frombuffer(raw.rgb, dtype=np.uint8).reshape(raw.height, raw.width, 3)
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

    def grab_full(self):
        """抓取整个虚拟桌面（所有显示器）。"""
        x, y, w, h = virtual_desk_rect()
        return self.grab_rect(x, y, w, h)


def _to_gray(img):
    if img is None or img.size == 0:
        return None
    if len(img.shape) == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


class TemplateMatcher:
    """多尺度模板匹配器。

    模板来自用户截图里框选的那个「<」符号（或任意标志物）。
    """

    # 纹理守卫阈值：局部标准差低于此值视为「近乎纯色」，匹配结果不可信。
    # 取值要足够低：像「黑底上一个亮色符号」这种真模板，标准差可能只有 20~40，
    # 阈值定太高会把正常模板误杀（曾把 std≈13 的正常模板错杀）。
    # 真正退化的纯色模板标准差接近 0，用 3.0 足以区分。
    MIN_TEMPLATE_STD = 3.0
    MIN_CANDIDATE_STD = 3.0

    def __init__(self, template_bgr, scales=None, threshold=0.82):
        if template_bgr is None or template_bgr.size == 0:
            raise ValueError("模板为空")
        self.template_bgr = template_bgr.copy()
        self.threshold = float(threshold)
        # 多尺度搜索：容忍模板与屏幕上的实际尺寸不一致。
        #
        # 用户提供的模板可能是「放大截图」（比如游戏里 24x44 的图标，
        # 截图时放大成 98x45），此时真实尺寸远小于模板，只搜 0.75~1.4
        # 会永远匹配不上。所以必须覆盖足够小的尺度。
        #
        # 1.0 放在最前：游戏多数情况跑在 100% 缩放，命中即停，最省时间。
        self.scales = scales or [
            1.0, 0.5, 0.35, 0.28, 0.22,
            0.92, 1.08, 0.85, 1.15, 0.75, 1.25, 1.4,
        ]
        self._templates = {}
        self._build()

    def _build(self):
        base = _to_gray(self.template_bgr)
        h, w = base.shape[:2]
        for s in self.scales:
            if abs(s - 1.0) < 1e-6:
                t = base
            else:
                nw, nh = max(2, int(round(w * s))), max(2, int(round(h * s)))
                # 用最近邻插值，不要用 INTER_AREA/CUBIC。
                #
                # 像素风游戏的图标由硬边色块组成，插值缩放会把色块边界糊掉，
                # 匹配分数明显下降。实测同一张图3 模板缩到一半：
                #   INTER_NEAREST → 0.829
                #   INTER_AREA    → 0.708
                #   INTER_CUBIC   → 0.662
                # 差 0.12 分，足够决定能不能越过阈值。
                t = cv2.resize(base, (nw, nh), interpolation=cv2.INTER_NEAREST)
            self._templates[s] = t

    @staticmethod
    def _texture_score(gray):
        """衡量一块区域的「纹理丰富度」。

        TM_CCOEFF_NORMED 是归一化相关系数，当模板或候选区域接近纯色时
        分母趋近 0，结果退化——OpenCV 会返回虚高的分数（常见是 1.0）。
        这会导致「模板其实不在屏幕上」却被误判为命中，进而乱点。

        所以这里用局部标准差作为守卫：标准差太低说明这块是纯色/近乎纯色，
        不可信，直接拒绝。
        """
        if gray is None or gray.size == 0:
            return 0.0
        return float(gray.std())

    def find(self, search_bgr):
        """在 search_bgr 中寻找模板。

        返回 (score, (cx, cy)) 或 None。
        cx, cy 是模板中心在 search_bgr 坐标系里的位置。
        """
        search_gray = _to_gray(search_bgr)
        if search_gray is None:
            return None

        best_score = -1.0
        best_center = None

        # 按 scales 的顺序依次尝试（1.0 在最前）。
        # 一旦某个尺度已经超过阈值，就用它 —— 游戏多数情况跑在 100% 缩放，
        # 这样能省下 7 倍的搜索时间，且不会引入更差的结果。
        for scale, tmpl in self._templates.items():
            th, tw = tmpl.shape[:2]
            if th > search_gray.shape[0] or tw > search_gray.shape[1]:
                continue

            # 守卫1：模板本身近乎纯色 → 该尺度不可信，直接跳过
            if self._texture_score(tmpl) < self.MIN_TEMPLATE_STD:
                continue

            result = cv2.matchTemplate(search_gray, tmpl, cv2.TM_CCOEFF_NORMED)
            _min_val, max_val, _min_loc, max_loc = cv2.minMaxLoc(result)

            # 守卫2：命中位置的候选区域也必须不是纯色。
            # 若候选区是纯色，说明相关系数在这里退化（分母趋近 0），
            # 此时这个「高分」是假的，必须拒绝。
            cand = search_gray[max_loc[1]:max_loc[1] + th, max_loc[0]:max_loc[0] + tw]
            if cand.size == 0:
                continue
            if self._texture_score(cand) < self.MIN_CANDIDATE_STD:
                continue

            if max_val > best_score:
                best_score = float(max_val)
                cx = max_loc[0] + tw / 2.0
                cy = max_loc[1] + th / 2.0
                best_center = (cx, cy)

            # 命中即停：后续尺度不会更准，只会更慢
            if best_score >= self.threshold:
                break

        if best_score < self.threshold:
            return None
        return best_score, best_center

    def find_in_screen(self, capture, region=None):
        """在整屏（或指定区域）中查找，返回屏幕绝对坐标。

        region: (left, top, width, height)，None 表示全屏。
        返回 (score, (abs_x, abs_y)) 或 None
        """
        if region is None:
            screen = capture.grab_full()
            offset_x, offset_y = virtual_desk_rect()[0], virtual_desk_rect()[1]
        else:
            left, top, w, h = region
            screen = capture.grab_rect(left, top, w, h)
            offset_x, offset_y = left, top

        found = self.find(screen)
        if found is None:
            return None
        score, (cx, cy) = found
        return score, (int(round(offset_x + cx)), int(round(offset_y + cy)))


def save_template(image_bgr, path):
    """把模板存成 PNG。

    注意：OpenCV 的 cv2.imwrite 在 Windows 上不支持非 ASCII 路径，
    会「返回 True 但文件没生成」地静默失败。所以这里用
    cv2.imencode + numpy.tofile 绕开。
    """
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    ok, buf = cv2.imencode(".png", image_bgr)
    if not ok:
        raise IOError("PNG 编码失败: %s" % path)
    buf.tofile(path)
    if not os.path.exists(path):
        raise IOError("模板写入失败: %s" % path)
    return path


def load_template(path):
    """读回模板。用 imdecode 以支持非 ASCII 路径。"""
    if not os.path.exists(path):
        return None
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    return img


def load_image_file(path):
    """读取任意图片文件（支持中文路径）。

    cv2.imread 在 Windows 上遇到非 ASCII 路径会直接返回 None，
    所以统一走 numpy + imdecode。
    """
    if not path or not os.path.exists(path):
        return None
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)
