# -*- coding: utf-8 -*-
"""LightEmerge 判断 · 托盘版入口。双击运行后常驻托盘。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.tray_app import main

if __name__ == "__main__":
    main()
