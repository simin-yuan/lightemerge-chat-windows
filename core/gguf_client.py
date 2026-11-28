# -*- coding: utf-8 -*-
"""可选 GGUF 后端：把推理交给 llama.cpp（MIT）的 llama-server。

为什么留着不用作默认：2026-11-28 实测 Q4_K_M 在 13 题上与 fp32 逐题零差异、
稳态 1.94 s/条、峰值 918 MB，都比 fp32 好；但切换后端意味着换掉整条加载链
（tokenizer/权重/异常路径都要重验），在没有把托盘、热键、首次启动全链路重验一遍
之前，默认仍走 fp32。用 LE_ENGINE=gguf 或设置界面里的开关再启用。

约定：
  * 模型：LE_GGUF 指定，或权重目录下的 le-Q4_K_M.gguf / 任意 *.gguf
  * 服务端：LE_LLAMA_SERVER 指定，或打包目录下的 llama/llama-server.exe
  * 读数：用 GBNF 把候选集锁死，生成结果就是「候选内的 argmax」；
    因此 probabilities 是 one-hot，不能和 fp32 的 softmax 概率直接比。
"""
from __future__ import annotations

import atexit, glob, json, os, socket, subprocess, sys, threading, time, urllib.request

_server = {"proc": None, "port": None}
_orig = {"one": None}      # 原始的 local_client._one，切回 fp32 时要还回去
_lock = threading.Lock()


def weights_dir() -> str:
    from . import local_client
    return local_client.model_dir()


def find_gguf() -> str | None:
    p = os.environ.get("LE_GGUF")
    if p and os.path.exists(p):
        return p
    d = weights_dir()
    pref = "le-Q4_K_M.gguf" if os.environ.get("LE_GGUF_MODE") == "fast" else "le-Q8_0.gguf"
    for pat in (pref, "le-Q8_0.gguf", "le-Q4_K_M.gguf", "*.gguf"):
        hit = sorted(glob.glob(os.path.join(d, pat)))
        if hit:
            return hit[0]
    return None


def find_server() -> str | None:
    p = os.environ.get("LE_LLAMA_SERVER")
    if p and os.path.exists(p):
        return p
    roots = []
    if getattr(sys, "_MEIPASS", None):
        roots.append(sys._MEIPASS)
    roots.append(os.path.dirname(os.path.abspath(sys.argv[0])))
    roots.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for r in roots:
        hit = glob.glob(os.path.join(r, "llama", "llama-server.exe")) + \
              glob.glob(os.path.join(r, "llama", "llama-server"))
        if hit:
            return hit[0]
    return None


def available() -> tuple[bool, str]:
    g, s = find_gguf(), find_server()
    if not g:
        return False, "没找到 GGUF 权重（le-Q4_K_M.gguf）"
    if not s:
        return False, "没找到 llama-server"
    return True, g


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def ensure_server(timeout: float = 180.0) -> int:
    with _lock:
        if _server["proc"] and _server["proc"].poll() is None:
            return _server["port"]
        gguf = find_gguf()
        binp = find_server()
        if not gguf or not binp:
            raise RuntimeError("GGUF 后端不可用：缺权重或缺 llama-server")
        port = _free_port()
        # 默认 4 线程：13 题与 fp32 逐题零差异，1.94 s/条；
        # 12 线程 0.50 s，但同权重下 3 道 p≈0.30 的临界题 argmax 会翻面（2026-11-28 实测）。
        threads = int(os.environ.get("LE_GGUF_THREADS") or 4)
        threads = max(1, min(threads, os.cpu_count() or 4))
        cmd = [binp, "-m", gguf, "-c", "2048", "-t", str(threads),
               "--port", str(port), "-ngl", "0", "--no-warmup"]
        proc = subprocess.Popen(cmd, cwd=os.path.dirname(binp),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if proc.poll() is not None:
                raise RuntimeError(f"llama-server 启动即退出（code={proc.returncode}）")
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).read()
                break
            except Exception:
                time.sleep(0.5)
        else:
            proc.kill()
            raise RuntimeError("llama-server 启动超时")
        _server.update(proc=proc, port=port)
        atexit.register(shutdown)
        return port


