# -*- coding: utf-8 -*-
"""Win32 只读工具：精准识别微信 3.x / 4.x（Weixin.exe / WeChat.exe）、坐标换算、全局热键。
不做任何注入、不读进程内存、不 Hook 微信。
"""
import ctypes
import os
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WECHAT_EXES = {"weixin.exe", "wechat.exe"}
WECHAT_CLASSES = [
    "WeChatMainWndForPC",      # 3.x
    "WeixinMainWnd",           # 4.x
    "Qt51514QWindowIcon",      # 部分 4.x 构建
]

MOD_ALT, MOD_CONTROL = 0x0001, 0x0002
WM_HOTKEY = 0x0312
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_ALREADY_EXISTS = 183


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


_single_mutex = None


def acquire_single_instance(name: str = "Local\\LightEmergeChatWindowsMutex") -> bool:
    """单实例锁：防止用户多次双击托盘程序启动多个副本导致热键冲突。"""
    global _single_mutex
    h = kernel32.CreateMutexW(None, False, name)
    if not h:
        return True
    if ctypes.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(h)
        return False
    _single_mutex = h
    return True


def _hwnd_exe_name(hwnd) -> str:
    """只读查询窗口所属进程的可执行文件名（小写），失败返回空串。"""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(hproc)
    return ""


def _hwnd_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _hwnd_rect(hwnd):
    r = RECT()
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        w, h = r.right - r.left, r.bottom - r.top
        if w > 0 and h > 0:
            return (r.left, r.top, w, h)
    return None


def find_wechat_hwnd():
    """返回微信主窗口句柄（兼容微信 3.x WeChat.exe 与 4.x Weixin.exe）。找不到返回 None。"""
    exe_hits = []
    title_hits = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        rect = _hwnd_rect(hwnd)
        if not rect or rect[2] < 420 or rect[3] < 320:
            return True
        t = _hwnd_title(hwnd)
        if "LightEmerge" in t:
            return True
        exe = _hwnd_exe_name(hwnd)
        area = rect[2] * rect[3]
        if exe in WECHAT_EXES:
            # 优先主窗（标题含微信或面积最大），跳过极小浮层
            prefer = 1 if ("微信" in t or "WeChat" in t or "Weixin" in t) else 0
            exe_hits.append((prefer, area, hwnd))
            return True
        if "微信" in t or "WeChat" in t or "Weixin" in t:
            title_hits.append((area, hwnd))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    if exe_hits:
        exe_hits.sort(reverse=True)
        return exe_hits[0][2]
    for cls in WECHAT_CLASSES:
        h = user32.FindWindowW(cls, None)
        if h and user32.IsWindowVisible(h) and not user32.IsIconic(h):
            rect = _hwnd_rect(h)
            if rect and rect[2] >= 420 and rect[3] >= 320:
                return h
    if title_hits:
        title_hits.sort(reverse=True)
        return title_hits[0][1]
    return None


def is_foreground(hwnd) -> bool:
    """该窗口（或其子窗口）是否为当前前台窗口。"""
    if not hwnd:
        return False
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    if fg == hwnd:
        return True
    return user32.GetAncestor(fg, 2) == hwnd


def is_our_foreground(our_hwnds: set) -> bool:
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    if fg in our_hwnds:
        return True
    return user32.GetAncestor(fg, 2) in our_hwnds


def find_wechat_rect():
    """返回微信主窗口屏幕物理矩形 (x, y, w, h)，找不到返回 None。"""
    h = find_wechat_hwnd()
    return _hwnd_rect(h) if h else None


def physical_to_qt_rect(x: int, y: int, w: int, h: int):
    """将 Win32 物理像素坐标换算为 Qt 逻辑坐标（解决 125%/150%/200% DPI 错位遮挡）。"""
    try:
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.primaryScreen()
        cx, cy = x + w // 2, y + h // 2
        for s in QGuiApplication.screens():
            g = s.geometry()
            dpr = s.devicePixelRatio() or 1.0
            px0, py0 = int(g.x() * dpr), int(g.y() * dpr)
            px1, py1 = px0 + int(g.width() * dpr), py0 + int(g.height() * dpr)
            if px0 <= cx <= px1 and py0 <= cy <= py1:
                scr = s
                break
        dpr = (scr.devicePixelRatio() if scr else 1.0) or 1.0
        return (int(round(x / dpr)), int(round(y / dpr)),
                int(round(w / dpr)), int(round(h / dpr)))
    except Exception:
        return (int(x), int(y), int(w), int(h))


def find_wechat_qt_rect():
    """返回换算后的 Qt 逻辑坐标 (x, y, w, h)，可直接用于 QWidget.move / grabWindow。"""
    r = find_wechat_rect()
    return physical_to_qt_rect(*r) if r else None


def register_hotkey(hotkey_id, vk, mods=MOD_CONTROL | MOD_ALT):
    """注册全局热键；冲突（别的程序占了）时返回 False。"""
    return bool(user32.RegisterHotKey(None, hotkey_id, mods, vk))


def unregister_hotkey(hotkey_id):
    user32.UnregisterHotKey(None, hotkey_id)


def screen_size():
    return (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))


def work_area():
    """主屏可用区域（Qt 逻辑像素，不含任务栏），返回 (x, y, w, h)。"""
    try:
        from PySide6.QtGui import QGuiApplication
        g = QGuiApplication.primaryScreen().availableGeometry()
        return (g.x(), g.y(), g.width(), g.height())
    except Exception:
        r = RECT()
        if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
        w, h = screen_size()
        return (0, 0, w, h)
