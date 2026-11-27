# -*- coding: utf-8 -*-
"""全局热键：独立线程跑 Win32 消息循环（RegisterHotKey + GetMessage）。

为什么不用 Qt 的 nativeEventFilter：实测 WM_HOTKEY 是线程消息，Qt 的过滤器收不到，
注册成功却永远不触发。这里用 QThread 发信号，跨线程排队投递是安全的。
"""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

user32 = ctypes.windll.user32
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL = 0x0001, 0x0002


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT), ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t), ("time", wintypes.DWORD),
                ("pt_x", ctypes.c_long), ("pt_y", ctypes.c_long)]


class HotkeyThread(QThread):
    """hotkeys: [(id, vk), ...]；触发时发 triggered(id)。"""

    triggered = Signal(int)
    failed = Signal(str)

    def __init__(self, hotkeys, parent=None):
        super().__init__(parent)
        self.hotkeys = hotkeys
        self._registered = []

    def run(self):
        ok_ids = []
        for hid, vk in self.hotkeys:
            if user32.RegisterHotKey(None, hid, MOD_CONTROL | MOD_ALT, vk):
                ok_ids.append(hid)
            else:
                self.failed.emit(f"热键 {hid} 注册失败（可能被别的程序占用）")
        self._registered = ok_ids
        if not ok_ids:
            return
        msg = _MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.triggered.emit(int(msg.wParam))
        for hid in ok_ids:
            user32.UnregisterHotKey(None, hid)

    def stop(self):
        for hid in self._registered:
            user32.UnregisterHotKey(None, hid)
        self.quit()
        self.wait(1200)