def shutdown() -> None:
    p = _server.get("proc")
    if p and p.poll() is None:
        try:
            p.kill()
        except OSError:
            pass
    _server.update(proc=None, port=None)


def _grammar(names: list[str]) -> str:
    alts = " | ".join('"%s"' % n.replace('"', '\\"') for n in names)
    return "root ::= " + alts


def _one(state_text: str, question: dict):
    from .promptfmt import render_choice, render_wire
    # 防止用户复制超长文本超过 llama-server -c 2048 触发 HTTP 400：保留最近 800 字上下文
    if len(state_text) > 800:
        state_text = state_text[-800:]
    qtype = question.get("type")
    crit = question.get("criteria")
    is_choice = qtype == "choice" and isinstance(crit, dict) and bool(crit)
    if is_choice:
        keys = list(crit)
        opts = [str(crit[k] or k) for k in keys]
        prompt, labels, cand_tokens = render_choice(state_text, question.get("instructions") or "", opts)
        labels = keys
    else:
        prompt, labels, cand_tokens = render_wire(state_text, question)
    names = [c.strip() for c in cand_tokens]
    port = ensure_server()
    # 要 logprobs：只取 argmax 会让 confidence 永远是 1.00，卡片上写「100% 确定」
    # 跟 fp32 的 0.33 是两回事，用户没法用它判断该不该复核。候选是单字母，
    # 所以取第一个生成 token 的 top_logprobs、只按候选字母归一化，和 fp32 的口径对齐。
    body = json.dumps({"prompt": prompt, "n_predict": 1, "temperature": 0.0, "top_k": 1,
                       "grammar": _grammar(names), "cache_prompt": False,
                       "logprobs": True, "top_logprobs": max(8, len(names) * 2),
                       "n_probs": max(8, len(names) * 2)}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/completion", data=body,
                                 headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=300).read())
    txt = (r.get("content") or "").strip()
    if is_choice:
        idx = names.index(txt) if txt in names else 0
    else:
        idx = 0 if txt.lower().startswith("y") else 1

    # 候选首字符 → 归一化概率；拿不到 logprobs 就退回 one-hot（并记一笔，别装作有分布）
    probs = [0.0] * len(labels)
    dist = _letters_from_logprobs(r)
    if dist:
        for i, nm in enumerate(names):
            key = (nm or "").strip().lower()[:1]
            if key and key in dist:
                probs[i] = dist[key]
        tot = sum(probs)
        if tot > 0:
            probs = [x / tot for x in probs]
        else:
            dist = None
    if not dist:
        probs[idx] = 1.0
    return labels, probs, 0


def _letters_from_logprobs(r: dict) -> dict:
    """从 llama-server 的返回里抠出「首 token 各字母的概率」。拿不到就返回 {}。"""
    import math
    per = r.get("completion_probabilities") or []
    for p in per:
        tops = p.get("top_logprobs") or p.get("probs") or []
        out = {}
        for t in tops:
            tok = str(t.get("tok_str") or t.get("token") or "").strip().lower()
            if not tok or not tok[:1].isalpha():
                continue
            if "logprob" in t and t["logprob"] is not None:
                prob = math.exp(float(t["logprob"]))
            elif t.get("prob") is not None:
                prob = float(t["prob"])
            else:
                continue
            letter = tok[:1]
            out[letter] = out.get(letter, 0.0) + prob
        if out:
            return out
    return {}


def uninstall() -> None:
    """把 local_client._one 还原成原来那个（切回 fp32 用）。"""
    from . import local_client
    if _orig["one"] is not None:
        local_client._one = _orig["one"]
        _orig["one"] = None
    shutdown()


def status() -> dict:
    g, srv = find_gguf(), find_server()
    return {"gguf": g, "server": srv, "up": bool(_server["proc"] and _server["proc"].poll() is None),
            "threads": int(os.environ.get("LE_GGUF_THREADS") or 4)}


def install() -> bool:
    """把 local_client._one 换成 GGUF 实现。返回是否成功。"""
    ok, why = available()
    if not ok:
        return False
    from . import local_client
    if _orig["one"] is None:
        _orig["one"] = local_client._one
    local_client._one = _one
    return True
