# -*- coding: utf-8 -*-
"""托盘常驻版：热键 → 判断 → 贴边卡片。纯 PySide6，不注入微信、不 Hook。

设计上的两条硬规矩：
1. 热键只是加速器，不是唯一入口。菜单里每一项都能鼠标点到——热键被别的软件占用时，
   用户依然能把事做完，而不是对着一动不动的小图标怀疑程序死了。
2. 加载和下载都必须有可见动静。模型首次加载约 30 秒，下载 1.4 GB，这段时间没有反馈，
   用户只会以为卡死然后强杀进程——那才是最坏的结果。
"""
import logging
import os
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QInputDialog, QLabel, QMenu, QMessageBox,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.engine import Engine
from app.hotkey import HotkeyThread
from app.overlay import Overlay
from app import ocr as ocr_mod
from app import weights_dl, settings as ui_settings
from app.autowatch import AutoWatch

LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "LightEmerge")
LOG_PATH = os.path.join(LOG_DIR, "lightemerge.log")


def setup_log():
    """自己给具名 logger 挂 handler。

    不用 basicConfig：只要之前有任何一个库动过 root logger，basicConfig 就是空操作，
    结果是「日志菜单能打开、里面一个字都没有」——这比没有日志更误导人（打包版实测踩过）。
    """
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


class StatusBubble(QWidget):
    """右下角的小提示条：加载中 / 下载中 都靠它给动静，不弹模态框挡人。"""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.lb = QLabel("", self)
        self.lb.setStyleSheet(
            "background:rgba(24,26,31,230); color:#f2f4f8; border-radius:10px;"
            "padding:10px 16px; font-size:13px;")
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(self.lb)
        self._hide_timer = QTimer(self); self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def say(self, text, seconds=0):
        if not text:
            self.hide()
            return
        self.lb.setText(text)
        self.lb.adjustSize()
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 24, scr.bottom() - self.height() - 24)
        self.show(); self.raise_()
        if seconds:
            self._hide_timer.start(seconds * 1000)


MODE_LABELS = [
    ("gguf", "标准：Q8_0 量化（1.0 秒/条，判定与 fp32 一致，默认）"),
    ("fast", "极速：Q4_K_M 量化（0.7 秒/条，边界题可能变）"),
    ("fp32", "原精度：fp32（约 4.6 秒/条，内存 3.2 GB）"),
]


