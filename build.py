# -*- coding: utf-8 -*-
"""
一键打包脚本。

用法：
    python build.py            # 打两个包（GUI + CLI）
    python build.py --clean    # 先清干净再打

产物：
    dist/TBH助手.exe      图形界面版（双击即用）
    dist/TBH助手CLI.exe   命令行版

为什么 exe 不进 git 仓库？
    单个 exe 约 77MB，GitHub 单文件上限 100MB，
    而且二进制文件会让 git 仓库体积暴涨、clone 极慢。
    标准做法是：源码进仓库，编译好的 exe 放到 Releases。
    见 README 的「发布到 GitHub」一节。
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PRESETS = os.path.join(ROOT, "presets")
STAGE = os.path.join(ROOT, "build_presets")

# 运行时必需的模板图（只有这 5 张进包）
RUNTIME_TEMPLATES = ["1.png", "2.png", "3.png", "4.png", "5.png"]

PY = sys.executable or "python"


def log(msg):
    print("[build] %s" % msg)


def stage_presets():
    """把运行时需要的模板图复制到暂存目录。"""
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)
    missing = []
    for fn in RUNTIME_TEMPLATES:
        src = os.path.join(PRESETS, fn)
        if not os.path.exists(src):
            missing.append(fn)
            continue
        shutil.copy2(src, os.path.join(STAGE, fn))
    if missing:
        raise SystemExit("缺少模板图: %s" % ", ".join(missing))
    log("暂存模板图 %d 张 → build_presets/" % len(RUNTIME_TEMPLATES))


def run_pyinstaller(name, entry, windowed):
    cmd = [
        PY, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--windowed" if windowed else "--console",
        "--name", name,
        "--hidden-import=winapi",
        "--hidden-import=vision",
        "--hidden-import=engine",
        "--add-data", "build_presets;presets",
        entry,
    ]
    log("打包 %s (%s)…" % (name, "GUI" if windowed else "CLI"))
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit("打包失败: %s" % name)


def main():
    clean = "--clean" in sys.argv

    if clean:
        for d in ("build", "dist"):
            p = os.path.join(ROOT, d)
            if os.path.isdir(p):
                shutil.rmtree(p)
                log("清理 %s/" % d)

    stage_presets()

    run_pyinstaller("TBH助手", "tbh_helper.py", windowed=True)
    run_pyinstaller("TBH助手CLI", "run_cli.py", windowed=False)

    # 清掉中间产物，只留 dist
    for d in ("build", "build_presets"):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            shutil.rmtree(p)

    print()
    log("完成。产物：")
    for fn in ("TBH助手.exe", "TBH助手CLI.exe"):
        p = os.path.join(ROOT, "dist", fn)
        if os.path.exists(p):
            log("  dist/%s  (%.1f MB)" % (fn, os.path.getsize(p) / 1048576.0))


if __name__ == "__main__":
    main()
