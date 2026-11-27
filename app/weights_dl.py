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

# GGUF 版本（默认引擎用）。远端名 → 落地名：脚本里到处按 le-Q4_K_M.gguf 找，
# 远端用完整名字是为了别人在 HF 文件列表里一眼认出这是什么。
# 两档量化的取舍是实测出来的（13 题、同一读数口径）：
#   Q8_0   774 MB / 1.03 s / 判定 13/13 与 fp32 一致，最大 Δp 0.028 → 当默认
#   Q4_K_M 510 MB / 0.72 s / 判定 9/13，最大 Δp 0.204（边界题翻面）→ 只作"极速"备选
GGUF_FILES = {
    "gguf": {"remote": "LightEmerge-Decide-0.8B-Q8_0.gguf", "local": "le-Q8_0.gguf",
             "size": 811841280,
             "sha256": "a4ba17a3a77b854f7b82a861923ae51f5a02a39da2bd090a2fe242c8bade2f5f"},
    "fast": {"remote": "LightEmerge-Decide-0.8B-Q4_K_M.gguf", "local": "le-Q4_K_M.gguf",
             "size": 534701824,
             "sha256": "c7342ad339eeee737adb2e385579270b3fbce47a76bdda1f52e7e74e563315da"},
}

# GGUF 模式也要的几个小文件：tokenizer 用来把候选拼成 token id（GBNF 要），
# config 用来读架构。model.safetensors 那 1.4 GB 不需要。
SMALL_NAMES = ("chat_template.jinja", "config.json", "generation_config.json", "merges.txt",
               "tokenizer.json", "tokenizer_config.json", "vocab.json")

# 三路源：(显示名, URL 模板, 仓库名)
SOURCES = [
    ("魔搭", "https://modelscope.cn/models/{repo}/resolve/master/{path}", MS_REPO),
    ("hf-mirror", "https://hf-mirror.com/{repo}/resolve/main/{path}", REPO),
    ("HuggingFace", "https://huggingface.co/{repo}/resolve/main/{path}", REPO),
]
UA = {"User-Agent": "lightemerge/0.2"}


def gguf_entry(mode="gguf"):
    """这一档该用哪个 gguf 文件（含远端名、大小、sha256）。"""
    return GGUF_FILES["fast" if str(mode).lower() == "fast" else "gguf"]


def manifest(mode="fp32"):
    """返回 [(远端名, 落地名, 字节数, sha256)]。量化档只要 GGUF + tokenizer 小文件。"""
    m = str(mode).lower()
    if m in ("gguf", "fast", "gguf4", "gguf12"):
        e = gguf_entry(m)
        small = [(n, n, sz, sh) for n, sz, sh in MANIFEST if n in SMALL_NAMES]
        return small + [(e["remote"], e["local"], e["size"], e["sha256"])]
    return [(n, n, sz, sh) for n, sz, sh in MANIFEST]


def total_bytes(mode="fp32"):
    return sum(e[2] for e in manifest(mode))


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


def is_ready(d, mode="fp32"):
    """只判断关键文件在不在，不在每次启动时扫一两 GB 做 sha256。"""
    if not os.path.isdir(d):
        return False
    if not os.path.exists(os.path.join(d, "config.json")):
        return False
    if str(mode).lower() in ("gguf", "fast", "gguf4", "gguf12"):
        return os.path.exists(os.path.join(d, gguf_entry(mode)["local"]))
    return os.path.exists(os.path.join(d, "model.safetensors"))


def verify_all(d, on_log=None, mode="fp32"):
    """完整校验（发版前 / 用户点「校验权重」时用）。返回 (通过数, 总数, 问题列表)。"""
    bad = []
    entries = manifest(mode)
    for rname, name, size, sha in entries:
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
    return len(entries) - len(bad), len(entries), bad


def ensure(target_dir, on_progress=None, on_log=None, stop_flag=None, sources=None, mode="fp32"):
    """下载到 target_dir。on_progress(已完成字节, 总字节)；全部源都失败则抛最后一次异常。"""
    import urllib.request
    os.makedirs(target_dir, exist_ok=True)
    total = total_bytes(mode)
    done_base = 0
    for rname, name, size, sha in manifest(mode):
        dest = os.path.join(target_dir, name)
        if os.path.exists(dest) and os.path.getsize(dest) == size and _sha256(dest).lower() == sha.lower():
            done_base += size
            on_progress and on_progress(done_base, total)
            continue

        last = None
        for label, tpl, repo in (sources or SOURCES):
            url = tpl.format(repo=repo, path=rname)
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


def ensure_async(target_dir, on_progress=None, on_log=None, mode="fp32"):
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