class TrayApp:
    def __init__(self, app):
        self.app = app
        self.bubble = StatusBubble()
        self.overlay = Overlay()
        self.engine = Engine()
        self.engine.failed.connect(self._on_failed)
        self.engine.result.connect(self._on_result)
        self.engine.loading.connect(lambda m: self.bubble.say(m))
        self.engine.ready.connect(lambda s: log.info("模型加载完成 %.1fs", s))

        self.dtype = self.engine.dtype          # 建菜单时要用到，必须先于 _build_menu
        self.tray = QSystemTrayIcon(app_icon(), app)
        self.tray.setToolTip("LightEmerge 判断 · Ctrl+Alt+J 判剪贴板 / Ctrl+Alt+K 判微信窗口")
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(
            lambda r: self.tray.showMessage(
                "LightEmerge 判断",
                "Ctrl+Alt+J 判剪贴板 · Ctrl+Alt+K 判微信窗口（热键不灵时可右键菜单点）",
                QSystemTrayIcon.Information, 5000)
            if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

        self.relation = "自定义"
        self.main_win = None
        self._auto = AutoWatch()
        self._auto.changed.connect(self._on_auto_frame)
        self._auto.ticked.connect(lambda m: log.info("自动跟随：%s", m))
        self._busy = False              # 同一时刻只跑一次 OCR+判断，别叠着烧 CPU
        self.hk = HotkeyThread([(1, 0x4A), (2, 0x4B)])
        self.hk.triggered.connect(self._on_hotkey)
        self.hk.failed.connect(self._on_hotkey_failed)
        self.hk.start()
        log.info("启动完成，dtype=%s，权重目录=%s", self.dtype, model_dir())

        QTimer.singleShot(1200, self.ensure_weights)

        if ui_settings.autowatch():
            self._auto.start()
            log.info("自动跟随微信：已开启（微信前台时每 2 秒比对一次画面）")

    # ---------- 菜单 ----------
    def _build_menu(self):
        menu = QMenu()
        act_clip = QAction("立即判断剪贴板（Ctrl+Alt+J）", menu, triggered=self.judge_clipboard)
        act_wechat = QAction("截屏判断当前微信（Ctrl+Alt+K）", menu, triggered=self.judge_wechat)
        menu.addAction(act_clip)
        menu.addAction(act_wechat)
        self.act_auto = QAction("自动跟随微信（前台才看）", menu, checkable=True)
        self.act_auto.setChecked(ui_settings.autowatch())
        self.act_auto.triggered.connect(self.toggle_autowatch)
        menu.addAction(self.act_auto)
        menu.addSeparator()

        self.mode_menu = menu.addMenu("运行模式")
        self.mode_group = QActionGroup(self.mode_menu)
        self.mode_group.setExclusive(True)
        # 三档按「稳 → 快 → 原精度」排，默认勾第一档；数字都是本机 12 核实测，不是估的
        self.mode_actions = {}
        from core.local_client import fp32_available
        has_fp32 = fp32_available()
        for mode, label in MODE_LABELS:
            if mode == "fp32" and not has_fp32:
                continue                      # 轻装版没带 torch，这一档不列出来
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
        menu.addAction(QAction("打开主窗口", menu, triggered=self.open_main))
        menu.addSeparator()
        menu.addAction(QAction("退出", menu, triggered=self.quit))
        return menu

    # ---------- 权重 ----------
    def ensure_weights(self):
        mode = ui_settings.engine()
        d = model_dir()
        if weights_dl.is_ready(d, mode):
            return
        mb = weights_dl.total_bytes(mode) // 2**20
        self.bubble.say("首次使用：还没下载模型", 0)
        r = QMessageBox.question(
            None, "首次使用",
            f"还没下载模型（约 {mb} MB，只需一次，之后完全离线）。\n\n保存到：{d}\n\n现在下载吗？",
            QMessageBox.Yes | QMessageBox.No)
        if r != QMessageBox.Yes:
            self.bubble.say("没下载模型：按热键会提示，右键菜单→打开模型目录可手动放", 8)
            return
        state = {"done": 0, "total": 1, "file": ""}

        def on_prog(done, total):
            state["done"], state["total"] = done, total
            pct = 100 * done // max(1, total)
            self.bubble.say(f"正在下载模型 {pct}%  （{done/2**20:.0f}/{total/2**20:.0f} MB）")

        def on_log(m):
            log.info(m)
            if m.startswith("下载"):
                state["file"] = m

        th, box = weights_dl.ensure_async(d, on_prog, on_log, mode=mode)

        def tick():
            if not th.is_alive():
                timer.stop()
                if box.get("err"):
                    log.error("下载失败 %s", box["err"])
                    self.bubble.say("", 0)
                    QMessageBox.critical(None, "下载失败",
                                         f"{box['err']}\n\n也可以手动放到：{d}")
                else:
                    self.bubble.say("模型已就绪，按 Ctrl+Alt+J 开始", 6)
                    log.info("下载完成")
        timer = QTimer(); timer.timeout.connect(tick); timer.start(500)

    # ---------- 动作 ----------
    def judge_clipboard(self):
        txt = (QGuiApplication.clipboard().text() or "").strip()
        if not txt:
            self.overlay.show_error("剪贴板是空的——先在微信里选中消息 Ctrl+C")
            return
        log.info("判剪贴板 %d 字", len(txt))
        self.overlay.lb_intent.setText("正在判断…"); self.overlay.show()
        self.engine.submit(txt, self.relation)

    def judge_wechat(self):
        txt, err = ocr_mod.wechat_text()
        if err:
            log.warning("取微信文字失败：%s", err)
            if txt:
                pass
            else:
                self.overlay.show_error(err)
                return
        self.overlay.lb_intent.setText("正在判断…"); self.overlay.show()
        self.engine.submit(txt, self.relation)

    def toggle_autowatch(self, on):
        """菜单里那个勾：开=跟随微信，关=只留手动热键。立刻生效，写进偏好。"""
        ui_settings.set_autowatch(bool(on))
        if on:
            self._auto.start()
            self.bubble.say("自动跟随已开启：微信在前台时，有新消息就自己判", 5)
        else:
            self._auto.stop()
            self.bubble.say("自动跟随已暂停，热键照旧可用", 4)
        log.info("自动跟随 → %s", "开" if on else "关")

    def _on_auto_frame(self, img):
        """自动跟随送来一帧聊天区图像：后台 OCR，再交给推理线程。"""
        if self._busy:
            return
        self._busy = True
        self.overlay.lb_intent.setText("微信有新消息，正在判断…")
        self.overlay.show()

        def work():
            import threading
            tmp = os.path.join(os.environ.get("TEMP", "."), "le_auto.png")
            try:
                img.save(tmp, "PNG")
                txt = ocr_mod.text_from_pixmap_file(tmp)
                if txt is None:
                    self.engine.failed.emit("没装离线 OCR：pip install rapidocr-onnxruntime")
                    return
                txt = txt.strip()
                if not txt:
                    return
                log.info("自动跟随取到 %d 字", len(txt))
                self.engine.submit(txt, self.relation)
            except Exception as e:
                log.warning("自动跟随 OCR 失败：%r", e)
            finally:
                self._busy = False

        threading.Thread(target=work, daemon=True).start()

    def switch_mode(self, mode):
        """切运行模式：写偏好 → 换后端 → 清已加载模型，下一次判断按新模式跑。"""
        if mode == "fp32" and not getattr(self.engine, "has_fp32", True):
            self.bubble.say("轻装版不含原精度引擎（torch 已移除），请在标准/极速之间选", 6)
            return
        ui_settings.set_engine(mode)
        got = self.engine.set_engine(mode)
        log.info("切运行模式 %s（实际生效 %s）", mode, got)
        label = dict(MODE_LABELS).get(mode, mode)
        if got == "gguf" and mode in ("gguf", "fast"):
            self.bubble.say(f"已切到 {label}，下次判断时生效", 6)
        elif mode != "fp32" and got == "fp32":
            self.bubble.say("GGUF 不可用（缺权重或 llama-server），已回落原精度 fp32", 9)
        else:
            self.bubble.say(f"已切到 {label}，下次判断时重新加载", 6)
        self.tray.setToolTip(f"LightEmerge 判断 · {label}")

    def open_model_dir(self):
        d = model_dir(); os.makedirs(d, exist_ok=True)
        os.startfile(d)

    def open_log(self):
        os.makedirs(LOG_DIR, exist_ok=True)
        if not os.path.exists(LOG_PATH):
            open(LOG_PATH, "a", encoding="utf-8").close()
        os.startfile(LOG_PATH)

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
        cur = opts.index(self.relation) if self.relation in opts else 0
        t, ok = QInputDialog.getItem(None, "关系口径", "按什么关系判：", opts, cur, False)
        if ok:
            self.relation = t
            self.tray.setToolTip(f"LightEmerge 判断 · {t} · {self.dtype}")
            log.info("关系口径 → %s", t)

    # ---------- 回调 ----------
    def _on_result(self, r):
        r["_relation"] = self.relation
        self.overlay.show_result(r)
        it = r["answers"]["true_intent"]
        log.info("结果 %s %.2f → %s", it["choice"], it["confidence"],
                 r["answers"]["best_action"]["choice"])

    def _on_failed(self, msg):
        log.error("失败：%s", msg)
        self.bubble.say("", 0)
        self.overlay.show_error(msg)

    def _on_hotkey_failed(self, msg):
        log.warning("热键：%s", msg)
        self.tray.showMessage(
            "热键被占用", f"{msg}\n右键托盘图标可以直接点「判断剪贴板」，功能不受影响。",
            QSystemTrayIcon.Warning, 8000)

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
        self.tray.hide(); self.app.quit()


def main():
    QApplication.setQuitOnLastWindowClosed(False)
    app = QApplication(sys.argv)
    app.setApplicationName("LightEmerge 判断")
    try:
        TrayApp(app)
    except Exception:
        log.exception("启动失败")
        raise
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
