# -*- coding: utf-8 -*-
"""
命令行版本（精简版）—— 只做这一件事。

用法：
  TBH助手CLI.exe run            定时执行（默认 10 分钟）
  TBH助手CLI.exe run --once     立刻执行一次
  TBH助手CLI.exe test           试运行：只识别不点击
  TBH助手CLI.exe list-windows   列出窗口，找标题关键字
  TBH助手CLI.exe set --title "TBH" --interval 10
  TBH助手CLI.exe show           查看当前设置

动作序列固定，不可自定义：
  1. 背包图标   右键
  2. 仓库图标   右键
  3. 仓库<背包  左键
"""

import argparse
import os
import sys
import time

# PyInstaller 打包后控制台默认可能是 GBK，中文会乱码
for _name in ("stdout", "stderr"):
    _s = getattr(sys, _name, None)
    if _s is not None and hasattr(_s, "reconfigure"):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import engine
import winapi
from engine import Runner


def cmd_list_windows():
    print("可识别的窗口：\n")
    for i, w in enumerate(winapi.enumerate_windows(), 1):
        print("  [%d] %s   (%dx%d)" % (i, w.title, w.width, w.height))
    print("\n把标题填进 config.json 的 window_title 字段即可。")


def cmd_show():
    cfg = engine.load_config()
    print("当前设置：")
    print("  游戏窗口   : %s" % (cfg.get("window_title") or "（未设置）"))
    print("  间隔       : %s 分钟" % cfg.get("interval_minutes"))
    print("  阻止睡眠   : %s" % ("是" if cfg.get("keep_awake") else "否"))
    print("  保持常亮   : %s" % ("是" if cfg.get("keep_display_on") else "否"))
    print("  切前台     : %s" % ("是" if cfg.get("foreground_game") else "否"))
    print("  试运行     : %s" % ("是" if cfg.get("dry_run") else "否"))
    print("  满了翻页   : %s" % ("是" if cfg.get("auto_page", True) else "否"))
    print("\n固定动作序列（不发送任何键盘按键）：")
    for i, _act in enumerate(engine.GROUP_A, 1):
        _f, label, btn, _w = _act[:4]
        print("  %d. %-12s %s点击"
              % (i, label, "右键" if btn == "right" else "左键"))
    print("     (图1/图2 找不到时改点图3/图4)")
    _f, label, btn, _w = engine.TRANSFER_BTN[:4]
    print("  3. %-12s 左键点击  (仓库满了自动翻页)" % label)


def cmd_set(args):
    cfg = engine.load_config()
    if args.title is not None:
        cfg["window_title"] = args.title
    if args.interval is not None:
        cfg["interval_minutes"] = max(1, args.interval)
    engine.save_config(cfg)
    print("设置已保存")
    cmd_show()


def cmd_run(once=False, dry=False):
    cfg = engine.load_config()
    if dry:
        cfg["dry_run"] = True
    if not (cfg.get("window_title") or "").strip():
        print("尚未设置游戏窗口。先运行 list-windows 查看，"
              "再用 set --title 设置。")

    if cfg.get("keep_awake", True):
        winapi.prevent_sleep(cfg.get("keep_display_on", True))

    r = Runner(cfg, log=engine.log_line)
    try:
        if once:
            r.run_once()
            return
        interval = max(1, int(cfg.get("interval_minutes", 10)))
        engine.log_line("定时运行：间隔 %d 分钟（Ctrl+C 退出）" % interval)
        while True:
            r.run_once()
            for _ in range(interval * 60):
                time.sleep(1)
                if cfg.get("keep_awake", True):
                    winapi.prevent_sleep(cfg.get("keep_display_on", True))
    except KeyboardInterrupt:
        engine.log_line("手动退出")
    finally:
        r.close()
        winapi.allow_sleep()


def main():
    ap = argparse.ArgumentParser(description="TBH 自动清仓助手（命令行版）")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("show", help="查看当前设置")
    sub.add_parser("list-windows", help="列出窗口标题")
    r = sub.add_parser("run", help="定时执行")
    r.add_argument("--once", action="store_true", help="立刻执行一次")
    sub.add_parser("test", help="试运行：只识别不点击")
    s = sub.add_parser("set", help="修改设置")
    s.add_argument("--title", help="游戏窗口标题关键字")
    s.add_argument("--interval", type=int, help="执行间隔（分钟）")

    args = ap.parse_args()
    cmd = args.cmd or "run"

    if cmd == "list-windows":
        cmd_list_windows()
    elif cmd == "show":
        cmd_show()
    elif cmd == "set":
        cmd_set(args)
    elif cmd == "test":
        cmd_run(once=True, dry=True)
    elif cmd == "run":
        cmd_run(once=getattr(args, "once", False))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
