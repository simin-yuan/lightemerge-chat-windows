# -*- coding: utf-8 -*-
"""轻装版打包：只带 GGUF 引擎 + 离线 OCR，砍掉 torch 全家（约 446 MB）。

出来的包不能再切「原精度 fp32」——因为那份推理栈就是 torch。程序启动时会自己探测：
torch 不在，菜单里就不列这一档，托盘不会假装能切。

    python -m PyInstaller lightemerge-lite.spec --noconfirm --clean
    python scripts/slim.py            # 去 PySide6/cv2 里用不到的大件
    python scripts/zip_release.py v0.4.0
"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.getcwd())

datas = [(os.path.join(ROOT, "assets"), "assets"),
         (os.path.join(ROOT, "core"), "core"),
         (os.path.join(ROOT, "app"), "app")]
datas += collect_data_files("rapidocr_onnxruntime")       # 自带检测/识别模型（约 15 MB）
if os.path.isdir(os.path.join(ROOT, "llama")):
    datas += [(os.path.join(ROOT, "llama"), "llama")]

binaries = collect_dynamic_libs("onnxruntime")            # onnxruntime.dll 等
binaries += collect_dynamic_libs("rapidocr_onnxruntime")

a = Analysis(
    [os.path.join(ROOT, "lightemerge_tray.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=["core.lite_adapter", "core.local_client", "core.promptfmt", "core.weights",
                   "core.questions_lite", "core.gguf_client",
                   "app.tray_app", "app.overlay", "app.engine", "app.hotkey",
                   "app.win32_utils", "app.weights_dl", "app.ocr", "app.autowatch",
                   "rapidocr_onnxruntime", "onnxruntime"],
    hookspath=[], hookswaitchildren=False, runtime_hooks=[],
    excludes=[
        # —— 轻装版的核心取舍：整个 PyTorch 推理栈不进来 ——
        "torch", "torchvision", "torchaudio", "transformers", "tokenizers",
        "safetensors", "hf_xet", "huggingface_hub", "accelerate", "sentencepiece",
        # —— 与主包相同的减重项 ——
        "tkinter", "matplotlib", "pandas", "scipy", "IPython", "jupyter", "pytest",
        "onnx", "winsdk", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
        "PySide6.QtDesigner", "PySide6.QtSql", "PySide6.QtTest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LightEmerge判断",
          debug=False, strip=False, upx=False, console=False,
          icon=os.path.join(ROOT, "assets", "logo.ico") if os.path.exists(os.path.join(ROOT, "assets", "logo.ico")) else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="LightEmerge判断")
