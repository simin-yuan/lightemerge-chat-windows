# -*- coding: utf-8 -*-
"""取 llama.cpp 的 Windows CPU 运行库，只留 llama-server 需要的那些。

为什么不在仓库里存 46 MB 二进制：它们属于上游、每周都发新版，存进来既撑大仓库又容易
变成"没人知道从哪来的 dll"。这里钉一个 release 号，下完只解出服务端那 21 个文件。
换版本时改 TAG 并把 docs/量化-实测.md 里的实测重跑一遍——版本号和数字必须一起动。
"""
import os, sys, zipfile, urllib.request, shutil

TAG = os.environ.get("LLAMA_TAG", "b12816")
URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{TAG}/llama-{TAG}-bin-win-cpu-x64.zip"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, "llama")
KEEP_EXACT = {"llama-server.exe", "llama-server-impl.dll", "llama-common.dll", "llama.dll",
              "mtmd.dll", "ggml.dll", "ggml-base.dll", "ggml-rpc.dll", "libomp.dll"}
# 只留服务端要的：其余 llama-*-impl.dll 属于 cli/bench/quantize 那些工具。
# 漏一个 dll 的后果是 llama-server 启动即退出、错误码 0xC0000135，而主程序只会说"加载失败"——
# 所以这里宁可从宽：凡是 .dll 且不是别的工具的实现库，都留下。


def main() -> int:
    os.makedirs(DST, exist_ok=True)
    tmp = os.path.join(DST, "_lc.zip")
    print(f"下载 {URL}")
    with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "lightemerge"}), timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    n = 0
    with zipfile.ZipFile(tmp) as z:
        for name in z.namelist():
            base = os.path.basename(name)
            if not base:
                continue
            is_dll = base.endswith(".dll")
            keep = base in KEEP_EXACT or (is_dll and not base.startswith("llama-"))
            if base == "llama-server-impl.dll":      # 服务端自己的实现库，不属于"别的工具"
                keep = True
            if keep:
                with z.open(name) as s, open(os.path.join(DST, base), "wb") as o:
                    shutil.copyfileobj(s, o)
                n += 1
    os.remove(tmp)
    mb = sum(os.path.getsize(os.path.join(DST, f)) for f in os.listdir(DST)) / 2**20
    print(f"取出 {n} 个文件，{mb:.1f} MB → {DST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
