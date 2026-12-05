# -*- coding: utf-8 -*-
"""
生成发布用 zip（用户下载解压即用的那种）。

用法：
    python make_release.py                # 用当前版本号
    python make_release.py --version 1.0.1
    python make_release.py --cli-only     # 只打命令行版

产物：
    release/TBH助手-v1.0.0.zip       ← 给普通用户
    release/TBH助手CLI-v1.0.0.zip    ← 给需要排查问题的人

zip 里只放用户真正需要的东西，不含源码。
"""

import argparse
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
RELEASE = os.path.join(ROOT, "release")

# 用户说明文件（放进 zip 里）
USER_README = """TBH 自动清仓助手 v{version}
================================

【快速开始】

1. 把整个文件夹解压到任意位置
   （路径建议不含中文和空格，比如 D:\\Tools\\tbh）

2. 双击 TBH助手.exe

3. 「游戏窗口」下拉里选你的游戏（默认 TaskBarHero），点「刷新」

4. 勾上「试运行（只识别不点击）」→ 点「立即执行一次」
   看下方日志，确认各步都能找到目标

5. 取消勾选 → 点「▶ 开始运行」

   程序会一直运行，每 15 分钟执行一遍。
   关掉窗口就停止监控了。


【两个 exe 的区别】

  TBH助手.exe       图形界面版，日常用这个
  TBH助手CLI.exe    命令行版，排查问题时用（黑窗口里能直接看日志）


【文件说明】

  TBH助手.exe       主程序
  config.json       配置文件（首次运行自动生成）
  run.log           运行日志（排查问题时看这个）


【常见问题】

Q: 点了没反应？
A: 先勾「试运行」点「立即执行一次」，看日志里写了什么。
   如果显示「没找到」，说明目标当前不在屏幕上
   （比如仓库窗口没打开、英雄面板没展开），程序会跳过等下个周期。

Q: 想改执行间隔？
A: 界面上改「间隔（分钟）」，或者命令行：
   TBH助手CLI.exe set --interval 30

Q: 杀毒软件报毒？
A: PyInstaller 打的单文件 exe 容易触发误报。
   本程序只用鼠标点击、不改游戏内存，可以自行核对源码后运行。


【免责声明】

本工具仅用于辅助在自有账号下整理游戏内物品，不修改游戏内存或客户端数据。
使用者需自行承担使用后果，并遵守目标游戏的服务条款。
"""


def read_version():
    """从 git tag 或写死的 VERSION 文件读版本号。"""
    vf = os.path.join(ROOT, "VERSION")
    if os.path.exists(vf):
        with open(vf, encoding="utf-8") as f:
            return f.read().strip()
    return "1.0.0"


def make_zip(name, files, out_path, extra_text=None):
    """打一个 zip。files 是 [(源路径, zip 内路径)]。"""
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as z:
        for src, arc in files:
            if not os.path.exists(src):
                raise SystemExit("缺少文件: %s" % src)
            z.write(src, arc)
        if extra_text:
            z.writestr("使用说明.txt", extra_text.encode("utf-8"))
    size = os.path.getsize(out_path) / 1048576.0
    print("  %-32s %.1f MB" % (os.path.basename(out_path), size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", help="版本号，默认读 VERSION 文件")
    ap.add_argument("--cli-only", action="store_true", help="只打命令行版")
    ap.add_argument("--gui-only", action="store_true", help="只打图形版")
    args = ap.parse_args()

    version = args.version or read_version()
    if os.path.isdir(RELEASE):
        shutil.rmtree(RELEASE)
    os.makedirs(RELEASE)

    print("版本 %s" % version)
    print()

    gui_exe = os.path.join(DIST, "TBH助手.exe")
    cli_exe = os.path.join(DIST, "TBH助手CLI.exe")

    if not args.cli_only:
        out = os.path.join(RELEASE, "TBH助手-v%s.zip" % version)
        print("打包图形界面版：")
        make_zip("TBH助手", [
            (gui_exe, "TBH助手.exe"),
        ], out, USER_README.format(version=version))

    if not args.gui_only:
        out = os.path.join(RELEASE, "TBH助手CLI-v%s.zip" % version)
        print("打包命令行版：")
        make_zip("TBH助手CLI", [
            (cli_exe, "TBH助手CLI.exe"),
        ], out, USER_README.format(version=version))

    print()
    print("产物在 release/ 目录：")
    for fn in sorted(os.listdir(RELEASE)):
        p = os.path.join(RELEASE, fn)
        print("  %s  (%.1f MB)" % (fn, os.path.getsize(p) / 1048576.0))


if __name__ == "__main__":
    main()
