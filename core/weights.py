# -*- coding: utf-8 -*-
"""找权重。零配置：陌生人解压后把权重放进 models/ 就能用，老用户把路径设成 LE_MODEL_DIR 也行。

顺序（第一个「看起来完整」的目录胜出）：
  1. 环境变量 LE_MODEL_DIR
  2. <repo>/models/lightemerge-decide-0.8b        ← 分发包里就放这儿
  3. <repo>/../data/models/lightemerge-decide-0.8b-trackA-v1   ← 本机 trackA 合并权重
  4. <repo>/../data/models/lightemerge-decide-0.8b-v1.0        ← 本机 v1.0

「完整」= 目录里有 config.json + model.safetensors，且 safetensors 不小于 1.4GB。
之所以要卡大小：拉一半断掉的权重目录长得跟好的一模一样，load 时才炸成一堆矩阵尺寸错误，
报错根本读不出人话。这一条是踩过的，不是想出来的。
"""
from __future__ import annotations

import os
from pathlib import Path

MIN_WEIGHT_BYTES = 1_400_000_000


def _ok(d: Path) -> bool:
    cfg = d / "config.json"
    w = d / "model.safetensors"
    try:
        return cfg.is_file() and w.is_file() and w.stat().st_size >= MIN_WEIGHT_BYTES
    except OSError:
        return False


def candidates(root: Path | None = None) -> list[Path]:
    root = root or Path(__file__).resolve().parent.parent
    out = []
    env = os.environ.get("LE_MODEL_DIR")
    if env:
        out.append(Path(env))
    out += [
        root / "models" / "lightemerge-decide-0.8b",
        root.parent / "data" / "models" / "lightemerge-decide-0.8b-v1.0",
        # trackA-v1 排在 v1.0 后面，不是笔误：实测它在中文短题上输出饱和
        # （防骗/闲聊/乱码全给 0.99–1.00），概率条失去意义。要用它得显式设 LE_MODEL_DIR。
        root.parent / "data" / "models" / "lightemerge-decide-0.8b-trackA-v1",
    ]
    return out


def find(root: Path | None = None) -> Path:
    for d in candidates(root):
        if _ok(d):
            return d
    tried = "\n  ".join(str(d) for d in candidates(root))
    raise FileNotFoundError(
        "找不到 LightEmerge 权重。试过这些位置：\n  " + tried +
        "\n把权重目录（含 config.json 和 model.safetensors）放进 models/lightemerge-decide-0.8b，"
        "或者设环境变量 LE_MODEL_DIR 指向它。"
    )
