# -*- coding: utf-8 -*-
"""LightEmerge 判断窗：贴一段聊天记录，出「意思 / 你该怎么办 / 诈骗提醒」。

一条消息只跑一次前向（意图 6 选 1），动作由意图类别的常量表给出，红灯只在
「异常套路风险」命中时亮。为什么不是三色灯：那需要模型判「要不要当回事」，
0.8B 在这个是非题上 p 值全挤在 0.35–0.51，等于抛硬币 —— 画三色就是假精度。

用法：双击 一键启动.bat，或者 python lite_window.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QThread, QTimer, Signal              # noqa: E402
from PySide6.QtGui import QFont                                # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QHBoxLayout,   # noqa: E402
                               QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from core.lite_adapter import analyze                            # noqa: E402


class Worker(QThread):
    done = Signal(object, float)
    failed = Signal(str)

    def __init__(self, text: str):
        super().__init__()
        self.text = text

    def run(self):
        try:
            t0 = time.time()
            r = analyze([("her", self.text)], "自定义")
            a = r["answers"]
            intent = a["true_intent"]
            action = a["best_action"]
            cards = [
                (intent["choice"], [(intent["choice"], intent["confidence"])]),
                (action["choice"], [(action["choice"], action["confidence"])]),
                ("⚠ 疑似诈骗套路，别在聊天里转账或发验证码" if r.get("scam_alert") else "未发现骗子话术特征", []),
            ]
            self.done.emit(cards, time.time() - t0)
        except Exception as e:                                  # noqa: BLE001
            self.failed.emit(f"{type(e).__name__}: {e}")


class Card(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        self.setStyleSheet("#card{background:#ffffff;border:1px solid #e6e6e6;border-radius:10px;}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(6)
        self.t = QLabel(title)
        self.t.setStyleSheet("color:#888;font-size:12px;")
        self.h = QLabel("—")
        self.h.setFont(QFont("Microsoft YaHei", 16, QFont.Weight.DemiBold))
        self.h.setWordWrap(True)
        self.b = QLabel("")
        self.b.setStyleSheet("color:#555;font-size:12px;")
        lay.addWidget(self.t)
        lay.addWidget(self.h)
        lay.addWidget(self.b)

    def update(self, head: str, pairs, note: str = ""):
        top_p = pairs[0][1] if pairs else 0.0
        unsure = bool(pairs) and top_p < 0.45      # 模型自己犹豫时直接说拿不准，不装确定
        color = "#c0392b" if head.startswith("⚠") else ("#1b1b1b" if not unsure else "#6b6b6b")
        self.h.setText(head + ("   · 拿不准" if unsure else ""))
        self.h.setStyleSheet(f"color:{color};")
        line = "    ".join(f"{name} {p*100:.0f}%" for name, p in pairs)
        self.b.setText(line + ("\n" + note if note else ""))


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LightEmerge 判断 · 本地离线")
        self.resize(520, 560)
        self.last_text = ""
        self.worker = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        self.box = QPlainTextEdit()
        self.box.setPlaceholderText("把聊天记录贴进来，或点下面的「读剪贴板」。\n微信里选中消息 Ctrl+C，这里会自动跳出来结果。")
        self.box.setFont(QFont("Microsoft YaHei", 11))
        self.box.setFixedHeight(130)
        root.addWidget(self.box)

        row = QHBoxLayout()
        self.btn = QPushButton("读剪贴板")
        self.btn.clicked.connect(lambda: self.pull(force=True))
        self.go = QPushButton("判断")
        self.go.clicked.connect(lambda: self.judge(self.box.toPlainText()))
        self.chk = QCheckBox("自动跟随剪贴板")
        self.chk.setChecked(True)
        row.addWidget(self.btn)
        row.addWidget(self.go)
        row.addWidget(self.chk)
        row.addStretch(1)
        root.addLayout(row)

        self.c1 = Card("① 这句话的意思")
        self.c2 = Card("② 你该怎么办")
        self.c3 = Card("③ 诈骗提醒")
        for c in (self.c1, self.c2, self.c3):
            root.addWidget(c)

        self.status = QLabel("待命。模型首次加载约 25 秒，之后每条 4–10 秒。")
        self.status.setStyleSheet("color:#999;font-size:12px;")
        root.addWidget(self.status)
        root.addStretch(1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pull)
        self.timer.start(900)

    def pull(self, force=False):
        if not self.chk.isChecked() and not force:
            return
        cb = QApplication.clipboard()
        txt = (cb.text() or "").strip()
        if len(txt) < 6 or txt == self.last_text:
            return
        self.last_text = txt
        self.box.setPlainText(txt)
        self.judge(txt)

    def judge(self, txt: str):
        txt = (txt or "").strip()
        if len(txt) < 6:
            self.status.setText("先贴一段聊天记录。")
            return
        if self.worker and self.worker.isRunning():
            return
        self.status.setText("判断中…（CPU 约 4–10 秒）")
        self.worker = Worker(txt)
        self.worker.done.connect(self.show_result)
        self.worker.failed.connect(lambda m: self.status.setText("失败：" + m))
        self.worker.start()

    def show_result(self, cards, secs):
        for card, (head, pairs) in zip((self.c1, self.c2, self.c3), cards):
            card.update(head, pairs)
        self.status.setText(f"完成，{secs:.1f} 秒 · 全程离线，没有上传任何内容")


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet("QWidget{background:#f6f7f9;} QPlainTextEdit{background:#fff;border:1px solid #e6e6e6;border-radius:10px;padding:8px;}")
    w = Window()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
