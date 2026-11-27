# -*- coding: utf-8 -*-
"""贴边悬浮窗：无边框、置顶、半透明卡片。纯 PySide6 原生控件。"""
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QGuiApplication, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QHBoxLayout, QPushButton

CARD_QSS = """
#card { background: rgba(28, 30, 34, 235); border: 1px solid rgba(255,255,255,28); border-radius: 14px; }
#intent { color: #8fd3ff; font-size: 17px; font-weight: 600; }
#action { color: #ffffff; font-size: 15px; }
#note   { color: #9aa0a8; font-size: 12px; }
#danger { color: #ff6b6b; font-size: 13px; font-weight: 600; }
QPushButton { background: rgba(255,255,255,22); color: #d8dbe0; border: none;
              border-radius: 8px; padding: 4px 10px; font-size: 12px; }
QPushButton:hover { background: rgba(255,255,255,40); }
"""


class Overlay(QWidget):
    """贴边卡片。show_result() 传一条判断结果，超时自动收起。"""

    HOLD_MS = 9000

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(CARD_QSS)
        self.setFixedWidth(340)

        wrap = QVBoxLayout(self); wrap.setContentsMargins(0, 0, 0, 0)
        card = QWidget(); card.setObjectName("card"); wrap.addWidget(card)
        lay = QVBoxLayout(card); lay.setContentsMargins(16, 13, 16, 12); lay.setSpacing(7)

        self.lb_intent = QLabel("—"); self.lb_intent.setObjectName("intent")
        self.lb_action = QLabel(""); self.lb_action.setObjectName("action"); self.lb_action.setWordWrap(True)
        self.lb_danger = QLabel(""); self.lb_danger.setObjectName("danger"); self.lb_danger.setWordWrap(True)
        self.lb_note = QLabel(""); self.lb_note.setObjectName("note")
        for w in (self.lb_intent, self.lb_action, self.lb_danger, self.lb_note):
            lay.addWidget(w)

        bar = QHBoxLayout(); bar.addStretch(1)
        self.btn_re = QPushButton("重判"); self.btn_close = QPushButton("收起")
        bar.addWidget(self.btn_re); bar.addWidget(self.btn_close); lay.addLayout(bar)

        self.btn_close.clicked.connect(self.hide)
        self.btn_re.clicked.connect(lambda: self.rejudge and self.rejudge())
        self.rejudge = None

        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.timeout.connect(self.hide)
        self._drag = None

    # ---- 结果渲染 ----
    def show_result(self, r):
        a = r["answers"]; it = a["true_intent"]
        conf = it["confidence"]
        self.lb_intent.setText(f'{it["choice"]}   把握 {conf:.0%}')
        # 判不准时不硬给动作：动作是从意图类别推出来的，意图都拿不准，动作就是假的
        if conf < 0.45:
            self.lb_action.setText("建议：先别急着回话，看清楚再说")
        else:
            self.lb_action.setText("建议：" + a["best_action"]["choice"])
        if r.get("scam_alert"):
            self.lb_danger.setText("⚠ 疑似" + "、".join(r["scam_alert"]) + "——先别转账、别给验证码")
            self.lb_danger.show()
        else:
            self.lb_danger.hide()
        self.lb_note.setText("判不准：模型把握不到 45%，动作仅供参考" if conf < 0.45 else "")
        self.adjustSize()
        self._snap()
        self.show(); self.raise_()
        self._timer.start(self.HOLD_MS)

    def show_error(self, msg):
        self.lb_intent.setText("判断失败"); self.lb_action.setText(msg[:120])
        self.lb_danger.hide(); self.lb_note.setText("")
        self.adjustSize(); self._snap(); self.show(); self.raise_()
        self._timer.start(self.HOLD_MS)

    # ---- 贴边定位 ----
    def _snap(self):
        from app.win32_utils import find_wechat_rect, work_area
        ax, ay, aw, ah = work_area()
        wx = find_wechat_rect()
        w, h = self.width(), max(self.sizeHint().height(), self.height())
        gap = 10
        if wx:
            x = min(wx[0] + wx[2] + gap, ax + aw - w - 4)
            y = max(ay + 8, min(wx[1] + 60, ay + ah - h - 8))
        else:
            x = ax + aw - w - 16; y = ay + 80
        self.move(int(x), int(y))

    # ---- 拖动 ----
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
