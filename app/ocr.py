# -*- coding: utf-8 -*-
"""离线截屏 OCR：抓微信窗口区域 → 本地 OCR。没装 OCR 引擎就明确说没装，不假装。"""
import os


def engine_available():
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return "rapidocr"
    except Exception:
        pass
    try:
        import winsdk.windows.media.ocr  # noqa: F401
        return "winsdk"
    except Exception:
        return None


def grab_screen_rect(x, y, w, h):
    """截一块屏幕，返回 QPixmap（主屏坐标）。"""
    from PySide6.QtGui import QGuiApplication
    scr = QGuiApplication.primaryScreen()
    for s in QGuiApplication.screens():
        if s.geometry().contains(x + w // 2, y + h // 2):
            scr = s; break
    g = scr.geometry()
    return scr.grabWindow(0, int(x - g.x()), int(y - g.y()), int(w), int(h))


def text_from_pixmap(pm):
    """OCR 一张 QPixmap，返回纯文本；没装引擎返回 None。"""
    if engine_available() is None:
        return None
    tmp = os.path.join(os.environ.get("TEMP", "."), "le_ocr.png")
    pm.save(tmp, "PNG")
    return text_from_file(tmp)


def text_from_file(tmp):
    """OCR 一个已经落盘的图片文件（自动跟随走这条：图像在后台线程里存好再识别）。"""
    eng = engine_available()
    if eng is None:
        return None
    if eng == "rapidocr":
        from rapidocr_onnxruntime import RapidOCR
        out, _ = RapidOCR()(tmp)
        if not out:
            return ""
        return "\n".join(x[1] for x in out)
    # winsdk：Windows 自带 OCR，要求系统装了中文语言包
    import asyncio
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.graphics.imaging import BitmapDecoder
    from winsdk.windows.storage import StorageFile, FileAccessMode

    async def run():
        f = await StorageFile.get_file_from_path_async(tmp)
        s = await f.open_async(FileAccessMode.READ)
        dec = await BitmapDecoder.create_async(s)
        bmp = await dec.get_software_bitmap_async()
        eng_ = OcrEngine.try_create_from_user_profile_languages()
        if eng_ is None:
            return None
        res = await eng_.recognize_async(bmp)
        return "\n".join(line.text for line in res.lines)
    return asyncio.run(run())


def wechat_text():
    """抓微信主窗右侧聊天区并 OCR。窗口找不到返回 (None, '没找到微信窗口')。"""
    from app.win32_utils import find_wechat_rect
    r = find_wechat_rect()
    if not r:
        return None, "没找到微信窗口"
    x, y, w, h = r
    # 聊天内容在窗口右半边，去掉标题栏与输入框
    cw = int(w * 0.66); ch = int(h * 0.72)
    pm = grab_screen_rect(x + w - cw, y + int(h * 0.10), cw, ch)
    t = text_from_pixmap(pm)
    if t is None:
        return None, "没装离线 OCR：pip install rapidocr-onnxruntime，或直接用 Ctrl+Alt+J 复制后判断"
    t = (t or "").strip()
    return (t, None) if t else (None, "没能从微信窗口里认出文字")
