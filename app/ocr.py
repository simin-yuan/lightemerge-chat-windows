# -*- coding: utf-8 -*-
"""离线截屏 OCR：聚焦微信最新聊天区 → 本地 RapidOCR（单例缓存）→ 清洗时间戳与系统噪声。"""
import os
import re

_OCR_SINGLETON = None

# 常见微信系统噪声行（时间戳、撤回提示、群提示等），不该送进决策模型
_NOISE_PATTERNS = [
    re.compile(r"^\d{1,2}:\d{2}$"),
    re.compile(r"^(昨天|前天|今天|星期[一二三四五六日天]|周[一二三四五六日天])\s*\d{0,2}:?\d{0,2}$"),
    re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日.*$"),
    re.compile(r"^\d{1,2}月\d{1,2}日.*$"),
    re.compile(r"撤回了一条消息"),
    re.compile(r"拍了拍"),
    re.compile(r"以下为新消息"),
    re.compile(r"邀请.+加入了群聊"),
    re.compile(r"通过扫描二维码加入群聊"),
    re.compile(r"开启了朋友验证"),
    re.compile(r"^[\W_]{1,3}$"),
]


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


def _get_rapidocr():
    global _OCR_SINGLETON
    if _OCR_SINGLETON is None:
        from rapidocr_onnxruntime import RapidOCR
        _OCR_SINGLETON = RapidOCR()
    return _OCR_SINGLETON


def grab_screen_rect(x, y, w, h):
    """按 Qt 逻辑坐标截一块屏幕，返回 QPixmap。"""
    from PySide6.QtGui import QGuiApplication
    scr = QGuiApplication.primaryScreen()
    cx, cy = x + w // 2, y + h // 2
    for s in QGuiApplication.screens():
        if s.geometry().contains(int(cx), int(cy)):
            scr = s
            break
    g = scr.geometry()
    return scr.grabWindow(0, int(x - g.x()), int(y - g.y()), int(w), int(h))


def clean_chat_text(raw: str, max_lines: int = 4, max_chars: int = 360) -> tuple[str, str]:
    """清洗 OCR 原文：去时间戳/撤回提示/单字图像噪点，只保留最底部最新几句对话。

    返回 (喂给模型的干净上下文, 给界面显示的最新一句话摘要)。
    """
    if not raw:
        return "", ""
    lines = []
    for ln in raw.splitlines():
        s = re.sub(r"\s+", " ", ln).strip()
        if len(s) < 2:
            continue
        if any(p.search(s) for p in _NOISE_PATTERNS):
            continue
        # 去掉纯数字/无意义符号串
        if re.fullmatch(r"[\d\s\-:/.()（）]+", s):
            continue
        lines.append(s)
    if not lines:
        return "", ""
    recent = lines[-max_lines:]
    text = "\n".join(recent)
    if len(text) > max_chars:
        text = text[-max_chars:]
    # 最新一句话（跳过看起来像纯英文短昵称的前一行，优先取最后一行实话）
    latest = recent[-1]
    if len(latest) < 4 and len(recent) >= 2:
        latest = recent[-2] + " " + latest
    return text, latest


def text_from_pixmap(pm):
    """OCR 一张 QPixmap，返回纯文本；没装引擎返回 None。"""
    if engine_available() is None:
        return None
    tmp = os.path.join(os.environ.get("TEMP", "."), "le_ocr.png")
    pm.save(tmp, "PNG")
    return text_from_file(tmp)


def text_from_file(tmp):
    """OCR 一个已落盘的图片文件，返回纯文本；没装引擎返回 None。"""
    eng = engine_available()
    if eng is None:
        return None
    if eng == "rapidocr":
        out, _ = _get_rapidocr()(tmp)
        if not out:
            return ""
        return "\n".join(x[1] for x in out)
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


# 兼容旧调用名
text_from_pixmap_file = text_from_file


def wechat_chat_capture_rect(wx_rect):
    """计算微信聊天区「最新消息区」截屏矩形（严格避开左侧列表、顶部标题与底部输入栏/判断条）。"""
    x, y, w, h = wx_rect
    # 微信左侧头像+会话列表约占 31% 宽；聊天消息区在右侧 67%
    cx = x + int(w * 0.32)
    cw = max(180, int(w * 0.66))
    # 聚焦下半部最新 2–4 条消息（y: 26%..69%），既避开顶部历史图片噪声，也避开底部判断条与输入框
    cy = y + int(h * 0.26)
    ch = max(120, int(h * 0.43))
    return (cx, cy, cw, ch)


def wechat_text():
    """抓微信主窗最新聊天区并 OCR + 清洗。返回 (清洗后文本, 最新一句摘要, 错误文案)。"""
    from app.win32_utils import find_wechat_qt_rect
    r = find_wechat_qt_rect()
    if not r:
        return None, "", "没找到打开的微信窗口"
    cx, cy, cw, ch = wechat_chat_capture_rect(r)
    pm = grab_screen_rect(cx, cy, cw, ch)
    raw = text_from_pixmap(pm)
    if raw is None:
        return None, "", "没装离线 OCR，可用 Ctrl+Alt+J 复制后判断"
    clean, latest = clean_chat_text(raw)
    if not clean:
        return None, "", "当前聊天区没识别到新文字"
    return clean, latest, None
