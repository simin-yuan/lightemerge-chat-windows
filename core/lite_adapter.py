# -*- coding: utf-8 -*-
"""本地引擎：一次前向出结论，零句级关键词规则。

2026-11-28 实测结论（见 docs/验收-2pass.md）：
  - 意图 6 选 1 是这枚 0.8B 唯一稳的一层；
  - 另加一道「是否涉及敏感/利益/风险，需谨慎对待」的是非题，p_yes 全挤在 0.35–0.51，
    对绿/黄/红没有分辨力 —— 三色灯是假精确，已撤掉；
  - 现在只保留一个真判断：诈骗报警（红灯）。命中「异常套路风险」才亮，其余不亮。
  - 动作由「意图类别 -> 动作」六行常量表给，按类别不按词。意图错，动作跟着错：
    这一点在界面上如实呈现，不用规则去盖。
"""
from __future__ import annotations

import os

from core import questions as _q
from core import local_client            # 走模块属性 _one，才能被 GGUF 后端热替换
from core.questions_lite import LITE_QUESTIONS

# 意图 -> 建议动作。六行常量，按类别，不按词。
ACTION_BY_INTENT = {
    "推进正事": "积极推进",
    "试探诉求": "积极推进",
    "情感倾诉": "先安抚共情",
    "轻松闲聊": "轻松接梗",
    "施压推脱": "缓一缓观望",
    "异常套路风险": "警惕核实",
}


def _probs(state: str, q: dict) -> dict:
    labels, probs, _n = local_client._one(state, q)
    return {str(k): float(v) for k, v in zip(labels, probs)}


def _top(state: str, q: dict):
    pr = _probs(state, q)
    label = max(pr, key=pr.get)
    return label, float(pr[label])


def analyze(messages: list, relationship: str, reply_to: str | None = None) -> dict:
    """一次前向：意图 6 选 1。红灯只由「异常套路风险」触发。"""
    state = local_client._state_text(_q.build_state(messages, relationship, reply_to=reply_to))
    intent, p_intent = _top(state, LITE_QUESTIONS["intent"])

    red = intent == "异常套路风险"
    action = ACTION_BY_INTENT.get(intent, "积极推进")

    answers = {
        "true_intent": {"type": "choice", "choice": intent, "confidence": p_intent,
                        "probabilities": {intent: p_intent}},
        "danger_level": {"type": "score", "score": 9 if red else 0,
                         "choice": "红灯" if red else "", "scam_alert": red},
        "best_action": {"type": "choice", "choice": action, "confidence": p_intent,
                        "probabilities": {action: p_intent}},
    }
    return {
        "candidates": [], "best_index": 0, "best_reply": None,
        "scores": [0.0, 0.0, 0.0], "answers": answers,
        "usage": {"input_tokens": 0, "output_tokens": 0},
        "reply_to": reply_to, "draft_skipped": True, "engine": "lite1pass",
        "scam_alert": red,
    }


# 可选后端：LE_ENGINE=gguf 时把推理交给 llama.cpp（迁移说明见 core/gguf_client.py）。
# 不设这个变量就完全不碰它，默认仍是 fp32。
if os.environ.get("LE_ENGINE", "").lower() == "gguf":
    try:
        from core import gguf_client

        if not gguf_client.install():
            print("[lite_adapter] LE_ENGINE=gguf 但 GGUF 后端不可用，回退 fp32")
    except Exception as _e:      # 后端起不来不能连累主流程
        print(f"[lite_adapter] GGUF 后端加载失败，回退 fp32：{_e!r}")
