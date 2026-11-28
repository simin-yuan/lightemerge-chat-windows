# -*- coding: utf-8 -*-
"""自动跟随微信：仅微信在前台时监测最新聊天区变化，变化后触发本地 OCR + 判断。

严格避开底部判断条所在区域，杜绝自身刷新触发死循环。
全部只读屏幕像素：不注入微信、不读进程内存、不 Hook 任何接口。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from app.win32_utils import find_wechat_hwnd, find_wechat_qt_rect, is_foreground

THUMB_W, THUMB_H = 160, 90
DIFF_THRESHOLD = 1.6              # 微信聊天区有新气泡出现时的平均像素变化阈值
POLL_MS = 1600
CONFIRM_MS = 450


def _thumb(img):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage
    if not isinstance(img, QImage):
        img = img.toImage()
    small = img.scaled(QSize(THUMB_W, THUMB_H), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    small = small.convertToFormat(QImage.Format.Format_Grayscale8)
    stride = small.bytesPerLine()
    raw = bytes(small.constBits())
    return raw, stride, small.width(), small.height(), small


def _mean_abs_diff(a, b) -> float:
    stride_a, w, h = a[1], a[2], a[3]
    stride_b = b[1]
    na, nb = a[0], b[0]
    if stride_a == w and stride_b == w:
        total = 0
        for i in range(w * h):
            d = na[i] - nb[i]
            total += d if d >= 0 else -d
        return total / (w * h)
    total, n = 0, 0
    for y in range(h):
        row_a = na[y * stride_a: y * stride_a + w]
        row_b = nb[y * stride_b: y * stride_b + w]
        for i in range(w):
            d = row_a[i] - row_b[i]
            total += d if d >= 0 else -d
            n += 1
    return total / max(1, n)


class AutoWatch(QObject):
    """微信前台 + 最新聊天区变化 → 发 changed(QImage)。"""

    changed = Signal(object)          # QImage
    ticked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._confirm = QTimer(self)
        self._confirm.setSingleShot(True)
        self._confirm.setInterval(CONFIRM_MS)
        self._confirm.timeout.connect(self._fire)
        self._last = None
        self._pending = None
        self._last_fire = 0.0
        self._cooldown = 3.5
        self._running = False
        self._misses = 0
        self._first_seen_fired = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._last = None
        self._first_seen_fired = False
        self._timer.start()

    def stop(self):
        self._running = False
        self._timer.stop()
        self._confirm.stop()
        self._last = None
        self._pending = None

    def _grab_chat(self):
        hwnd = find_wechat_hwnd()
        if not hwnd or not is_foreground(hwnd):
            self._misses += 1
            if self._misses == 8:
                self.ticked.emit("微信不在前台，自动判断待机中")
                self._misses = 0
            return None
        self._misses = 0
        r = find_wechat_qt_rect()
        if not r:
            return None
        from app import ocr as ocr_mod
        cx, cy, cw, ch = ocr_mod.wechat_chat_capture_rect(r)
        pm = ocr_mod.grab_screen_rect(cx, cy, cw, ch)
        if pm.isNull():
            return None
        return pm.toImage()

    def _poll(self):
        if not self._running:
            return
        img = self._grab_chat()
        if img is None:
            self._last = None
            return
        t = _thumb(img)
        if self._last is None:
            self._last = t
            # 首次看到微信在前台时，自动立即读一次当前最新消息，让用户打开微信马上看到效果
            if not self._first_seen_fired:
                self._first_seen_fired = True
                self._last_fire = time.time()
                self.changed.emit(img)
            return
        if _mean_abs_diff(t, self._last) < DIFF_THRESHOLD:
            return
        self._pending = img
        self._confirm.start()

    def _fire(self):
        if not self._running:
            return
        now = time.time()
        if now - self._last_fire < self._cooldown:
            return
        img = self._grab_chat()
        if img is None or self._pending is None:
            return
        t = _thumb(img)
        if self._last is not None and _mean_abs_diff(t, self._last) < DIFF_THRESHOLD:
            self._pending = None
            return
        self._last = t
        self._pending = None
        self._last_fire = now
        self.changed.emit(img)
