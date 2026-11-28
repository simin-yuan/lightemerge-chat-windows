# -*- coding: utf-8 -*-
"""微信原生浅色判断条：紧贴 PC 微信最新消息正下方（输入框正上方），或吸附微信右侧外缘。
纯 PySide6 原生控件，无 GPL 依赖；随微信自动跟随与显隐，绝不孤零零挡在别的软件上。
"""
import os
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGraphicsDropShadowEffect
from PySide6.QtGui import QColor

BAR_QSS = """
#bar {
    background: rgba(255, 255, 255, 248);
    border: 1px solid #dfe3ea;
    border-radius: 10px;
}
#brand { color: #64748b; font-size: 11px; font-weight: 600; }
#snippet { color: #334155; font-size: 12px; }
#advice { color: #1e293b; font-size: 12px; font-weight: 500; }
#second { color: #64748b; font-size: 11px; }
#danger { color: #dc2626; font-size: 12px; font-weight: 700; }
QPushButton {
    background: #f1f5f9;
    color: #475569;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
}
QPushButton:hover { background: #e2e8f0; color: #0f172a; }
"""

PILL_STYLES = {
    "轻松闲聊": ("#e8f8f0", "#137333", "#bbf7d0"),
    "推进正事": ("#ebf4ff", "#1d4ed8", "#bfdbfe"),
    "试探诉求": ("#eef2ff", "#4338ca", "#c7d2fe"),
    "情感倾诉": ("#fdf2f8", "#be185d", "#fbcfe8"),
    "施压推脱": ("#fff7ed", "#c2410c", "#fed7aa"),
    "异常套路风险": ("#fef2f2", "#dc2626", "#fecaca"),
}


def _pill_qss(intent: str) -> str:
    bg, fg, bd = PILL_STYLES.get(intent, ("#f1f5f9", "#334155", "#cbd5e1"))
    return (
        f"background:{bg}; color:{fg}; border:1px solid {bd}; "
        f"border-radius:6px; padding:1px 8px; font-size:12px; font-weight:700;"
    )


