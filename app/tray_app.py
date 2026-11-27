# -*- coding: utf-8 -*-
"""托盘常驻版：热键 → 判断 → 贴边卡片。纯 PySide6，不注入微信、不 Hook。"""
import os, sys, time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap, QGuiApplication
from PySide6.QtWidgets import (QApplication, QMenu, QMessageBox, QProgressDialog,
                               QSystemTrayIcon, QInputDialog)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.engine import Engine
from app.hotkey import HotkeyThread
from app.overlay import Overlay
from app import ocr as ocr_mod
from app import weights_dl


def model_dir():
    env = os.environ.get("LE_MODEL_DIR")
    if env and os.path.isdir(env):
        return env
    return os.path.join(ROOT, "models", "lightemerge-decide-0.8b")


def app_icon():
    p = os.path.join(ROOT, "assets", "logo.ico")
    if os.path.exists(p):
        return QIcon(p)
    pm = QPixmap(64, 64); pm.fill(Qt.transparent)
    pt = QPainter(pm); pt.setRenderHint(QPainter.Antialiasing)
    pt.setBrush(QColor("#2b6cb0")); pt.setPen(Qt.NoPen)
    pt.drawRoundedRect(2, 2, 60, 60, 16, 16)
    pt.setPen(QColor("white")); f = pt.font(); f.setPixelSize(34); f.setBold(True); pt.setFont(f)
    pt.drawText(pm.rect(), Qt.AlignCenter, "判")
    pt.end()
    return QIcon(pm)


class TrayApp:
    def __init__(self, app):
        self.app = app
        self.overlay = Overlay()
        self.engine = Engine()
        self.engine.failed.connect(self._on_failed)
        self.engine.result.connect(self._on_result)

        self.tray = QSystemTrayIcon(app_icon(), app)
        self.tray.setToolTip("LightEmerge 判断 · Ctrl+Alt+J 判剪贴板 / Ctrl+Alt+K 判微信窗口")
        menu = QMenu()
        menu.addAction(QAction("判断剪贴板（Ctrl+Alt+J）", menu, triggered=self.judge_clipboard))
        menu.addAction(QAction("判断微信窗口（Ctrl+Alt+K）", menu, triggered=self.judge_wechat))
        menu.addSeparator()
        menu.addAction(QAction("打开主窗口", menu, triggered=self.open_main))
        menu.addAction(QAction("改关系口径", menu, triggered=self.pick_relation))
        menu.addSeparator()
        menu.addAction(QAction("退出", menu, triggered=self.quit))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.tray.showMessage(
            "LightEmerge 判断", "Ctrl+Alt+J 判剪贴板 / Ctrl+Alt+K 判微信窗口", QSystemTrayIcon.Information, 4000)
            if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

        self.relation = "自定义"
        self.main_win = None
        self.hk = HotkeyThread([(1, 0x4A), (2, 0x4B)])
        self.hk.triggered.connect(self._on_hotkey)
        self.hk.failed.connect(lambda m: self.tray.showMessage("热键不可用", m, QSystemTrayIcon.Warning, 6000))
        self.hk.start()

        QTimer.singleShot(1500, self.ensure_weights)

    # ---------- 权重 ----------
    def ensure_weights(self):
        d = model_dir()
        if weights_dl.is_ready(d):
            return
        r = QMessageBox.question(None, "首次使用",
                                 "还没下载模型（约 1.6 GB，只需一次，之后完全离线）。\n现在下载吗？",
                                 QMessageBox.Yes | QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        pd = QProgressDialog("正在下载模型…", "取消", 0, 100, None)
        pd.setWindowTitle("LightEmerge 判断"); pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0); pd.show()
        state = {"done": 0, "total": 1}

        def on_prog(done, total):
            state["done"], state["total"] = done, total
        th, box = weights_dl.ensure_async(d, on_prog, lambda m: print(m, flush=True))

        def tick():
            if not th.is_alive():
                timer.stop(); pd.close()
                if box.get("err"):
                    QMessageBox.critical(None, "下载失败", f"{box['err']}\n\n也可以手动放到：{d}")
                else:
                    self.tray.showMessage("模型就绪", "现在可以按 Ctrl+Alt+J 了", QSystemTrayIcon.Information, 5000)
                return
            pct = int(100 * state["done"] / max(1, state["total"]))
            pd.setValue(min(99, pct))
        timer = QTimer(); timer.timeout.connect(tick); timer.start(400)

    # ---------- 动作 ----------
    def judge_clipboard(self):
        txt = (QGuiApplication.clipboard().text() or "").strip()
        if not txt:
            self.overlay.show_error("剪贴板是空的——先在微信里选中消息 Ctrl+C")
            return
        self.overlay.lb_intent.setText("正在判断…"); self.overlay.show()
        self.engine.submit(txt, self.relation)

    def judge_wechat(self):
        txt, err = ocr_mod.wechat_text()
        if err:
            self.judge_clipboard() if "OCR" not in err else self.overlay.show_error(err)
            return
        self.overlay.lb_intent.setText("正在判断…"); self.overlay.show()
        self.engine.submit(txt, self.relation)

    def open_main(self):
        try:
            import lite_window
            if self.main_win is None:
                self.main_win = lite_window.MainWindow()
            self.main_win.show(); self.main_win.raise_()
        except Exception as e:
            QMessageBox.warning(None, "打开主窗失败", f"{type(e).__name__}: {e}")

    def pick_relation(self):
        opts = ["自定义", "恋人", "家人", "同事", "领导", "客户", "朋友"]
        t, ok = QInputDialog.getItem(None, "关系口径", "按什么关系判：", opts, opts.index(self.relation) if self.relation in opts else 0, False)
        if ok:
            self.relation = t

    def _on_result(self, r):
        r["_relation"] = self.relation
        self.overlay.show_result(r)

    def _on_failed(self, msg):
        self.overlay.show_error(msg)

    def _on_hotkey(self, hid):
        (self.judge_clipboard if hid == 1 else self.judge_wechat)()

    def quit(self):
        try:
            self.hk.stop()
        except Exception:
            pass
        self.tray.hide(); self.app.quit()


def main():
    QApplication.setQuitOnLastWindowClosed(False)
    app = QApplication(sys.argv)
    app.setApplicationName("LightEmerge 判断")
    TrayApp(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
