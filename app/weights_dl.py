# -*- coding: utf-8 -*-
"""首次启动自动拉权重：HF 直连 → hf-mirror 回退，逐个文件带 sha256 校验。"""
import hashlib, os, threading

REPO = "simin-yuan/LightEmerge-Decide-0.8B"
# 国内镜像优先：hf-mirror 在国内多数网络下能跑满带宽，HF 直连经常卡在握手或 0.x MB/s。
# 顺序不是偏好问题：先 HF 会让国内用户干等超时，再回退等于多等一轮。
BASES = ["https://hf-mirror.com", "https://huggingface.co"]
SKIP_SUFFIX = (".md", ".gitattributes")


def _api_manifest():
    import json, urllib.request
    req = urllib.request.Request(f"https://huggingface.co/api/models/{REPO}?blobs=true",
                                 headers={"User-Agent": "lightemerge/0.2"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    out = []
    for s in d.get("siblings", []):
        name = s.get("rfilename", "")
        if not name or name.endswith(SKIP_SUFFIX):
            continue
        lfs = s.get("lfs") or {}
        out.append({"name": name, "size": s.get("size") or lfs.get("size") or 0,
                    "sha256": lfs.get("oid") or lfs.get("sha256")})
    return [f for f in out if f["name"].endswith((".json", ".safetensors", ".txt", ".model"))]


def _sha256(path, cb=None):
    h = hashlib.sha256(); n = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b); n += len(b)
            cb and cb(n)
    return h.hexdigest()


def is_ready(d):
    return os.path.exists(os.path.join(d, "config.json")) and any(
        f.endswith(".safetensors") for f in os.listdir(d)) if os.path.isdir(d) else False


def ensure(target_dir, on_progress=None, on_log=None, stop_flag=None):
    """下载到 target_dir。on_progress(已完成字节, 总字节)；失败抛异常。"""
    import urllib.request
    os.makedirs(target_dir, exist_ok=True)
    files = _api_manifest()
    total = sum(f["size"] for f in files) or 1
    done = 0
    for f in files:
        dest = os.path.join(target_dir, f["name"])
        if os.path.exists(dest) and (f["size"] == 0 or os.path.getsize(dest) == f["size"]):
            done += f["size"]; on_progress and on_progress(done, total); continue
        last = None
        for b in BASES:
            url = f"{b}/{REPO}/resolve/main/{f['name']}"
            try:
                on_log and on_log(f"下载 {f['name']}（{f['size'] / 2**20:.0f} MB）from {b}")
                tmp = dest + ".part"
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lightemerge/0.2"}), timeout=60) as r, open(tmp, "wb") as o:
                    while True:
                        if stop_flag and stop_flag():
                            raise RuntimeError("已取消")
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        o.write(chunk); done += len(chunk)
                        on_progress and on_progress(done, total)
                if f["sha256"]:
                    got = _sha256(tmp)
                    if got.lower() != f["sha256"].lower():
                        raise RuntimeError(f"校验不通过 {f['name']}")
                os.replace(tmp, dest); last = None; break
            except Exception as e:                     # 换下一个镜像
                last = e; done -= 0
                on_log and on_log(f"  {b} 失败：{type(e).__name__}，换源")
                continue
        if last:
            raise last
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
