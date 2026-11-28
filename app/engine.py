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
        try:
            from core import lite_adapter
            self.engine_name = getattr(lite_adapter, "ENGINE", "fp32")
        except Exception:
            self.engine_name = "fp32"
        # 轻装版没打 torch：fp32 这一档不存在。启动时就换成 gguf，别等用户按下热键才炸。
        from core.local_client import fp32_available
        self.has_fp32 = fp32_available()
        if self.engine_name == "fp32" and not self.has_fp32:
            try:
                from core import lite_adapter
                self.engine_name = lite_adapter.apply_engine("gguf")
            except Exception:
                pass

    # ---------- 外部接口 ----------
    def submit(self, text, relation, snippet="", manual_clip=False):
        with self._lock:
            # 队列只保留最新一条，避免消息连发时积压旧判断
            self._queue = [(text, relation, snippet, manual_clip)]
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

    def set_engine(self, mode):
        """切引擎（gguf4 / gguf12 / fp32）：卸掉旧后端、清掉已加载模型，下一次判断重建。

        托盘那条路进来；切换在后台做，失败就回落 fp32 并把原因交给 UI，绝不静默。
        """
        try:
            from core import lite_adapter, local_client
            local_client._tok = None
            local_client._model = None
            self._loaded = False
            self.engine_name = lite_adapter.apply_engine(mode)
            return self.engine_name
        except Exception as e:
            self.engine_name = "fp32"
            self.failed.emit(f"切换引擎失败，已回落 fp32：{type(e).__name__}: {e}")
            return "fp32"

    # ---------- 线程体 ----------
    def run(self):
        import time
        if self.engine_name == "fp32" and not self.has_fp32:
            self.failed.emit("这是轻装版，不含原精度（fp32）引擎：先把 Q8_0 权重放好，"
                             "或改用完整版；托盘菜单里的三档只有前两档可用。")
            return
        try:
            from core import local_client
            if self.engine_name == "gguf":
                from core import gguf_client
                gguf_client.ensure_server()      # 先起服务，加载失败的报错才落在"加载"阶段
            if not self._loaded:
                if self.engine_name == "gguf":
                    self.loading.emit("正在启动 GGUF 服务（首次约 3 秒）…")
                else:
                    self.loading.emit(f"正在加载模型（{self.dtype}，首次约 30 秒）…")
                t = time.time()
                if self.engine_name == "gguf":
                    gguf_client.ensure_server()   # 服务已起，不需要 torch 权重
                else:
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
                text, rel, snippet, manual_clip = self._queue.pop(0)
            self.started_one.emit(text[:24])
            try:
                r = analyze([("her", text)], rel)
                r["_text"] = text
                r["_snippet"] = snippet or text.splitlines()[-1].strip()
                r["_manual_clip"] = manual_clip
                self.result.emit(r)
            except Exception as e:
                self.failed.emit(f"{type(e).__name__}: {e}")
