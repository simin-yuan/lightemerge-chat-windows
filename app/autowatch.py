# -*- coding: utf-8 -*-
"""自动跟随微信：只在微信是前台窗口时才看，而且只在画面真的变了才去 OCR。

为什么这样切三刀：
1. 只有前台才看 —— 后台窗口一直在动（视频号、群公告滚动），盯着它等于白烧 CPU；
2. 先比缩略图、后 OCR —— OCR 一次约 0.4–0.8 秒，2 秒一跑就是几十个点的 CPU；
   缩到 160×90 灰度比一次约 1 ms，没新消息时几乎量不出来；
3. 变了再等半秒复看一次 —— 滚动、输入法候选、表情动画都会造成瞬时差异，
   立刻 OCR 会把聊天区截在半截上，判出来的东西是错的。两次都变才算真变化。

全部只读屏幕像素：不注入微信、不读进程内存、不 Hook 任何接口。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from app.win32_utils import find_wechat_hwnd, find_wechat_rect, is_foreground

THUMB_W, THUMB_H = 160, 90        # 缩略图尺寸：够大到能看出"有字变多"，小到比一次不心疼
DIFF_THRESHOLD = 2.0              # 平均每像素灰度差（0–255），低于这个算没变
POLL_MS = 2000                    # 轮询间隔
CONFIRM_MS = 500                  # 变了之后的复看延迟


def _thumb(img):
    """QPixmap/QImage → (灰度字节, 宽, 高)。不带 Qt 依赖的纯计算，方便单测。"""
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
    if stride_a == w and stride_b == w:           # 大多数情况下没有行尾填充
        total = 0
        for i in range(w * h):
            d = na[i] - nb[i]
            total += d if d >= 0 else -d
        return total / (w * h)
    # 有填充：逐行比，跳过填充字节，慢一点但正确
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
    """微信前台 + 画面变化 → 发 changed(QImage)。

    用法：构造后 start()；托盘菜单里暂停就是 stop()。changed 里给出的是**已经裁好的
    聊天区图像**，调用方直接丢给 OCR 即可。
    """

    changed = Signal(object)          # QImage
    ticked = Signal(str)              # 状态文案（给托盘 tooltip / 日志用，别刷屏）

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
        self._cooldown = 4.0          # 判完至少歇 4 秒，避免连续消息把人刷爆
        self._running = False
        self._misses = 0

    # ---------- 生命周期 ----------
    @property
    def running(self) -> bool:
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._last = None
        self._timer.start()

    def stop(self):
        self._running = False
        self._timer.stop()
        self._confirm.stop()
        self._last = None
        self._pending = None

    # ---------- 内部 ----------
    def _grab_chat(self):
        """截微信聊天区，返回 QImage；窗口不在或不可见返回 None。"""
        hwnd = find_wechat_hwnd()
        if not hwnd or not is_foreground(hwnd):
            self._misses += 1
            if self._misses == 6:          # 约 12 秒提醒一次，不刷日志
                self.ticked.emit("微信不在前台，自动判断待机中")
                self._misses = 0
            return None
        self._misses = 0
        r = find_wechat_rect()
        if not r:
            return None
        x, y, w, h = r
        # 与手动抓屏同一块区域：右 66% 宽 × 72% 高，去掉标题栏与输入框
        cw, ch = int(w * 0.66), int(h * 0.72)
        from app import ocr as ocr_mod
        pm = ocr_mod.grab_screen_rect(x + w - cw, y + int(h * 0.10), cw, ch)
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
            self._last = t                  # 第一帧只建基线，不判
            return
        if _mean_abs_diff(t, self._last) < DIFF_THRESHOLD:
            return
        self._pending = img                 # 先记住这一帧，半秒后复看
        self._confirm.start()

    def _fire(self):
        """复看：还变着才算真新消息。"""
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
        # 不放大：rapidocr 在原始分辨率上就够准，放大 3 倍只会把单次 OCR 拖到 2 秒
        self.changed.emit(img)
