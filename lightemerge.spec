# -*- coding: utf-8 -*-
"""PyInstaller 打包配置：一条命令出绿色目录版（torch 体积大，别指望单文件）。

    pip install pyinstaller
    pyinstaller lightemerge.spec -y

产物：dist/LightEmerge判断/ ，双击 LightEmerge判断.exe 即可。
权重不进包（1.6 GB），首次启动自动下载。
"""
import os, sys

ROOT = os.path.abspath(os.getcwd())

a = Analysis(
    [os.path.join(ROOT, "lightemerge_tray.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "assets"), "assets"),
           (os.path.join(ROOT, "core"), "core"),
           (os.path.join(ROOT, "app"), "app")],
    hiddenimports=["core.lite_adapter", "core.local_client", "core.promptfmt", "core.weights",
                   "core.questions_lite", "app.tray_app", "app.overlay", "app.engine"],
    hookspath=[], hookswaitchildren=False, runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PIL", "pandas", "scipy", "IPython", "jupyter", "pytest",
              "torchvision", "torchaudio", "onnx", "onnxruntime"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LightEmerge判断",
          debug=False, strip=False, upx=False, console=False,
          icon=os.path.join(ROOT, "assets", "logo.ico") if os.path.exists(os.path.join(ROOT, "assets", "logo.ico")) else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="LightEmerge判断")
