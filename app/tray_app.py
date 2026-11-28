# -*- coding: utf-8 -*-
"""托盘常驻版：单实例锁 + 微信 3.x/4.x 自动实时识别 + 微信原生浅色判断条。
纯 PySide6，不注入微信、不 Hook、零云端上传。
"""
import logging
import os
import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QInputDialog, QLabel, QMenu, QMessageBox,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.engine import Engine
from app.hotkey import HotkeyThread
from app.overlay import Overlay
from app import ocr as ocr_mod
from app import weights_dl, settings as ui_settings
from app.autowatch import AutoWatch
from app.win32_utils import acquire_single_instance

LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "LightEmerge")
LOG_PATH = os.path.join(LOG_DIR, "lightemerge.log")


def setup_log():
    os.makedirs(LOG_DIR, exist_ok=True)
    lg = logging.getLogger("lightemerge")
    lg.setLevel(logging.INFO)
    lg.propagate = False
    if not lg.handlers:
        h = logging.FileHandler(LOG_PATH, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        lg.addHandler(h)
    return lg


log = setup_log()


def model_dir():
    env = os.environ.get("LE_MODEL_DIR")
    if env and os.path.isdir(env):
        return env
    return os.path.join(ROOT, "models", "lightemerge-decide-0.8b")


def logo_path():
    p = os.path.join(ROOT, "assets", "logo.ico")
    return p if os.path.exists(p) else ""


def app_icon():
    p = logo_path()
    if p:
        return QIcon(p)
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    pt = QPainter(pm)
    pt.setRenderHint(QPainter.Antialiasing)
    pt.setBrush(QColor("#2b6cb0"))
    pt.setPen(Qt.NoPen)
    pt.drawRoundedRect(2, 2, 60, 60, 16, 16)
    pt.setPen(QColor("white"))
    f = pt.font()
    f.setPixelSize(34)
    f.setBold(True)
    pt.setFont(f)
    pt.drawText(pm.rect(), Qt.AlignCenter, "判")
    pt.end()
    return QIcon(pm)


class StatusBubble(QWidget):
    """右下角极简浅色气泡：启动就绪 / 加载中 / 下载进度提示，不挡主窗口。"""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.lb = QLabel("", self)
        self.lb.setStyleSheet(
            "background:rgba(255,255,255,245); color:#1e293b; border:1px solid #cbd5e1;"
            "border-radius:10px; padding:9px 15px; font-size:13px;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.lb)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def say(self, text, seconds=0):
        if not text:
            self.hide()
            return
        self.lb.setText(text)
        self.lb.adjustSize()
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 20, scr.bottom() - self.height() - 20)
        self.show()
        self.raise_()
        if seconds:
            self._hide_timer.start(seconds * 1000)
        else:
            self._hide_timer.stop()


MODE_LABELS = [
    ("gguf", "标准：Q8_0 量化（约 1 秒/条，与原精度一致，默认）"),
    ("fast", "极速：Q4_K_M 量化（约 0.7 秒/条，低配省内存）"),
    ("fp32", "原精度：fp32（约 4.6 秒/条，内存 3.2 GB）"),
]

DOCK_LABELS = [
    ("inline", "紧贴微信最新消息正下方（默认，融入微信）"),
    ("sidebar", "吸附微信窗口右侧外缘（0 遮挡侧栏）"),
]


class TrayApp:
    def __init__(self, app):
        self.app = app
        self.bubble = StatusBubble()
        self.overlay = Overlay(logo_path=logo_path(), dock_mode=ui_settings.dock_mode())
        self.overlay.on_rejudge = self.judge_wechat
        self.overlay.on_clip = self.judge_clipboard

        self.engine = Engine()
        self.engine.failed.connect(self._on_failed)
        self.engine.result.connect(self._on_result)
        self.engine.loading.connect(lambda m: self.bubble.say(m))
        self.engine.ready.connect(lambda s: log.info("模型加载完成 %.1fs", s))

        self.dtype = self.engine.dtype
        self.tray = QSystemTrayIcon(app_icon(), app)
        self.tray.setToolTip("光之涌现 · 微信本地判断助手（打开微信自动实时判断）")
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._on_tray_click)
        self.tray.show()

        self.relation = "自定义"
        self.main_win = None
        self._auto = AutoWatch()
        self._auto.changed.connect(self._on_auto_frame)
        self._auto.ticked.connect(lambda m: log.info("自动跟随：%s", m))
        self._busy = False
        self._last_clean_text = ""

        self.hk = HotkeyThread([(1, 0x4A), (2, 0x4B)])
        self.hk.triggered.connect(self._on_hotkey)
        self.hk.failed.connect(self._on_hotkey_failed)
        self.hk.start()
        log.info("启动完成，engine=%s，权重目录=%s", getattr(self.engine, "engine_name", "?"), model_dir())

        self.bubble.say("光之涌现已启动 · 打开微信将在最新消息下方自动显示判断", 4)
        QTimer.singleShot(1200, self.ensure_weights)

        if ui_settings.autowatch():
            self._auto.start()
            log.info("自动跟随微信：已开启（支持微信 3.x / 4.x）")

    def _on_tray_click(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.judge_wechat()

    # ---------- 菜单 ----------
    def _build_menu(self):
        menu = QMenu()
        menu.addAction(QAction("立即判断当前微信（Ctrl+Alt+K）", menu, triggered=self.judge_wechat))
        menu.addAction(QAction("立即判断剪贴板（Ctrl+Alt+J）", menu, triggered=self.judge_clipboard))
        self.act_auto = QAction("自动跟随微信（前台实时判断）", menu, checkable=True)
        self.act_auto.setChecked(ui_settings.autowatch())
        self.act_auto.triggered.connect(self.toggle_autowatch)
        menu.addAction(self.act_auto)
        menu.addSeparator()

        # 显示位置切换
        dock_menu = menu.addMenu("判断条位置")
        dock_group = QActionGroup(dock_menu)
        dock_group.setExclusive(True)
        cur_dock = ui_settings.dock_mode()
        for dk, dlabel in DOCK_LABELS:
            da = QAction(dlabel, dock_menu, checkable=True)
            da.setChecked(dk == cur_dock)
            dock_group.addAction(da)
            dock_menu.addAction(da)
            da.triggered.connect(lambda _=False, m=dk: self.switch_dock(m))

        # 运行模式切换
        self.mode_menu = menu.addMenu("运行模式")
        self.mode_group = QActionGroup(self.mode_menu)
        self.mode_group.setExclusive(True)
        self.mode_actions = {}
        from core.local_client import fp32_available
        has_fp32 = fp32_available()
        for mode, label in MODE_LABELS:
            if mode == "fp32" and not has_fp32:
                continue
            a = QAction(label, self.mode_menu, checkable=True)
            self.mode_group.addAction(a)
            self.mode_menu.addAction(a)
            self.mode_actions[mode] = a
            a.triggered.connect(lambda _=False, m=mode: self.switch_mode(m))
        cur = ui_settings.engine()
        (self.mode_actions.get(cur) or self.mode_actions["gguf"]).setChecked(True)

        menu.addAction(QAction("改关系口径…", menu, triggered=self.pick_relation))
        menu.addSeparator()
        menu.addAction(QAction("打开模型目录", menu, triggered=self.open_model_dir))
        menu.addAction(QAction("查看日志", menu, triggered=self.open_log))
        menu.addSeparator()
        menu.addAction(QAction("退出", menu, triggered=self.quit))
        return menu

    def switch_dock(self, mode):
        ui_settings.set_dock_mode(mode)
        self.overlay.set_dock_mode(mode)
        self.bubble.say(
            "已切换：紧贴微信最新消息正下方" if mode == "inline" else "已切换：吸附微信右侧外缘", 3)

    # ---------- 权重 ----------
    def ensure_weights(self):
        mode = ui_settings.engine()
        d = model_dir()
        if weights_dl.is_ready(d, mode):
            return
        mb = weights_dl.total_bytes(mode) // 2**20
        self.bubble.say("首次使用：准备下载离线模型", 0)
        r = QMessageBox.question(
            None, "首次使用",
            f"还没下载离线模型（约 {mb} MB，只需一次，之后完全离线运行）。\n\n保存到：{d}\n\n现在下载吗？",
            QMessageBox.Yes | QMessageBox.No)
        if r != QMessageBox.Yes:
            self.bubble.say("暂未下载模型，右键托盘可随时打开模型目录", 6)
            return

        def on_prog(done, total):
            pct = 100 * done // max(1, total)
            self.bubble.say(f"正在下载离线模型 {pct}%  （{done/2**20:.0f}/{total/2**20:.0f} MB）")

        def on_log(m):
            log.info(m)

        th, box = weights_dl.ensure_async(d, on_prog, on_log, mode=mode)

        def tick():
            if not th.is_alive():
                timer.stop()
                if box.get("err"):
                    log.error("下载失败 %s", box["err"])
                    self.bubble.say("", 0)
                    QMessageBox.critical(None, "下载失败", f"{box['err']}\n\n也可手动放到：{d}")
                else:
                    self.bubble.say("离线模型已就绪，打开微信即可实时判断", 5)
                    log.info("下载完成")
        timer = QTimer()
        timer.timeout.connect(tick)
        timer.start(500)

    # ---------- 动作 ----------
    def judge_clipboard(self):
        raw = (QGuiApplication.clipboard().text() or "").strip()
        if not raw:
            self.overlay.show_error("剪贴板为空，先在微信里选中消息 Ctrl+C")
            return
        clean = raw[-600:] if len(raw) > 600 else raw
        latest = [s.strip() for s in clean.splitlines() if s.strip()][-1]
        log.info("判剪贴板 %d 字（截后 %d）", len(raw), len(clean))
        self.overlay.show_busy(f"剪贴板：「{latest[:22]}」")
        self.engine.submit(clean, self.relation, snippet=latest, manual_clip=True)

    def judge_wechat(self):
        clean, latest, err = ocr_mod.wechat_text()
        if err:
            log.warning("取微信文字失败：%s", err)
            self.overlay.show_error(err)
            return
        log.info("手动判微信 %d 字 | 最新：%s", len(clean), latest[:30])
        self._last_clean_text = clean
        self.overlay.show_busy(f"刚读到：「{latest[:24]}」")
        self.engine.submit(clean, self.relation, snippet=latest, manual_clip=False)

    def toggle_autowatch(self, on):
        ui_settings.set_autowatch(bool(on))
        if on:
            self._auto.start()
            self.bubble.say("自动跟随已开启：打开微信有新消息自动判断", 4)
        else:
            self._auto.stop()
            self.overlay.hide()
            self.bubble.say("自动跟随已暂停，随时可右键或热键手动判断", 4)
        log.info("自动跟随 → %s", "开" if on else "关")

    def _on_auto_frame(self, img):
        if self._busy:
            return
        self._busy = True

        def work():
            tmp = os.path.join(os.environ.get("TEMP", "."), "le_auto.png")
            try:
                img.save(tmp, "PNG")
                raw = ocr_mod.text_from_file(tmp)
                if raw is None:
                    self.engine.failed.emit("未检测到离线 OCR 引擎")
                    return
                clean, latest = ocr_mod.clean_chat_text(raw)
                if not clean or clean == self._last_clean_text:
                    return
                self._last_clean_text = clean
                log.info("自动跟随读到 %d 字 | 最新：%s", len(clean), latest[:30])
                self.engine.submit(clean, self.relation, snippet=latest, manual_clip=False)
            except Exception as e:
                log.warning("自动跟随 OCR 失败：%r", e)
            finally:
                self._busy = False

        threading.Thread(target=work, daemon=True).start()

    def switch_mode(self, mode):
        if mode == "fp32" and not getattr(self.engine, "has_fp32", True):
            self.bubble.say("轻装版不含原精度引擎，请在标准 Q8_0 / 极速 Q4 间切换", 5)
            return
        ui_settings.set_engine(mode)
        got = self.engine.set_engine(mode)
        log.info("切运行模式 %s（实际生效 %s）", mode, got)
        label = dict(MODE_LABELS).get(mode, mode)
        self.bubble.say(f"已切到 {label}", 5)

    def open_model_dir(self):
        d = model_dir()
        os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def open_log(self):
        os.makedirs(LOG_DIR, exist_ok=True)
        if not os.path.exists(LOG_PATH):
            open(LOG_PATH, "a", encoding="utf-8").close()
        os.startfile(LOG_PATH)

    def pick_relation(self):
        opts = ["自定义", "恋人", "家人", "同事", "领导", "客户", "朋友"]
        cur = opts.index(self.relation) if self.relation in opts else 0
        t, ok = QInputDialog.getItem(None, "关系口径", "按什么关系判：", opts, cur, False)
        if ok:
            self.relation = t
            self.bubble.say(f"关系口径已切为：{t}", 3)
            log.info("关系口径 → %s", t)

    # ---------- 回调 ----------
    def _on_result(self, r):
        r["_relation"] = self.relation
        self.overlay.show_result(r, manual_clip=bool(r.get("_manual_clip")))
        it = r["answers"]["true_intent"]
        log.info("结果 %s %.2f → %s | 摘要=%s",
                 it["choice"], it["confidence"], r["answers"]["best_action"]["choice"],
                 (r.get("_snippet") or "")[:24])

    def _on_failed(self, msg):
        log.error("失败：%s", msg)
        self.bubble.say("", 0)
        self.overlay.show_error(msg)

    def _on_hotkey_failed(self, msg):
        log.warning("热键：%s", msg)

    def _on_hotkey(self, hid):
        (self.judge_clipboard if hid == 1 else self.judge_wechat)()

    def quit(self):
        try:
            self._auto.stop()
        except Exception:
            pass
        try:
            self.hk.stop()
        except Exception:
            pass
        try:
            from core import gguf_client
            gguf_client.shutdown()
        except Exception:
            pass
        self.tray.hide()
        self.app.quit()


def main():
    QApplication.setQuitOnLastWindowClosed(False)
    app = QApplication(sys.argv)
    app.setApplicationName("LightEmerge 判断")
    if not acquire_single_instance():
        # 已有实例在运行，不再重复启动 5 个托盘图标造成热键冲突
        sys.exit(0)
    try:
        TrayApp(app)
    except Exception:
        log.exception("启动失败")
        raise
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
