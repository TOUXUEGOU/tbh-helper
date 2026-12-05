# -*- coding: utf-8 -*-
"""
Windows 原生 API 封装层。

只依赖 ctypes，不引入 pywin32，保证 64 位下体积最小、行为可预测。

涵盖能力：
  1. 阻止系统睡眠 / 屏保（SetThreadExecutionState）
  2. 模拟鼠标移动与点击（SendInput + SetCursorPos）
  3. 枚举窗口 / 查找游戏窗口 / 强制置前
  4. 全局热键（紧急停止）
"""

import ctypes
from ctypes import wintypes


def _load_dll(name):
    """加载系统 DLL。

    部分精简版 Python 构建没有 ctypes.Windll，只有 WinDLL（后者在 DLL
    缺失时抛 OSError）。这里做兼容，缺 Windll 时退回 WinDLL。
    """
    loader = getattr(ctypes, "Windll", None) or getattr(ctypes, "WinDLL")
    return loader(name, use_last_error=True)


user32 = _load_dll("user32")
kernel32 = _load_dll("kernel32")

# --------------------------------------------------------------------------
# 进程 DPI 感知
# --------------------------------------------------------------------------
# 必须在任何窗口 API 调用之前设置。否则在 125% / 150% 缩放的显示器上，
# GetWindowRect 返回的是被系统虚拟化过的逻辑坐标，而 mss 抓到的是物理像素，
# 两者对不上，模板匹配会整体偏移一个缩放系数。
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(
        ctypes.c_void_p(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    )
except (AttributeError, OSError):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


# --------------------------------------------------------------------------
# 阻止睡眠 / 屏保
# --------------------------------------------------------------------------
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
ES_AWAYMODE_REQUIRED = 0x00000040


def prevent_sleep(display_on=True):
    """让当前线程持续持有「不要进入睡眠 / 不要关屏保」的状态。

    返回值非 0 表示设置成功。ES_CONTINUOUS 下该状态会一直保持，
    直到线程退出或再次调用本函数改变状态。
    """
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    if display_on:
        flags |= ES_DISPLAY_REQUIRED
    return kernel32.SetThreadExecutionState(flags)


def allow_sleep():
    """释放之前持有的「保持唤醒」状态。"""
    return kernel32.SetThreadExecutionState(ES_CONTINUOUS)


# --------------------------------------------------------------------------
# 鼠标事件注入
# --------------------------------------------------------------------------
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


# SM_* 系统度量
SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


def virtual_desk_rect():
    """整个虚拟桌面（所有显示器并集）的物理像素矩形。"""
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if w <= 0 or h <= 0:
        x, y = 0, 0
        w = user32.GetSystemMetrics(SM_CXSCREEN)
        h = user32.GetSystemMetrics(SM_CYSCREEN)
    return int(x), int(y), int(w), int(h)


def move_cursor(x, y):
    """把鼠标移动到物理像素坐标 (x, y)。

    用 SetCursorPos 而不是 SendInput 的绝对移动：游戏读取光标位置时，
    SetCursorPos 的兼容性最好，且能让悬停态先被游戏处理到。
    """
    return bool(user32.SetCursorPos(int(x), int(y)))


def get_cursor_pos():
    """读取当前鼠标位置（物理像素）。"""
    pt = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        return None
    return (int(pt.x), int(pt.y))


# 注意：本模块**不提供任何发送键盘按键的函数**。
# 之前有过一个 press_key（每轮先按 ESC 归位），但 ESC 会把用户打开的
# 游戏浮窗关掉，导致后面什么都看不到。已彻底删除。
# 本程序只做鼠标点击：右键点图1、右键点图2、左键点图3。


def _send_mouse(flags):
    extra = INPUT(type=INPUT_MOUSE)
    extra.mi.dx = 0
    extra.mi.dy = 0
    extra.mi.mouseData = 0
    extra.mi.dwFlags = flags
    extra.mi.time = 0
    extra.mi.dwExtraInfo = 0
    sent = user32.SendInput(1, ctypes.byref(extra), ctypes.sizeof(INPUT))
    return sent == 1


def mouse_click(button="left"):
    """在当前光标位置发送一次完整点击。"""
    if button == "left":
        down, up = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP
    elif button == "right":
        down, up = 0x0008, 0x0010
    else:
        raise ValueError("unsupported button: %r" % button)
    ok = _send_mouse(down)
    ok = _send_mouse(up) and ok
    return ok


def click_at(x, y, hover_delay=0.22, click_delay=0.06, button="left"):
    """移动到 (x, y) 并点击。

    hover_delay 是刻意留的：有些游戏要等鼠标悬停到按钮上、按钮才变为
    可点击状态（那个「<」号经常是这样）。等一下再点能显著提高成功率。

    button: "left" 或 "right"。
    """
    move_cursor(x, y)
    if hover_delay > 0:
        import time as _t

        _t.sleep(hover_delay)
    mouse_click(button)
    if click_delay > 0:
        import time as _t

        _t.sleep(click_delay)
    return True


# --------------------------------------------------------------------------
# 窗口枚举与操作
# --------------------------------------------------------------------------
WINDOW_ENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
)

