# -*- coding: utf-8 -*-
"""推理线程：模型只在工作线程里加载，UI 永不阻塞。"""
from PySide6.QtCore import QThread, Signal


class Engine(QThread):
    ready = Signal(float)      # 加载耗时（秒）
    failed = Signal(str)
    result = Signal(dict)
    started_one = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = []
        self._lock = __import__("threading").Lock()
        self._loaded = False

    def submit(self, text, relation):
        with self._lock:
            self._queue.append((text, relation))
        if not self.isRunning():
            self.start()

    def run(self):
        import time
        try:
            from core import local_client
            if not self._loaded:
                t = time.time(); local_client._load(); self._loaded = True
                self.ready.emit(time.time() - t)
            from core.lite_adapter import analyze
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")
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
