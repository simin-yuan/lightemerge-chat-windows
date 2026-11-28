# -*- coding: utf-8 -*-
"""PyInstaller 打包配置：一条命令出绿色目录版。

    pip install pyinstaller
    pyinstaller lightemerge.spec -y
    python scripts/slim.py            # 去掉用不到的大件（约 -130 MB）
    python scripts/zip_release.py     # 压成 release 用的 zip

权重不进包（1.4 GB），首次启动自动下载。
"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.getcwd())

a = Analysis(
    [os.path.join(ROOT, "lightemerge_tray.py")],
    pathex=[ROOT],
    binaries=collect_dynamic_libs("onnxruntime") + collect_dynamic_libs("rapidocr_onnxruntime"),
    datas=[(os.path.join(ROOT, "assets"), "assets"),
           (os.path.join(ROOT, "core"), "core"),
           (os.path.join(ROOT, "app"), "app")]
          + collect_data_files("rapidocr_onnxruntime")
          + ([(os.path.join(ROOT, "llama"), "llama")]
             if os.path.isdir(os.path.join(ROOT, "llama")) else []),
    hiddenimports=["core.lite_adapter", "core.local_client", "core.promptfmt", "core.weights",
                   "core.questions_lite", "app.tray_app", "app.overlay", "app.engine",
                   "app.hotkey", "app.win32_utils", "app.weights_dl", "app.ocr", "app.autowatch",
                   "rapidocr_onnxruntime", "onnxruntime"],
    hookspath=[], hookswaitchildren=False, runtime_hooks=[],
    # 这些要么是 Windows 专属的备用 OCR（exe 里已捆 rapidocr），要么是训练/编译期才用的东西
    excludes=["tkinter", "matplotlib", "PIL", "pandas", "scipy", "IPython", "jupyter", "pytest",
              "torchvision", "torchaudio", "onnx", "winsdk",  # 注意：torch.testing 不能排除，transformers 运行期会 import 它
              "torch.utils.tensorboard", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
              "PySide6.QtDesigner", "PySide6.QtSql", "PySide6.QtTest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LightEmerge判断",
          debug=False, strip=False, upx=False, console=False,
          icon=os.path.join(ROOT, "assets", "logo.ico") if os.path.exists(os.path.join(ROOT, "assets", "logo.ico")) else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="LightEmerge判断")