SW_RESTORE = 9
SW_SHOW = 5


class WindowInfo:
    __slots__ = ("hwnd", "title", "cls", "rect", "pid")

    def __init__(self, hwnd, title, cls, rect, pid):
        self.hwnd = hwnd
        self.title = title
        self.cls = cls
        self.rect = rect  # (left, top, right, bottom)
        self.pid = pid

    @property
    def width(self):
        return self.rect[2] - self.rect[0]

    @property
    def height(self):
        return self.rect[3] - self.rect[1]

    def __repr__(self):
        return "<Window %s %r %s>" % (self.hwnd, self.title[:30], self.rect)


def get_window_title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def get_window_rect(hwnd):
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def get_window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def is_window_visible(hwnd):
    return bool(user32.IsWindowVisible(hwnd))


def is_window_minimized(hwnd):
    return bool(user32.IsIconic(hwnd))


def enumerate_windows(min_size=(200, 150), visible_only=True):
    """列出所有有标题、尺寸达标的顶层窗口。"""
    found = []

    def callback(hwnd, _lparam):
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        title = get_window_title(hwnd)
        if not title or not title.strip():
            return True
        rect = get_window_rect(hwnd)
        if rect is None:
            return True
        w, h = rect[2] - rect[0], rect[3] - rect[1]
        if w < min_size[0] or h < min_size[1]:
            return True
        found.append(
            WindowInfo(hwnd, title, get_window_class(hwnd), rect, get_window_pid(hwnd))
        )
        return True

    user32.EnumWindows(WINDOW_ENUMPROC(callback), 0)
    return found


def find_window_by_title(keyword, min_size=(200, 150)):
    """按标题关键字模糊查找窗口，优先返回标题匹配度最高、最靠前的那个。"""
    if not keyword:
        return None
    keyword = keyword.strip().lower()
    exact = []
    partial = []
    for info in enumerate_windows(min_size=min_size):
        t = info.title.lower()
        if t == keyword:
            exact.append(info)
        elif keyword in t:
            partial.append(info)
    if exact:
        return exact[0]
    if partial:
        # 优先选标题最短的（最精确的那个），其次选面积大的
        partial.sort(key=lambda i: (len(i.title), -(i.width * i.height)))
        return partial[0]
    return None


def restore_window(hwnd):
    """如果是最小化状态则还原。"""
    if is_window_minimized(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        return True
    return False


def force_foreground(hwnd):
    """把窗口强制切到前台。

    SetForegroundWindow 单独用会被 Windows 的前台锁策略拒绝，
    所以配合 AttachThreadInput 借用前台线程的输入权限来绕过。
    """
    if not user32.IsWindow(hwnd):
        return False

    restore_window(hwnd)

    if user32.GetForegroundWindow() == hwnd:
        return True

    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    target_tid = user32.GetWindowThreadProcessId(hwnd, None)
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0

    attached = False
    try:
        if fg_tid and fg_tid != cur_tid:
            if user32.AttachThreadInput(cur_tid, fg_tid, True):
                attached = True
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)

    # 有时候第一次调用会被吞掉，再补一次
    if user32.GetForegroundWindow() != hwnd:
        user32.SetForegroundWindow(hwnd)

    return user32.GetForegroundWindow() == hwnd


def is_foreground(hwnd):
    return user32.GetForegroundWindow() == hwnd


# --------------------------------------------------------------------------
# 全局热键（紧急停止）
# --------------------------------------------------------------------------
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

HOTKEY_ID = 0xB1E5


def register_hotkey(vk, modifiers=MOD_CONTROL | MOD_ALT, callback=None):
    """注册一个全局热键。返回 (成功?, 需要的消息循环线程)。"""
    if not user32.RegisterHotKey(None, HOTKEY_ID, modifiers | MOD_NOREPEAT, vk):
        return False, None

    stop_flag = {"stop": False}

    def pump():
        msg = wintypes.MSG()
        while not stop_flag["stop"]:
            got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if got in (0, -1):
                break
            if msg.message == WM_HOTKEY:
                if callback:
                    callback()
                else:
                    user32.PostQuitMessage(0)
                    break

    import threading

    th = threading.Thread(target=pump, name="hotkey", daemon=True)
    th.start()
    return True, stop_flag


def unregister_hotkey():
    user32.UnregisterHotKey(None, HOTKEY_ID)


VK_F9 = 0x78
