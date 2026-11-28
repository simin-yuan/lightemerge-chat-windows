# -*- coding: utf-8 -*-
r"""用户偏好：只有引擎模式一项，存在 %LOCALAPPDATA%\LightEmerge\settings.json。

为什么不塞注册表：这是绿色包，用户可能整目录搬走/删掉；偏好跟着目录走不如跟着用户走，
而注册表在 U 盘上不存在。一个 json 文件最好解释。
"""
import json, os

DEFAULT = "gguf"           # Q8_0：13 题判定与 fp32 逐题一致（Δp≤0.03），1.0 s/条
MODES = ("gguf", "fast", "fp32")


def _path() -> str:
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "LightEmerge")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "settings.json")


def load() -> dict:
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save(d: dict) -> None:
    try:
        tmp = _path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _path())
    except Exception:
        pass          # 存不下偏好不该让程序起不来


def engine() -> str:
    m = str(load().get("engine") or DEFAULT).lower()
    return m if m in MODES else DEFAULT


def set_engine(mode: str) -> None:
    if mode in MODES:
        d = load()
        d["engine"] = mode
        save(d)


def autowatch() -> bool:
    """自动跟随微信（默认开）。旧配置文件里没有这一项时按默认开，不用用户再点一次。"""
    v = load().get("autowatch")
    return True if v is None else bool(v)


def set_autowatch(on: bool) -> None:
    d = load()
    d["autowatch"] = bool(on)
    save(d)


def dock_mode() -> str:
    """显示位置：sidebar（吸附微信右侧外缘，默认，0 遮挡）或 inline（紧贴最新消息正下方）。"""
    m = str(load().get("dock_mode") or "sidebar").lower()
    return m if m in ("inline", "sidebar") else "sidebar"


def set_dock_mode(mode: str) -> None:
    if mode in ("inline", "sidebar"):
        d = load()
        d["dock_mode"] = mode
        save(d)
