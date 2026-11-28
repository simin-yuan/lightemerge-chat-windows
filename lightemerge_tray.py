# -*- coding: utf-8 -*-
"""LightEmerge 判断 · 托盘版入口。双击运行后常驻托盘。

用法：
    lightemerge_tray.py                 正常托盘常驻
    lightemerge_tray.py --selftest      跑一条固定样例，把结果写进日志并退出（打包后自检用）
    lightemerge_tray.py --selftest "文本"  用自己的文本自检
    lightemerge_tray.py --fetch-weights   不开界面只下权重（无 GUI / 装完先预取时用）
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
        print("SELFTEST_OK engine=%s intent=%s p=%.2f act=%s red=%s" % (
            getattr(eng, "engine_name", "?"), it["choice"], it["confidence"],
            r["answers"]["best_action"]["choice"], bool(r.get("scam_alert"))), flush=True)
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


def fetch_weights() -> int:
    """无界面把权重下下来，逐文件 sha256 校验，全部通过返回 0。

    存在的理由：GUI 那条路要人点一下「现在下载吗」；装完先预取、CI、远程协助
    都没法点鼠标。这条和 GUI 走同一个 ensure()，不是第二条实现。
    """
    import logging

    from app import weights_dl

    log_path_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "LightEmerge")
    os.makedirs(log_path_dir, exist_ok=True)
    logging.basicConfig(level=logging.INFO,
                        filename=os.path.join(log_path_dir, "lightemerge.log"),
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")

    def say(msg):
        logging.info(msg)
        try:
            print(msg, flush=True)
        except Exception:
            pass          # console=False 打包版没有 stdout，日志才是唯一出口

    # 不能用 core.weights.find()：它找不到就抛 FileNotFoundError，
    # 打包版 console=False 会把它变成一个没人能点的错误对话框（实测卡了 9 分钟）。
    # 首次预取的目标目录跟托盘那条路保持一致：<app>/models/lightemerge-decide-0.8b
    import app as _app_pkg

    env = os.environ.get("LE_MODEL_DIR")
    # 与 app/tray_app.py 的 ROOT 同一个算法（那里是 app/ 的上一级），
    # 否则两条路会各存一份权重，用户点了下载却还是"没模型"
    root = os.path.dirname(os.path.dirname(os.path.abspath(_app_pkg.__file__)))
    d = env if env else os.path.join(root, "models", "lightemerge-decide-0.8b")
    os.makedirs(d, exist_ok=True)
    say(f"权重目录 {d}")
    last = {"pct": -1}

    def on_prog(done, total):
        pct = 100 * done // max(1, total)
        if pct != last["pct"] and pct % 5 == 0:
            last["pct"] = pct
            say(f"进度 {pct}%  ({done / 2**20:.0f}/{total / 2**20:.0f} MB)")

    try:
        from app import settings as _ui_settings
        mode = str(os.environ.get("LE_ENGINE") or _ui_settings.engine()).lower()
    except Exception:
        mode = "fp32"
    say(f"模式 {mode}，清单 {weights_dl.total_bytes(mode) // 2**20} MB")
    try:
        weights_dl.ensure(d, on_prog, say, mode=mode)
    except Exception as e:
        say(f"FETCH_FAIL {type(e).__name__}: {e}")
        return 2
    ok, tot, bad = weights_dl.verify_all(d, on_log=say, mode=mode)
    say(f"FETCH_RESULT {ok}/{tot} {bad}")
    return 0 if ok == tot else 3


if __name__ == "__main__":
    if "--fetch-weights" in sys.argv:
        sys.exit(fetch_weights())
    if "--ocr-test" in sys.argv:
        # 打包版专用：确认离线 OCR 真的在包里（上一版就是漏打，README 说了有、实际没有）
        i = sys.argv.index("--ocr-test")
        src = sys.argv[i + 1] if len(sys.argv) > i + 1 else ""
        from app import ocr
        eng = ocr.engine_available()
        print("OCR_ENGINE=", eng)
        txt = ocr.text_from_file(src) if src else None
        print("OCR_TEXT=", (txt or "")[:120].replace("\n", " / "))
        sys.exit(0 if txt else 2)

    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sample = sys.argv[i + 1] if len(sys.argv) > i + 1 else "这已经是第三次了，你自己看着办吧。"
        sys.exit(selftest(sample))
    # 偏好里的引擎模式要在 import 推理层之前落到环境变量上：lite_adapter 是 import 时选后端的
    if not os.environ.get("LE_ENGINE"):
        try:
            from app import settings as _ui_settings
            os.environ["LE_ENGINE"] = _ui_settings.engine()
        except Exception:
            pass
    from app.tray_app import main
    main()
