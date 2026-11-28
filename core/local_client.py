# -*- coding: utf-8 -*-
"""LightEmerge 本地判断引擎 —— 用本机 0.8B 权重顶替云端 Jev。

接口与 core/jev_client.py 的 ask() 完全一致：
    ask(state, questions, timeout=..., provider="local") ->
        {"answers": {名字: {"type","noul"|"choice"|"score", ...}}, "usage": {...}}

零 key、零网络、零上传。模型解析顺序：
    1. 环境变量 LE_MODEL_DIR
    2. 项目下 models/lightemerge-decide-0.8b-v1.0（首次启动自动下载）

题量：默认跑全部题；设 LE_FAST=1 只跑 3 道（literal_question / true_intent / best_action），
CPU 上从约 24 秒降到约 10 秒。
"""
from __future__ import annotations

import os
import threading
import time

try:
    from .promptfmt import render_wire
except ImportError:  # 直接从目录里跑
    from promptfmt import render_wire

try:
    from .weights import find as find_weights
except ImportError:
    from weights import find as find_weights

def fp32_available() -> bool:
    """轻装版把 torch 砍掉了，这时"原精度"这一档不该出现在菜单里。

    这里只在被调用时探一次导入，不在模块顶层 import——否则轻装版连启动都起不来。
    """
    try:
        import torch  # noqa: F401
        return True
    except Exception:
        return False


# 极速模式保留的题（其余题按保守默认值补齐，保证 answers 键齐全）
FAST_KEYS = ("literal_question", "true_intent", "best_action")

_lock = threading.Lock()
_tok = None
_model = None
_dir = None


def model_dir() -> str:
    """懒找权重目录：import 这个模块不该因为没放权重就炸。

    GGUF 模式只需要 config.json + le-Q4_K_M.gguf，没有 model.safetensors——
    所以这里不能直接用 weights.find()（它要求 safetensors），不然 GGUF 永远找不到目录、
    又静默回落 fp32，看起来"跑通了"其实跑的是另一条路。
    """
    global _dir
    if _dir is None:
        env = os.environ.get("LE_MODEL_DIR")
        if env and os.path.isdir(env):
            _dir = env
        else:
            try:
                _dir = str(find_weights())
            except FileNotFoundError:
                # 还没下载：给个默认落点，让调用方按"文件不存在"报错，别在 import 期炸
                _dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "models", "lightemerge-decide-0.8b")
    return _dir



def _load():
    global _tok, _model
    if _tok is not None:
        return _tok, _model
    with _lock:
        if _tok is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
            d = model_dir()
            tok = AutoTokenizer.from_pretrained(d)
            dtype = torch.bfloat16 if os.environ.get("LE_DTYPE") == "bf16" else torch.float32
            model = AutoModelForCausalLM.from_pretrained(d, dtype=dtype)
            model.eval()
            _tok, _model = tok, model
    return _tok, _model


def _state_text(state: dict) -> str:
    """把 build_state() 的 {"chat": {...}} 摊平成模型认的纯文本。"""
    chat = (state or {}).get("chat") or {}
    lines = []
    rel = chat.get("relationship")
    if rel:
        lines.append(f"Relationship: {rel}")
    for msg in chat.get("messages") or []:
        who = "them" if msg.get("from") == "her" else "me"
        name = msg.get("name")
        lines.append(f"{who}{' (' + name + ')' if name else ''}: {msg.get('text', '')}")
    if chat.get("reply_to"):
        lines.append(f"Replying to: {chat['reply_to']}")
    return "\n".join(lines)


def _one(state_text: str, question: dict):
    """一次前向：返回 (labels, probs, tokens)。

    choice 题必须用「人话描述」当选项文本。render_wire 直接把 criteria 的 key
    拼进 prompt（A. confirm_you_care），模型看到的是一串蛇形标识符，判断会塌成
    同一个答案——实测三条完全不同的对话全判 check_history。这里改成传描述、按位置映射回 key。
    """
    import torch

    tok, model = _load()
    qtype = question.get("type")
    crit = question.get("criteria")
    if qtype == "choice" and isinstance(crit, dict) and crit:
        from .promptfmt import render_choice
        keys = list(crit)
        opts = [str(crit[k] or k) for k in keys]
        prompt, _labels, cand_tokens = render_choice(
            state_text, question.get("instructions") or "", opts)
        answers_labels = keys          # 位置对位置映射回标识符
    else:
        prompt, answers_labels, cand_tokens = render_wire(state_text, question)

    enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
    ids = []
    for t in cand_tokens:
        e = tok.encode(t, add_special_tokens=False)
        if len(e) != 1:
            raise ValueError(f"candidate {t!r} is not a single token: {e}")
        ids.append(e[0])
    with torch.inference_mode():
        out = model(**enc)
    logits = out.logits[0, -1]
    picked = torch.tensor([logits[i] for i in ids])
    probs = torch.softmax(picked.float(), dim=-1).tolist()
    return answers_labels, probs, int(enc["input_ids"].shape[1])


def _to_answer(qtype: str, labels, probs) -> tuple[dict, str]:
    best = max(range(len(probs)), key=lambda i: probs[i])
    if qtype == "noul":
        return {"type": "noul", "noul": labels[best] == "yes"}, labels[best]
    if qtype == "score":
        # labels 可能是 ['0','1',...] 或五个档位描述；统一成整数档
        try:
            score = int(labels[best])
        except (TypeError, ValueError):
            score = best
        return {"type": "score", "score": score, "confidence": probs[best],
                "probabilities": {str(i): p for i, p in enumerate(probs)}}, str(score)
    return {"type": "choice", "choice": labels[best], "confidence": probs[best],
            "probabilities": dict(zip(labels, probs))}, str(labels[best])


# 极速模式下未跑的题给的保守默认（宁可让起草更谨慎，不要假装判断过）
_FALLBACK = {
    "danger_level": {"type": "score", "score": 0, "confidence": 0.0,
                     "probabilities": {str(i): 0.0 for i in range(5)}},
    "should_reply_now": {"type": "noul", "noul": True},
    "she_needs": {"type": "choice", "choice": "", "confidence": 0.0, "probabilities": {}},
    "tension_resolved": {"type": "noul", "noul": False},
}


def ask(state: dict, questions: dict, timeout: float | None = None, **_ignored) -> dict:
    """和 jev_client.ask 同签名同返回形状。provider 参数由调用方吃掉。"""
    fast = os.environ.get("LE_FAST") == "1"
    state_text = _state_text(state)
    answers: dict = {}
    tokens = 0
    t0 = time.time()
    for name, question in (questions or {}).items():
        if fast and name not in FAST_KEYS:
            if name in _FALLBACK:
                answers[name] = dict(_FALLBACK[name])
            continue
        labels, probs, n = _one(state_text, question)
        tokens += n
        answers[name], _ = _to_answer(question.get("type"), labels, probs)
    return {
        "answers": answers,
        "usage": {"input_tokens": tokens, "output_tokens": 0,
                  "local_seconds": round(time.time() - t0, 2)},
    }
