# -*- coding: utf-8 -*-
"""
TBH 自动清仓助手 —— 精简版（专用，只做这一件事）。

每 10 分钟（可调）自动执行：
    1. 背包图标   → 鼠标右键
    2. 仓库图标   → 鼠标右键
    3. 仓库<背包  → 鼠标左键

三张图已打包进程序，不需要任何配置。
只需要：选游戏窗口 → 设间隔 → 开始运行。
"""

import os
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import messagebox, ttk

import engine
import winapi
from engine import Runner

BASE_DIR = engine.BASE_DIR
CONFIG_PATH = engine.CONFIG_PATH
LOG_PATH = engine.LOG_PATH


def log_line(msg, level="INFO"):
    return engine.log_line(msg, level)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TBH 自动清仓助手")
        self.geometry("560x620")
        self.resizable(False, False)

        self.cfg = engine.load_config()
        self.worker = None
        self._stop = threading.Event()
        self._next_run = 0.0
        self._last_result = ""      # 上次执行结果摘要

        self._build_ui()
        self._refresh_windows()
        self.after(500, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ================= 界面 =================
    def _build_ui(self):
        pad = {"padx": 14, "pady": 6}

        # ---- 要做什么（固定说明）----
        act = ttk.LabelFrame(self, text="自动执行的动作")
        act.pack(fill="x", **pad)

        desc = ttk.Frame(act)
        desc.pack(fill="x", padx=10, pady=(6, 2))
        ttk.Label(desc, text="每隔设定时间，依次执行：").pack(anchor="w")

        for i, _act in enumerate(engine.GROUP_A, 1):
            _fn, label, button, _w = _act[:4]
            btn_s = "右键" if button == "right" else "左键"
            row = ttk.Frame(desc)
            row.pack(anchor="w", pady=1)
            ttk.Label(row, text="  %d." % i, width=3).pack(side="left")
            ttk.Label(row, text=label, width=14).pack(side="left")
            ttk.Label(row, text="→ %s点击" % btn_s, foreground="#0A7").pack(side="left")

        row = ttk.Frame(desc)
        row.pack(anchor="w", pady=1)
        ttk.Label(row, text="  （图1/图2 找不到时，改点图3/图4）",
                  foreground="#888").pack(side="left")

        fname, label, button, _w = engine.TRANSFER_BTN[:4]
        row = ttk.Frame(desc)
        row.pack(anchor="w", pady=1)
        ttk.Label(row, text="  3.", width=3).pack(side="left")
        ttk.Label(row, text=label, width=14).pack(side="left")
        ttk.Label(row, text="→ 左键点击", foreground="#0A7").pack(side="left")

        ttk.Label(desc, text="  仓库右下角格子满了 → 自动翻到第 2、3…页",
                  foreground="#888").pack(anchor="w")
        ttk.Label(desc, text="（图片已内置，无需配置）", foreground="#888").pack(
            anchor="w", pady=(4, 8))

        # ---- 设置 ----
        setup = ttk.LabelFrame(self, text="设置")
        setup.pack(fill="x", **pad)

        ttk.Label(setup, text="游戏窗口").grid(row=0, column=0, sticky="w", pady=4)
        self.var_title = tk.StringVar(value=self.cfg.get("window_title", ""))
        self.cmb_window = ttk.Combobox(
            setup, textvariable=self.var_title, width=34, state="readonly"
        )
        self.cmb_window.grid(row=0, column=1, sticky="ew", padx=4)
        ttk.Button(setup, text="刷新", width=6,
                   command=self._refresh_windows).grid(row=0, column=2)

        ttk.Label(setup, text="间隔（分钟）").grid(row=1, column=0, sticky="w", pady=4)
        self.var_interval = tk.StringVar(
            value=str(self.cfg.get("interval_minutes", 10)))
        ttk.Spinbox(setup, from_=1, to=1440, width=8,
                    textvariable=self.var_interval).grid(
            row=1, column=1, sticky="w", padx=4)

        ttk.Label(setup, text="搜索范围").grid(row=2, column=0, sticky="w", pady=4)
        self.cmb_scope = ttk.Combobox(
            setup, width=14, state="readonly", values=["游戏窗口附近", "整个屏幕(易误点)"]
        )
        self.cmb_scope.current(
            1 if self.cfg.get("search_scope") == "full" else 0)
        self.cmb_scope.grid(row=2, column=1, sticky="w", padx=4)
        ttk.Label(setup, text="（仓库是独立浮窗，别选整个屏幕）",
                  foreground="#888").grid(row=2, column=2, sticky="w")

        self.var_awake = tk.BooleanVar(value=self.cfg.get("keep_awake", True))
        ttk.Checkbutton(setup, text="阻止系统睡眠", variable=self.var_awake,
                        command=self._on_awake).grid(
            row=3, column=0, sticky="w", pady=4)
        self.var_display = tk.BooleanVar(value=self.cfg.get("keep_display_on", True))
        ttk.Checkbutton(setup, text="保持屏幕常亮", variable=self.var_display).grid(
            row=3, column=1, sticky="w")
        self.var_fg = tk.BooleanVar(value=self.cfg.get("foreground_game", True))
        ttk.Checkbutton(setup, text="点击前切到游戏前台", variable=self.var_fg).grid(
            row=4, column=1, sticky="w")
        self.var_dry = tk.BooleanVar(value=self.cfg.get("dry_run", False))
        ttk.Checkbutton(setup, text="试运行（只识别不点击）", variable=self.var_dry).grid(
            row=5, column=0, sticky="w")
        self.var_page = tk.BooleanVar(value=self.cfg.get("auto_page", True))
        ttk.Checkbutton(setup, text="仓库满了自动翻页", variable=self.var_page).grid(
            row=5, column=1, sticky="w")
        setup.columnconfigure(1, weight=1)

        # ---- 控制 ----
        ctl = ttk.Frame(self)
        ctl.pack(fill="x", **pad)
        self.btn_start = ttk.Button(ctl, text="▶ 开始运行", width=16,
                                    command=self._toggle_run)
        self.btn_start.pack(side="left")
        ttk.Button(ctl, text="立即执行一次", width=14,
                   command=self._run_once).pack(side="left", padx=6)
        ttk.Button(ctl, text="保存设置", width=12,
                   command=self._save_config).pack(side="left")

        # ---- 状态 ----
        st = ttk.LabelFrame(self, text="状态")
        st.pack(fill="both", expand=True, **pad)
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(st, textvariable=self.var_status).pack(anchor="w", padx=6, pady=4)
        self.txt_log = tk.Text(st, height=10, font=("Consolas", 9),
                               state="disabled", wrap="word")
        self.txt_log.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self._log_pos = 0

    # ================= 逻辑 =================
    def _refresh_windows(self):
        titles = []
        for w in winapi.enumerate_windows():
            label = "%s  [%dx%d]" % (w.title, w.width, w.height)
            if label not in titles:
                titles.append(label)
        self.cmb_window["values"] = titles
        cur = (self.cfg.get("window_title") or "").strip()
        if cur:
            for t in titles:
                if t.split("  [")[0] == cur:
                    self.cmb_window.set(t)
                    break
        elif titles:
            self.cmb_window.set(titles[0])

    def _collect(self):
        title = self.var_title.get()
        # 下拉里带 "  [宽x高]" 后缀，取前面真正的标题
        if "  [" in title:
            title = title.split("  [")[0]
        self.cfg["window_title"] = title.strip()
        try:
            self.cfg["interval_minutes"] = max(1, int(float(self.var_interval.get())))
        except (ValueError, tk.TclError):
            # 输入框解析失败时退回默认值，不要写死一个和默认值不一致的数
            self.cfg["interval_minutes"] = engine.DEFAULT_CONFIG["interval_minutes"]
        self.cfg["keep_awake"] = bool(self.var_awake.get())
        self.cfg["keep_display_on"] = bool(self.var_display.get())
        self.cfg["foreground_game"] = bool(self.var_fg.get())
        self.cfg["dry_run"] = bool(self.var_dry.get())
        self.cfg["auto_page"] = bool(self.var_page.get())
        self.cfg["search_scope"] = ("full" if self.cmb_scope.current() == 1
                                    else "screen")

    def _save_config(self):
        self._collect()
        try:
            engine.save_config(self.cfg)
            self._set_status("设置已保存")
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def _on_awake(self):
        self.cfg["keep_awake"] = bool(self.var_awake.get())
        if not self.cfg["keep_awake"]:
            winapi.allow_sleep()

    def _toggle_run(self):
        self._collect()
        if self.worker and self.worker.is_alive():
            self._stop.set()
            self.worker = None
            self.btn_start.configure(text="▶ 开始运行")
            self._set_status("已停止")
            log_line("用户停止运行")
            return

        if not (self.cfg.get("window_title") or "").strip():
            if not messagebox.askyesno("还没选游戏窗口",
                                       "没有选择游戏窗口，确定要开始吗？\n"
                                       "程序将无法定位目标。"):
                return

        engine.save_config(self.cfg)
        self._stop.clear()
        self.worker = Worker(self)
        self.worker.start()
        self.btn_start.configure(text="■ 停止运行")
        self._set_status("运行中")
        log_line("开始运行，间隔 %d 分钟" % self.cfg["interval_minutes"])

    def _run_once(self):
        self._collect()
        engine.save_config(self.cfg)
        self._set_status("执行中…")

        def go():
            r = Runner(self.cfg, log=log_line)
            try:
                results = r.run_once()
                if results:
                    hit = sum(1 for x in results if x.get("found"))
                    msg = "执行完成：%d/%d 步找到目标" % (hit, len(results))
                else:
                    msg = "执行完成"
                self._last_result = msg
                self.after(0, lambda: self._set_status(msg))
            except Exception:
                log_line("执行异常:\n" + traceback.format_exc(), "ERROR")
                self.after(0, lambda: self._set_status("执行出错"))
            finally:
                r.close()

        threading.Thread(target=go, daemon=True).start()

    def _set_status(self, text):
        self.var_status.set(text)

    def _append_log(self, line):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", line + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _tick(self):
        # 读取日志文件尾部显示
        try:
            if os.path.exists(LOG_PATH):
                with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
                    f.seek(self._log_pos)
                    data = f.read()
                    if data:
                        self._log_pos = f.tell()
                        for ln in data.splitlines():
                            self._append_log(ln)
        except Exception:
            pass

        if self.worker and self.worker.is_alive():
            left = max(0, self._next_run - time.time())
            if left > 0:
                m, s = divmod(int(left), 60)
                self._set_status("运行中 · 下次执行还有 %d 分 %d 秒%s"
                                 % (m, s, ("  · " + self._last_result)
                                    if self._last_result else ""))
            else:
                self._set_status("运行中 · 正在执行…")
        self.after(1000, self._tick)

    def _on_close(self):
        self._stop.set()
        winapi.allow_sleep()
        self.destroy()


class Worker(threading.Thread):
    """定时执行线程。"""

    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app

    def run(self):
        log_line("守护线程启动")
        if self.app.cfg.get("keep_awake", True):
            winapi.prevent_sleep(self.app.cfg.get("keep_display_on", True))
        r = Runner(self.app.cfg, log=log_line)
        try:
            # 循环结构：先执行、再等待。
            #
            # 反过来写（先睡满间隔再执行）的话，点「开始运行」后要干等
            # 一个间隔才有第一次动作，用户会以为程序没反应。
            first = True
            while not self.app._stop.is_set():
                interval = max(1, int(self.app.cfg.get("interval_minutes", 15)))
                total = interval * 60.0

                if not first:
                    # 等到下一轮。
                    # 等待过程中动态读取间隔，用户改了间隔能尽快生效，
                    # 不必重启程序。
                    deadline = time.time() + total
                    self.app._next_run = deadline
                    while not self.app._stop.is_set():
                        # 每 2 秒看一次间隔有没有被改
                        now_interval = max(
                            1, int(self.app.cfg.get("interval_minutes", 15)))
                        if now_interval != interval:
                            interval = now_interval
                            total = interval * 60.0
                            deadline = time.time() + total
                            self.app._next_run = deadline
                        remaining = deadline - time.time()
                        if remaining <= 0:
                            break
                        time.sleep(min(0.5, remaining))
                        if self.app.cfg.get("keep_awake", True):
                            winapi.prevent_sleep(
                                self.app.cfg.get("keep_display_on", True))
                    if self.app._stop.is_set():
                        break
                else:
                    # 第一次立刻执行，倒计时从执行完开始算
                    first = False
                    self.app._next_run = time.time() + total

                try:
                    results = r.run_once()
                    self.app._next_run = time.time() + total
                    # 回传执行摘要，状态栏显示「刚刚执行完，找到了几个」
                    if results:
                        hit = sum(1 for x in results if x.get("found"))
                        self.app._last_result = "上次执行 %d/%d 步命中" % (
                            hit, len(results))
                except Exception:
                    log_line("执行异常:\n" + traceback.format_exc(), "ERROR")
                    self.app._last_result = "上次执行出错"
        finally:
            r.close()
            log_line("守护线程退出")
            winapi.allow_sleep()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
