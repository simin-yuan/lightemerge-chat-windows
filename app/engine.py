# -*- coding: utf-8 -*-
"""推理线程：模型只在工作线程里加载，UI 永不阻塞。支持切换 dtype（重载权重）。"""
import os
import threading

from PySide6.QtCore import QThread, Signal


class Engine(QThread):
    ready = Signal(float)      # 加载耗时（秒）
    loading = Signal(str)      # 加载进度文案（给状态气泡用）
    failed = Signal(str)
    result = Signal(dict)
    started_one = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = []
        self._lock = threading.Lock()
        self._loaded = False
        self.dtype = os.environ.get("LE_DTYPE", "fp32")

    # ---------- 外部接口 ----------
    def submit(self, text, relation):
        with self._lock:
            self._queue.append((text, relation))
        if not self.isRunning():
            self.start()

    def set_dtype(self, dtype):
        """切 fp32 / bf16：清掉已加载的模型，下一次判断重新加载。"""
        if dtype == self.dtype:
            return
        self.dtype = dtype
        os.environ["LE_DTYPE"] = dtype
        self._loaded = False
        try:
            from core import local_client
            local_client._tok = None
            local_client._model = None
        except Exception:
            pass

    # ---------- 线程体 ----------
    def run(self):
        import time
        try:
            from core import local_client
            if not self._loaded:
                self.loading.emit(f"正在加载模型（{self.dtype}，首次约 30 秒）…")
                t = time.time()
                local_client._load()
                self._loaded = True
                self.ready.emit(time.time() - t)
                self.loading.emit("")
            from core.lite_adapter import analyze
        except Exception as e:
            self.failed.emit(f"加载模型失败：{type(e).__name__}: {e}")
            return

        while True:
            with self._lock:
                if not self._queue:
                    return
                text, rel = self._queue.pop(0)
            self.started_one.emit(text[:24])
            try:
                r = analyze([("her", text)], rel)
                r["_text"] = text
                self.result.emit(r)
            except Exception as e:
                self.failed.emit(f"{type(e).__name__}: {e}")
