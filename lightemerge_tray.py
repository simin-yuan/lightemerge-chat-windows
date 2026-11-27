# -*- coding: utf-8 -*-
"""LightEmerge 判断 · 托盘版入口。双击运行后常驻托盘。

用法：
    lightemerge_tray.py                 正常托盘常驻
    lightemerge_tray.py --selftest      跑一条固定样例，把结果写进日志并退出（打包后自检用）
    lightemerge_tray.py --selftest "文本"  用自己的文本自检
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def selftest(text):
    """不开界面，直接过一遍「加载 → 判断」，结果写日志 + stdout。"""
    from app.engine import Engine
    from PySide6.QtCore import QCoreApplication, QTimer

    app = QCoreApplication(sys.argv)
    eng = Engine()
    got = {}

    def on_res(r):
        got["r"] = r
        it = r["answers"]["true_intent"]
        print("SELFTEST_OK intent=%s p=%.2f act=%s red=%s" % (
            it["choice"], it["confidence"], r["answers"]["best_action"]["choice"],
            bool(r.get("scam_alert"))), flush=True)
        app.quit()

    def on_fail(m):
        print("SELFTEST_FAIL", m, flush=True)
        app.quit()

    eng.result.connect(on_res)
    eng.failed.connect(on_fail)
    eng.submit(text, "自定义")
    QTimer.singleShot(300000, app.quit)
    app.exec()
    return 0 if "r" in got else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sample = sys.argv[i + 1] if len(sys.argv) > i + 1 else "这已经是第三次了，你自己看着办吧。"
        sys.exit(selftest(sample))
    from app.tray_app import main
    main()
