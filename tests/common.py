# -*- coding: utf-8 -*-
"""
测试公共设施。

所有测试脚本从这里拿路径常量，保证在任何目录下都能跑：
    python tests/test_core.py
"""

import os
import sys

# 项目根目录（tests/ 的上一级）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
PRESETS = os.path.join(ROOT, "presets")

# 项目根目录放前面（为了 import engine / vision / winapi）
# tests 目录也要（为了 import common）
for _p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def fixture(name):
    """取测试素材的完整路径。不存在时返回路径（调用方自行判断）。"""
    return os.path.join(FIXTURES, name)


def preset(name):
    """取运行时模板图的完整路径。"""
    return os.path.join(PRESETS, name)


def load_bgr(path):
    """读一张图（BGR）。读不出来返回 None。"""
    import cv2
    import numpy as np
    if not os.path.exists(path):
        return None
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)
