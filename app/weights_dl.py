# -*- coding: utf-8 -*-
"""首次启动自动拉权重：三路源逐个文件回退，每个文件都按清单里的 sha256 逐位校验。

源顺序：魔搭（国内直连，实测匿名可下、与 HF 逐字节一致）→ hf-mirror → HF 直连。

清单是**钉死的**（名字 / 字节数 / sha256），不依赖任何 API 当场返回：
API 挂了也得能校验，API 被改了更得能发现。代价是换模型版本时必须手动改这份表——
这是故意的，静默换权重比不做校验危险得多。

校验依据（2026-11-28 实测）：这 10 个文件的 sha256 在魔搭、HF、本地三处逐位相同，
做法见 docs/量化-实测.md「权重来源核对」一节。
"""
import hashlib, os, threading

REPO = "simin-yuan/LightEmerge-Decide-0.8B"
MS_REPO = "ySimon/LightEmerge-Decide-0.8B"

# (文件名, 字节数, sha256)
MANIFEST = [
    ("chat_template.jinja", 7908, "306abaf09cf3a6c0d14128373a72925bda3d7de2616a5642804d9768c7d2f78c"),
    ("config.json", 1831, "82fde13d4f41a4b8fdf98654aa71c223b80b32012f671511cf14bb63057354a0"),
    ("generation_config.json", 122, "5e22768fa8c741aba85b41b4983de2652b028702a15ed455be00aee8bff09460"),
    ("merges.txt", 3353259, "a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d"),
    ("model.safetensors", 1504827608, "98404191c0234e2a6536f9223fae54bbdff3d1ab1048498444ee16572f7cc2b3"),
    ("preprocessor_config.json", 390, "27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516"),
    ("tokenizer.json", 19989339, "a5cd9732badce41de57e6efce8302930ded1c1188c5f81feb2bd6c24c4a1941f"),
    ("tokenizer_config.json", 1516, "42990a9b512e5f961e1ee3e14b766de0a8b0a27599b11b489fa91e69a0f284f4"),
    ("video_preprocessor_config.json", 386, "d039cd7d88b3502a99edd455496b75b44ecf7dd3b3669748bafac37e6cecc085"),
    ("vocab.json", 6722759, "ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003"),
]

# 三路源：(显示名, URL 模板, 仓库名)
SOURCES = [
    ("魔搭", "https://modelscope.cn/models/{repo}/resolve/master/{path}", MS_REPO),
    ("hf-mirror", "https://hf-mirror.com/{repo}/resolve/main/{path}", REPO),
    ("HuggingFace", "https://huggingface.co/{repo}/resolve/main/{path}", REPO),
]
UA = {"User-Agent": "lightemerge/0.2"}


def total_bytes():
    return sum(s for _, s, _ in MANIFEST)


def _sha256(path, cb=None):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            n += len(b)
            cb and cb(n)
    return h.hexdigest()


def is_ready(d):
    """只判断主权重和 config 在不在，不在每次启动时扫 1.5 GB 做 sha256。"""
    if not os.path.isdir(d):
        return False
    return os.path.exists(os.path.join(d, "config.json")) and os.path.exists(
        os.path.join(d, "model.safetensors"))


def verify_all(d, on_log=None):
    """完整校验（发版前 / 用户点「校验权重」时用）。返回 (通过数, 总数, 问题列表)。"""
    bad = []
    for name, size, sha in MANIFEST:
        p = os.path.join(d, name)
        if not os.path.exists(p):
            bad.append(f"{name}: 缺文件")
            continue
        if os.path.getsize(p) != size:
            bad.append(f"{name}: 大小 {os.path.getsize(p)} != {size}")
            continue
        if _sha256(p).lower() != sha.lower():
            bad.append(f"{name}: sha256 不符")
        else:
            on_log and on_log(f"  {name} 校验通过")
    return len(MANIFEST) - len(bad), len(MANIFEST), bad


def ensure(target_dir, on_progress=None, on_log=None, stop_flag=None, sources=None):
    """下载到 target_dir。on_progress(已完成字节, 总字节)；全部源都失败则抛最后一次异常。"""
    import urllib.request
    os.makedirs(target_dir, exist_ok=True)
    total = total_bytes()
    done_base = 0
    for name, size, sha in MANIFEST:
        dest = os.path.join(target_dir, name)
        if os.path.exists(dest) and os.path.getsize(dest) == size and _sha256(dest).lower() == sha.lower():
            done_base += size
            on_progress and on_progress(done_base, total)
            continue

        last = None
        for label, tpl, repo in (sources or SOURCES):
            url = tpl.format(repo=repo, path=name)
            tmp = dest + ".part"
            got = 0
            try:
                on_log and on_log(f"下载 {name}（{size / 2**20:.0f} MB）← {label}")
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as o:
                    while True:
                        if stop_flag and stop_flag():
                            raise RuntimeError("已取消")
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        o.write(chunk)
                        got += len(chunk)
                        on_progress and on_progress(done_base + min(got, size), total)
                if os.path.getsize(tmp) != size:
                    raise RuntimeError(f"大小不符：拿到 {os.path.getsize(tmp)}，应为 {size}")
                if _sha256(tmp).lower() != sha.lower():
                    raise RuntimeError("sha256 校验不通过")
                os.replace(tmp, dest)
                done_base += size          # 只有校验通过才计入进度，进度条不虚高
                on_progress and on_progress(done_base, total)
                last = None
                break
            except Exception as e:
                last = e
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
                on_log and on_log(f"  {label} 失败：{type(e).__name__} {str(e)[:80]}，换下一个源")
        if last:
            raise RuntimeError(f"{name} 三个源都没下成，最后一次错误：{last}")
    return target_dir


def ensure_async(target_dir, on_progress=None, on_log=None):
    """后台线程跑，返回 (thread, err_box)。"""
    box = {}

    def run():
        try:
            ensure(target_dir, on_progress, on_log)
        except Exception as e:
            box["err"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, box
