# -*- coding: utf-8 -*-
"""打包后减脂：删掉确认用不到的大件，然后必须跑一次 --selftest 验证没删错。

每一行都写明「为什么可以删」。删不掉或删了会崩的，不许进这张表——
为了体积数字好看把功能砍掉的减脂，是拿用户的崩溃换自己的截图。
"""
import os
import shutil
import sys

DIST = os.path.join("dist", "LightEmerge判断", "_internal")

# 相对 _internal 的路径，允许 glob
REMOVE = [
    # 软件 OpenGL 兜底实现（20 MB）。只在没装显卡驱动的机器上被 Qt 用到；本程序只用窗口和文字，不碰 3D。
    "PySide6/opengl32sw.dll",
    # Qt 自带的多语言翻译（7 MB）。界面文案全是我们自己写的中文，不读 Qt 的 .qm。
    "PySide6/translations",
    # QML / Quick / PDF / Designer：本程序只用 QWidget，这几个模块一行都没 import。
    "PySide6/Qt6Qml.dll", "PySide6/Qt6Quick.dll", "PySide6/Qt6QuickControls2.dll",
    "PySide6/Qt6QuickTemplates2.dll", "PySide6/Qt6QuickWidgets.dll", "PySide6/Qt6QmlModels.dll",
    "PySide6/Qt6Pdf.dll", "PySide6/Qt6Designer.dll", "PySide6/Qt6Sql.dll",
    # OpenCV 的视频编解码（40 MB）。OCR 只吃静态图，不读视频。
    "cv2/opencv_videoio_ffmpeg*.dll",
    # 注意：torch/testing 千万别删。看着是测试集，实际 transformers 运行期会间接 import 它，
    # 删了打包版直接 ModuleNotFoundError: No module named 'torch.testing'（2026-11-28 实测踩过）。
]


def main():
    if not os.path.isdir(DIST):
        sys.exit(f"找不到 {DIST}，先跑 pyinstaller lightemerge.spec -y")
    import glob
    before = sum(os.path.getsize(os.path.join(dp, f))
                 for dp, _, fs in os.walk(DIST) for f in fs)
    removed = []
    for pat in REMOVE:
        for p in glob.glob(os.path.join(DIST, pat.replace("/", os.sep))):
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                removed.append(os.path.relpath(p, DIST))
            except OSError as e:
                print(f"  跳过 {p}: {e}")
    # 再清一层：__pycache__/*.pyc。它们跟同目录的 .py 完全重复，
    # 而且 .pyc 里嵌着构建机的绝对路径（E:\\时晴\\...），发给用户等于顺手公开你的目录结构。
    for dp, dns, fns in os.walk(DIST, topdown=False):
        for d in list(dns):
            if d == "__pycache__":
                shutil.rmtree(os.path.join(dp, d), ignore_errors=True)
                removed.append(os.path.relpath(os.path.join(dp, d), DIST))
        for f in fns:
            if f.endswith((".pyc", ".pyo")):
                try:
                    os.remove(os.path.join(dp, f))
                    removed.append(os.path.relpath(os.path.join(dp, f), DIST))
                except OSError:
                    pass
    after = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fs in os.walk(DIST) for f in fs)
    print(f"删掉 {len(removed)} 项：")
    for r in removed:
        print("  -", r)
    print(f"体积 {before/2**20:.0f} MB → {after/2**20:.0f} MB（省 {(before-after)/2**20:.0f} MB）")
    print("下一步必须跑：dist\\\\LightEmerge判断\\\\LightEmerge判断.exe --selftest")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    main()
