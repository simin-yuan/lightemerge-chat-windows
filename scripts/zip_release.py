# -*- coding: utf-8 -*-
"""把 dist/LightEmerge判断 压成 release 资产：LightEmerge-vX.Y.Z-windows-x64.zip"""
import os
import sys
import zipfile

NAME = "LightEmerge判断"


def main(version="v0.2.0"):
    src = os.path.join("dist", NAME)
    if not os.path.isdir(src):
        sys.exit("先打包：pyinstaller lightemerge.spec -y")
    out = os.path.join("dist", f"LightEmerge-{version}-windows-x64.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, _, fs in os.walk(src):
            for f in fs:
                full = os.path.join(dp, f)
                z.write(full, os.path.join(NAME, os.path.relpath(full, src)))
    print(f"{out}  {os.path.getsize(out)/2**20:.0f} MB")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    main(sys.argv[1] if len(sys.argv) > 1 else "v0.2.0")