class Overlay(QWidget):
    """贴合微信聊天区底部的极简浅色判断条（也可切右侧外缘吸附）。"""

    def __init__(self, logo_path: str = "", dock_mode: str = "sidebar"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(BAR_QSS)

        self._dock_mode = dock_mode if dock_mode in ("inline", "sidebar") else "sidebar"
        self._has_content = False
        self._user_dismissed = False
        self._manual_mode = False
        self._drag = None
        self._custom_pos = False

        wrap = QVBoxLayout(self)
        wrap.setContentsMargins(6, 4, 6, 6)
        self.card = QWidget()
        self.card.setObjectName("bar")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(14)
        shadow.setOffset(0, 2)
        shadow.setColor(QColor(15, 23, 42, 34))
        self.card.setGraphicsEffect(shadow)
        wrap.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(11, 7, 10, 7)
        lay.setSpacing(4)

        # 第一行：光之涌现 Logo + 刚读到的最新消息摘要 + 极简操作按钮
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.lb_logo = QLabel()
        self.lb_logo.setFixedSize(16, 16)
        if logo_path and os.path.exists(logo_path):
            pm = QIcon(logo_path).pixmap(16, 16)
            if not pm.isNull():
                self.lb_logo.setPixmap(pm)
        row1.addWidget(self.lb_logo)

        self.lb_brand = QLabel("光之涌现")
        self.lb_brand.setObjectName("brand")
        row1.addWidget(self.lb_brand)

        self.lb_snippet = QLabel("等待微信新消息…")
        self.lb_snippet.setObjectName("snippet")
        row1.addWidget(self.lb_snippet, 1)

        self.btn_re = QPushButton("重读")
        self.btn_clip = QPushButton("判剪贴板")
        self.btn_close = QPushButton("×")
        self.btn_close.setFixedWidth(24)
        row1.addWidget(self.btn_re)
        row1.addWidget(self.btn_clip)
        row1.addWidget(self.btn_close)
        lay.addLayout(row1)

        # 第二行：主判断胶囊 + 次选概率 + 一句话动作建议
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.lb_pill = QLabel("就绪")
        self.lb_pill.setStyleSheet(_pill_qss("推进正事"))
        row2.addWidget(self.lb_pill)

        self.lb_second = QLabel("")
        self.lb_second.setObjectName("second")
        row2.addWidget(self.lb_second)

        self.lb_advice = QLabel("")
        self.lb_advice.setObjectName("advice")
        row2.addWidget(self.lb_advice, 1)
        lay.addLayout(row2)

        # 仅在命中有风险时才出现的醒目红条
        self.lb_danger = QLabel("")
        self.lb_danger.setObjectName("danger")
        self.lb_danger.setWordWrap(True)
        self.lb_danger.hide()
        lay.addWidget(self.lb_danger)

        self.btn_close.clicked.connect(self._dismiss)
        self.btn_re.clicked.connect(lambda: self.on_rejudge and self.on_rejudge())
        self.btn_clip.clicked.connect(lambda: self.on_clip and self.on_clip())
        self.on_rejudge = None
        self.on_clip = None

        # 每 250ms 静默同步微信窗口位置与前台状态：微信切走/最小化就自动藏起来，绝不悬空挡别的软件
        self._follow_timer = QTimer(self)
        self._follow_timer.setInterval(250)
        self._follow_timer.timeout.connect(self._sync_wechat)
        self._follow_timer.start()

        # 手动判剪贴板且微信没开时的自动收起计时
        self._manual_timer = QTimer(self)
        self._manual_timer.setSingleShot(True)
        self._manual_timer.timeout.connect(self.hide)

    def set_dock_mode(self, mode: str):
        if mode in ("inline", "sidebar"):
            self._dock_mode = mode
            self._custom_pos = False
            if self.isVisible():
                self._snap()

    def _dismiss(self):
        self._user_dismissed = True
        self.hide()

    def show_busy(self, hint: str = "正在分析最新消息…"):
        self._user_dismissed = False
        self._has_content = True
        self.lb_snippet.setText(hint)
        self.lb_pill.setText("分析中…")
        self.lb_pill.setStyleSheet(_pill_qss("推进正事"))
        self.lb_second.setText("")
        self.lb_advice.setText("纯本地离线计算（约 1 秒）")
        self.lb_danger.hide()
        self._snap()
        self.show()
        self.raise_()

    def show_result(self, r: dict, manual_clip: bool = False):
        self._user_dismissed = False
        self._has_content = True
        self._manual_mode = manual_clip
        a = r["answers"]
        it = a["true_intent"]
        intent = it["choice"]
        conf = float(it["confidence"])
        action = a["best_action"]["choice"]

        # 展示读到的具体一句话，让用户一眼看懂它在判哪条消息
        snip = (r.get("_snippet") or r.get("_text") or "").replace("\n", " ").strip()
        if len(snip) > 26:
            snip = snip[:26] + "…"
        prefix = "剪贴板" if manual_clip else "刚读到"
        self.lb_snippet.setText(f"{prefix}：「{snip}」" if snip else f"{prefix}消息")

        self.lb_pill.setText(f"{intent} {conf:.0%}")
        self.lb_pill.setStyleSheet(_pill_qss(intent))

        # 显示次选概率，信息透明且不突兀
        top2 = it.get("top2") or []
        if len(top2) >= 2:
            sec_label, sec_p = top2[1]
            self.lb_second.setText(f"次选：{sec_label} {sec_p:.0%}")
            self.lb_second.show()
        else:
            self.lb_second.hide()

        if r.get("scam_alert"):
            self.lb_advice.setText("建议：警惕核实，勿轻信")
            self.lb_danger.setText("⚠ 疑似高危套路/诈骗话术 —— 请勿转账、勿点陌生链接、勿发验证码")
            self.lb_danger.show()
        else:
            self.lb_danger.hide()
            if conf < 0.45:
                self.lb_advice.setText(f"参考倾向：{action}（语境较短）")
            else:
                self.lb_advice.setText(f"建议：{action}")

        self._snap()
        self.show()
        self.raise_()
        if manual_clip:
            self._manual_timer.start(12000)
        else:
            self._manual_timer.stop()

    def show_error(self, msg: str):
        self._user_dismissed = False
        self._has_content = True
        self._manual_mode = True
        self.lb_snippet.setText("提示")
        self.lb_pill.setText("暂未识别")
        self.lb_pill.setStyleSheet(_pill_qss("施压推脱"))
        self.lb_second.hide()
        self.lb_advice.setText(msg[:60])
        self.lb_danger.hide()
        self._snap()
        self.show()
        self.raise_()
        self._manual_timer.start(6000)

    def _snap(self):
        from app.win32_utils import find_wechat_qt_rect, work_area
        ax, ay, aw, ah = work_area()
        wx = find_wechat_qt_rect()
        if self._custom_pos and not wx:
            return
        if wx:
            wx_x, wx_y, wx_w, wx_h = wx
            if self._dock_mode == "inline":
                # 紧贴微信聊天区最底部（最新消息正下方、输入框工具栏正上方），严丝合缝融入微信
                chat_left = wx_x + int(wx_w * 0.31) + 8
                bar_w = max(360, min(int(wx_w * 0.69) - 16, aw - 20))
                self.setFixedWidth(bar_w)
                self.adjustSize()
                bar_h = max(58, self.sizeHint().height())
                # 微信底部输入框高度约占窗高 23%（约 155–185px），把条精准压在输入框分割线上方 4px
                input_h = max(140, min(int(wx_h * 0.24), 210))
                x = max(ax + 4, min(chat_left, ax + aw - bar_w - 4))
                y = max(ay + 40, min(wx_y + wx_h - input_h - bar_h - 4, ay + ah - bar_h - 4))
            else:
                # 吸附在微信窗口右侧外缘，0 像素遮挡微信聊天区
                bar_w = 340
                self.setFixedWidth(bar_w)
                self.adjustSize()
                bar_h = max(62, self.sizeHint().height())
                right_x = wx_x + wx_w + 8
                if right_x + bar_w <= ax + aw - 4:
                    x = right_x
                else:
                    # 右侧贴屏幕边时改贴微信左侧外缘，仍不遮挡微信
                    x = max(ax + 4, wx_x - bar_w - 8)
                y = max(ay + 8, min(wx_y + wx_h - bar_h - 140, ay + ah - bar_h - 8))
        else:
            bar_w = 420
            self.setFixedWidth(bar_w)
            self.adjustSize()
            bar_h = max(62, self.sizeHint().height())
            x = ax + aw - bar_w - 20
            y = ay + ah - bar_h - 24
        self.move(int(x), int(y))

    def _sync_wechat(self):
        """保持判断条与微信同步移动、切出微信自动隐身、切回微信自动贴合。"""
        if not self._has_content or self._user_dismissed:
            return
        if self._manual_mode:
            return
        from app.win32_utils import find_wechat_hwnd, is_foreground, is_our_foreground
        hwnd = find_wechat_hwnd()
        our = {int(self.winId())}
        wechat_active = bool(hwnd and (is_foreground(hwnd) or is_our_foreground(our)))
        if not wechat_active:
            if self.isVisible():
                self.hide()
            return
        if not self._custom_pos:
            self._snap()
        if not self.isVisible():
            self.show()
            self.raise_()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._custom_pos = True
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
