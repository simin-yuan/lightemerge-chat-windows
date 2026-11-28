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
    """一次前向：意图 6 选 1，保留完整 6 类校准概率分布。红灯只由「异常套路风险」触发。"""
    state = local_client._state_text(_q.build_state(messages, relationship, reply_to=reply_to))
    all_probs = _probs(state, LITE_QUESTIONS["intent"])
    ranked = sorted(all_probs.items(), key=lambda kv: kv[1], reverse=True)
    intent, p_intent = ranked[0][0], float(ranked[0][1])

    red = intent == "异常套路风险"
    action = ACTION_BY_INTENT.get(intent, "积极推进")

    answers = {
        "true_intent": {"type": "choice", "choice": intent, "confidence": p_intent,
                        "probabilities": {k: float(v) for k, v in ranked},
                        "top2": [(k, float(v)) for k, v in ranked[:2]]},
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


# 引擎选择：gguf（Q8_0，默认）/ fast（Q4_K_M）/ fp32。
# 默认走 Q8_0 的依据：2026-11-28 同一读数口径下 13 题判定与 fp32 逐题一致、最大 Δp 0.028，
# 磁盘 774 MB、1.03 s/条；Q4_K_M 更小更快（510 MB / 0.72 s）但 4 道 p≈0.3 的边界题会翻面，
# 所以它只作"极速"备选，默认取判定不变的那档。
# 模式来源：显式参数 > 环境变量 LE_ENGINE > gguf4。GGUF 不可用时静默回落 fp32。
def apply_engine(mode: str | None = None) -> str:
    """按模式装/卸 GGUF 后端，返回实际生效的引擎（'gguf' 或 'fp32'）。"""
    mode = str(mode or os.environ.get("LE_ENGINE") or "gguf").lower()
    if mode in ("gguf", "fast", "gguf4", "gguf12"):
        os.environ["LE_GGUF_MODE"] = "fast" if mode == "fast" else "gguf"
        os.environ.setdefault("LE_GGUF_THREADS", "4")
    try:
        from core import gguf_client
    except Exception as e:            # 后端起不来不能连累主流程
        print(f"[lite_adapter] 引 gguf_client 失败：{e!r}")
        return "fp32"
    if mode == "fp32":
        gguf_client.uninstall()
        return "fp32"
    try:
        if gguf_client.install():
            return "gguf"
        ok, why = gguf_client.available()
        print(f"[lite_adapter] GGUF 不可用（{why}），回退 fp32")
    except Exception as e:
        print(f"[lite_adapter] GGUF 后端加载失败，回退 fp32：{e!r}")
    return "fp32"


ENGINE = apply_engine()
