# -*- coding: utf-8 -*-
"""Win32 只读工具：找微信窗口、注册全局热键。不做任何注入、不读进程内存。"""
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32

WEIGHT_CLASSES = [  # 常见微信主窗口类名，逐个试，命中即用
    "WeChatMainWndForPC",      # 3.x
    "WeixinMainWnd",           # 4.x
    "Qt51514QWindowIcon",      # 部分 4.x 构建
]

MOD_ALT, MOD_CONTROL = 0x0001, 0x0002
WM_HOTKEY = 0x0312


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _by_title():
    """类名对不上时按标题兜底：找可见、够大的顶层窗口，标题含「微信」或 WeChat。"""
    hits = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        t = buf.value
        if ("微信" in t or "WeChat" in t or "Weixin" in t) and "LightEmerge" not in t:
            r = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                w, h = r.right - r.left, r.bottom - r.top
                if w > 400 and h > 300:
                    hits.append((r.left, r.top, w, h))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return hits[0] if hits else None


def _first_visible(cands):
    for hwnd in cands:
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            return hwnd
    return None


def find_wechat_hwnd():
    """返回微信主窗口句柄；找不到返回 None。类名优先，标题兜底。"""
    cands = []
    for cls in WEIGHT_CLASSES:
        h = user32.FindWindowW(cls, None)
        if h:
            cands.append(h)
    h = _first_visible(cands)
    if h:
        return h
    hits = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        t = buf.value
        if ("微信" in t or "WeChat" in t or "Weixin" in t) and "LightEmerge" not in t:
            r = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)) and (r.right - r.left) > 400:
                hits.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return hits[0] if hits else None


def is_foreground(hwnd) -> bool:
    """该窗口是不是当前前台窗口（含它的子窗口在前台的情况）。"""
    if not hwnd:
        return False
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    if fg == hwnd:
        return True
    return user32.GetAncestor(fg, 2) == hwnd      # GA_ROOT


def find_wechat_rect():
    """返回微信主窗口屏幕矩形 (x, y, w, h)，找不到返回 None。"""
    for cls in WEIGHT_CLASSES:
        hwnd = user32.FindWindowW(cls, None)
        if hwnd and user32.IsWindowVisible(hwnd):
            r = RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                w, h = r.right - r.left, r.bottom - r.top
                if w > 200 and h > 200:
                    return (r.left, r.top, w, h)
    return _by_title()


def register_hotkey(hotkey_id, vk, mods=MOD_CONTROL | MOD_ALT):
    """注册全局热键；冲突（别的程序占了）时返回 False。"""
    return bool(user32.RegisterHotKey(None, hotkey_id, mods, vk))


def unregister_hotkey(hotkey_id):
    user32.UnregisterHotKey(None, hotkey_id)


def screen_size():
    return (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))


def work_area():
    """主屏可用区域（不含任务栏），返回 (x, y, w, h)。"""
    r = RECT()
    if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    w, h = screen_size()
    return (0, 0, w, h)
