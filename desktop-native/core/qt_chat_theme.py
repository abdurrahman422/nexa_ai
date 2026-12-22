"""Static native Qt workspace; no web engine, 3D or animation loop."""
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from PyQt6.QtCore import Qt, QSize, pyqtSignal, QObject, QVariantAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPainterPath
from PyQt6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QFrame, QScrollArea

BRAND_DIR = Path(__file__).resolve().parents[1] / 'config'


@lru_cache(maxsize=1)
def emblem():
    return QIcon(str(BRAND_DIR / 'nexa-emblem.png'))


def text(value, size=11, color='#e8e3ef', bold=False):
    w = QLabel(value)
    w.setFont(QFont('Segoe UI', size, QFont.Weight.DemiBold if bold else QFont.Weight.Normal))
    w.setStyleSheet(f'color:{color};background:transparent;border:0;')
    return w

@lru_cache(maxsize=64)
def icon(kind, color='#a9b7da'):
    pix = QPixmap(48, 48)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    p.setPen(QPen(QColor(color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    if kind == 'plus':
        p.drawLine(12, 5, 12, 19)
        p.drawLine(5, 12, 19, 12)
    elif kind == 'send':
        p.drawLine(12, 19, 12, 5)
        p.drawLine(6, 11, 12, 5)
        p.drawLine(12, 5, 18, 11)
    elif kind == 'stop':
        p.drawRoundedRect(6, 6, 12, 12, 2, 2)
    elif kind == 'mic':
        p.drawRoundedRect(9, 3, 6, 12, 3, 3)
        p.drawArc(6, 7, 12, 12, 180 * 16, 180 * 16)
        p.drawLine(12, 19, 12, 22)
    elif kind == 'settings':
        for y, x in [(6, 9), (12, 15), (18, 8)]:
            p.drawLine(4, y, 20, y)
            p.setBrush(QColor('#1b1922'))
            p.drawEllipse(x - 2, y - 2, 4, 4)
    elif kind == 'file':
        path = QPainterPath()
        path.moveTo(8, 16)
        path.lineTo(16, 8)
        path.cubicTo(21, 3, 25, 9, 20, 14)
        path.lineTo(12, 22)
        path.cubicTo(5, 28, -1, 20, 5, 14)
        path.lineTo(14, 5)
        p.drawPath(path)
    elif kind == 'chat':
        p.drawRoundedRect(4, 4, 16, 13, 3, 3)
        p.drawLine(8, 17, 4, 21)
    elif kind == 'phone':
        p.drawRoundedRect(6, 2, 12, 20, 3, 3)
        p.drawLine(11, 18, 13, 18)
    elif kind == 'mail':
        p.drawRoundedRect(3, 6, 18, 13, 2, 2)
        p.drawLine(4, 7, 12, 13)
        p.drawLine(12, 13, 20, 7)
    elif kind == 'person':
        p.drawEllipse(8, 3, 8, 8)
        p.drawArc(4, 12, 16, 12, 0, 180 * 16)
    else:
        path = QPainterPath()
        path.moveTo(12, 2)
        path.quadTo(13, 10, 22, 12)
        path.quadTo(13, 13, 12, 22)
        path.quadTo(10, 13, 2, 12)
        path.quadTo(10, 10, 12, 2)
        p.drawPath(path)
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


class WorkspaceButton(QPushButton):
    def __init__(self, caption, kind):
        super().__init__(caption)
        self.setIcon(icon(kind))
        self.setIconSize(QSize(19, 19))
        self.motion = True
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(115)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(lambda size: self.setIconSize(QSize(size, size)))

    def _move_icon(self, size):
        self.animation.stop()
        if not self.motion:
            self.setIconSize(QSize(19, 19))
            return
        self.animation.setStartValue(self.iconSize().width())
        self.animation.setEndValue(size)
        self.animation.start()

    def enterEvent(self, event):
        self._move_icon(22)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._move_icon(19)
        super().leaveEvent(event)


SHORTCUTS = (
    ('gmail', 'Gmail', 'mail'),
    ('tools', 'Documents and tools', 'file'),
    ('teach', 'Teach mode', 'plus'),
    ('screen_guide', 'Screen Guide', 'chat'),
)


class Mark(QLabel):

    def __init__(self, size=40):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark = emblem()
        self.setPixmap((mark if not mark.isNull() else icon('spark', '#c8b0ff')).pixmap(QSize(29, 29)))
        self.setStyleSheet('background:#2a2237;border:1px solid #413052;border-radius:12px;')

class ChatLog(QScrollArea):
    message = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._ai_name_lc = 'nexa ai'
        self._cards = []
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet('QScrollArea,QScrollArea>QWidget>QWidget{background:transparent;border:0;} QScrollBar:vertical{background:transparent;width:5px;} QScrollBar::handle:vertical{background:#3a3346;border-radius:2px;min-height:30px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}')
        self.canvas = QWidget()
        self.rows = QVBoxLayout(self.canvas)
        self.rows.setContentsMargins(2, 22, 10, 22)
        self.rows.setSpacing(24)
        self.rows.addStretch()
        self.setWidget(self.canvas)
        self.message.connect(self._append)
        self.verticalScrollBar().rangeChanged.connect(lambda lo, hi: self.verticalScrollBar().setValue(hi))

    def append_log(self, value):
        self.message.emit(str(value)[:20000])

    def clear(self):
        for card in self._cards:
            self.rows.removeWidget(card)
            card.deleteLater()
        self._cards.clear()

    def _append(self, value):
        prefix, sep, body = value.partition(':')
        user = prefix.lower() in ('you', 'user')
        ai = prefix.lower() in (self._ai_name_lc, 'nexa', 'nexa ai', 'jarvis')
        name = 'You' if user else 'Nexa AI' if ai else prefix if sep else 'System'
        block = QWidget()
        outer = QHBoxLayout(block)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        if user:
            outer.addStretch(1)
        else:
            outer.addWidget(Mark(34) if ai else text('·', 20, '#81758f'), 0, Qt.AlignmentFlag.AlignTop)
        card = QFrame()
        card.setMaximumWidth(740)
        card.setStyleSheet('QFrame{background:' + ('#292232' if user else '#191820' if ai else '#15141b') + ';border:1px solid ' + ('#43334f' if user else '#2c2635') + ';border-radius:16px;}')
        inside = QVBoxLayout(card)
        inside.setContentsMargins(20, 16, 20, 19)
        inside.setSpacing(9)
        meta = QHBoxLayout()
        meta.addWidget(text(name, 10, '#c8b0f3' if ai else '#beb1cc', True))
        meta.addSpacing(12)
        meta.addWidget(text(datetime.now().strftime('%H:%M'), 8, '#776c83'))
        meta.addStretch()
        inside.addLayout(meta)
        content = text(body.strip() if sep else value, 11 if user or ai else 9, '#ebe5f1' if user or ai else '#96899f')
        content.setTextFormat(Qt.TextFormat.PlainText)
        content.setWordWrap(True)
        content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        inside.addWidget(content)
        outer.addWidget(card, 4)
        if not user:
            outer.addStretch(1)
        self.rows.insertWidget(self.rows.count() - 1, block)
        self._cards.append(block)
        if len(self._cards) > 160:
            old = self._cards.pop(0)
            self.rows.removeWidget(old)
            old.deleteLater()

def apply_chat_theme(win):
    central = win.centralWidget()
    root = central.layout()
    storage = QWidget(central)
    storage.hide()
    win._legacy_layout_storage = storage

    def stash(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().setParent(storage)
            elif item.layout():
                stash(item.layout())
    stash(root)
    root.setContentsMargins(0, 0, 0, 0)
    central.setStyleSheet('background:#101323;color:#eef0ff;')
    shell = QHBoxLayout()
    shell.setSpacing(0)
    root.addLayout(shell)
    sidebar = QFrame()
    sidebar.setFixedWidth(232)
    sidebar.setStyleSheet('QFrame{background:#14182c;border-right:1px solid #333c62;}')
    nav = QVBoxLayout(sidebar)
    nav.setContentsMargins(18, 18, 18, 20)
    nav.setSpacing(8)
    logo_file = BRAND_DIR / 'nexa-logo.png'
    logo = QPixmap(str(logo_file))
    brand = text('Nexa AI', 20, '#eff2ff', True)
    brand.setAccessibleName('Nexa AI')
    brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
    if not logo.isNull():
        brand.setPixmap(logo.scaled(186, 124, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
    win.setWindowIcon(emblem() if not emblem().isNull() else QIcon(logo))
    nav.addWidget(brand)
    nav.addSpacing(12)
    normal = '''QPushButton{background:transparent;color:#b6c0e2;border:1px solid transparent;border-radius:12px;
               padding:10px 12px;text-align:left;font-family:"Segoe UI";font-size:13px;}
               QPushButton:hover{background:#222b4e;color:#f3f5ff;border-color:#434f7c;}
               QPushButton:pressed{background:#292b59;}
               QPushButton:checked,QPushButton[primary="true"]{background:#272e53;color:#dce4ff;border-color:#46578b;}
               QPushButton:focus{border-color:#89a8f4;}'''

    workspace_buttons = []
    def button(caption, kind, callback):
        b = WorkspaceButton(caption, kind)
        b.setStyleSheet(normal)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(callback)
        nav.addWidget(b)
        workspace_buttons.append(b)
        return b
    def settings_page(page='general'):
        from core.qt_settings import open_settings
        return open_settings(win, page)

    chat = button('  Chat', 'chat', lambda: win._input.setFocus())
    chat.setProperty("primary", True)
    win._ctrl_btn = button('  Voice', 'mic', lambda: settings_page('voice'))
    win._ctrl_btn.setCheckable(True)
    button('  Phone control', 'phone', win._open_remote)
    nav.addSpacing(12)
    optional_buttons = {
        page: button('  ' + caption, kind, lambda _, key=page: settings_page(key))
        for page, caption, kind in SHORTCUTS
    }
    win._teach_btn = optional_buttons['teach']
    class TeachIndicator(QObject):
        changed = pyqtSignal(str)
    win._teach_indicator = TeachIndicator(win)
    def teach_caption(caption):
        win._teach_btn.setText('  '+(caption[:25]+'…' if len(caption)>26 else caption))
        win._teach_btn.setToolTip(caption)
    win._teach_indicator.changed.connect(teach_caption)
    from core.teach_mode import bind_ui
    bind_ui(win._teach_indicator.changed.emit)
    nav.addStretch()
    button('  Customize', 'person', lambda: settings_page('workspace'))
    win._drawer_btn = button('  Settings', 'settings', lambda: settings_page('general'))
    win._drawer_btn.setCheckable(True)

    def apply_workspace_preferences():
        from memory.config_manager import get_workspace_preferences

        pinned, motion = get_workspace_preferences()
        for key, shortcut in optional_buttons.items():
            shortcut.setVisible(key in pinned)
        for workspace_button in workspace_buttons:
            workspace_button.motion = motion
            if not motion:
                workspace_button._move_icon(19)

    win.refresh_workspace_preferences = apply_workspace_preferences
    apply_workspace_preferences()
    shell.addWidget(sidebar)
    main = QWidget()
    layout = QVBoxLayout(main)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    top = QFrame()
    top.setFixedHeight(72)
    top.setStyleSheet('QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #172340,stop:0.52 #1b2141,stop:1 #261c43);border:0;border-bottom:1px solid #424776;}')
    topbar = QHBoxLayout(top)
    topbar.setContentsMargins(34, 0, 32, 0)
    topbar.addWidget(text('Chat', 16, '#edf1ff', True))
    topbar.addStretch()
    clear = QPushButton('Clear chat')
    clear.setStyleSheet(normal)
    clear.setToolTip('Clear the visible chat only')
    clear.clicked.connect(lambda: win._log.clear())
    topbar.addWidget(clear)
    win._chat_status = text('●  Starting', 9, '#baa5cd')
    topbar.addWidget(win._chat_status)
    layout.addWidget(top)
    body = QWidget()
    column = QVBoxLayout(body)
    column.setContentsMargins(40, 28, 40, 19)
    column.setSpacing(12)
    old = win._log
    win._log_sig.disconnect(old.append_log)
    old._tmr.stop()
    win._log = ChatLog()
    win._log._ai_name_lc = win._assistant_name.lower()
    win._log_sig.connect(win._log.append_log)
    column.addWidget(win._log, 1)
    win._log.append_log('Nexa AI: Welcome. What would you like to work on today?')
    for widget in (win._hud_cam_stack, win._content_panel, win._quiz_panel):
        widget.setParent(body)
        column.addWidget(widget)
        widget.hide()
    win._hud_cam_stack.setMaximumHeight(220)
    win._hud_cam_stack.currentChanged.connect(lambda index: win._hud_cam_stack.setVisible(index != 0))
    win._content_panel.setMaximumHeight(200)
    win._content_panel.setStyleSheet('QWidget#ContentPanel{background:#191e31;border:1px solid #394365;border-radius:12px;}')
    win._content_display.setFont(QFont('Nirmala UI', 10))
    win._content_display.setStyleSheet('QTextEdit{background:#121728;color:#e1e7f8;border:1px solid #343e59;border-radius:8px;padding:10px;}')
    win._content_title_lbl.setFont(QFont('Segoe UI', 10, QFont.Weight.DemiBold))
    win._content_title_lbl.setStyleSheet('color:#bccaff;background:transparent;')
    win._quiz_panel.setMaximumHeight(240)
    composer = QFrame()
    composer.setObjectName('Composer')
    composer.setStyleSheet('QFrame#Composer{background:#1a1e35;border:1px solid #4e5d8b;border-radius:18px;}')
    compose = QVBoxLayout(composer)
    compose.setContentsMargins(18, 12, 14, 12)
    compose.setSpacing(8)
    win._input.setParent(composer)
    win._input.setFixedHeight(43)
    win._input.setFont(QFont('Segoe UI', 12))
    win._input.setPlaceholderText('Message Nexa AI')
    win._input.setStyleSheet('QLineEdit{background:transparent;color:#f0e5f9;border:0;padding:3px;}')
    compose.addWidget(win._input)
    win._input.show()
    tools = QHBoxLayout()
    toolstyle = 'QPushButton{background:transparent;border:0;border-radius:7px;color:#b39bc5;padding:6px;font-family:"Segoe UI";font-size:12px;} QPushButton:hover{background:#38273f;color:#ead4ff;}'
    win._drop_zone._anim_tmr.stop()
    attach = QPushButton(' Attach file')
    attach.setIcon(icon('file'))
    attach.setStyleSheet(toolstyle)
    attach.clicked.connect(win._drop_zone._browse)
    tools.addWidget(attach)
    win._file_hint.setParent(composer)
    win._file_hint.setFont(QFont('Segoe UI', 8))
    win._file_hint.setStyleSheet('color:#92789f;background:transparent;border:0;')
    win._file_hint.setMinimumWidth(170)
    win._file_hint.setMaximumWidth(240)
    win._file_hint.setText('')
    tools.addWidget(win._file_hint)
    win._file_hint.show()
    tools.addStretch()
    for b in (win._mute_btn, win._interrupt_btn):
        b.setParent(composer)
        b.setFixedHeight(32)
        b.setStyleSheet(toolstyle)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        tools.addWidget(b)
        b.show()

    def style_mic():
        win._mute_btn.setText(' Mic muted' if win._muted else ' Mic on')
        win._mute_btn.setIcon(icon('mic', '#8f759e' if win._muted else '#d0aeec'))
        win._mute_btn.setStyleSheet(toolstyle)
    win._style_mute_btn = style_mic
    style_mic()
    win._interrupt_btn.setText(' Stop')
    win._interrupt_btn.setIcon(icon('stop'))
    send = QPushButton()
    send.setIcon(icon('send', '#27162f'))
    send.setIconSize(QSize(22, 22))
    send.setFixedSize(38, 38)
    send.setToolTip('Send (Enter)')
    send.setAccessibleName('Send')
    send.setCursor(Qt.CursorShape.PointingHandCursor)
    send.setStyleSheet('QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #76d8ff,stop:1 #b79aff);border:1px solid #b6caff;border-radius:12px;} QPushButton:hover{background:#c4d9ff;} QPushButton:pressed{background:#98a9eb;}')
    send.clicked.connect(win._send)
    tools.addWidget(send)
    compose.addLayout(tools)
    column.addWidget(composer)
    foot = QHBoxLayout()
    foot.addWidget(text('Press Enter to send', 8, '#7a6389'))
    foot.addStretch()
    foot.addWidget(text('Check important information.', 8, '#7a6389'))
    column.addLayout(foot)
    layout.addWidget(body, 1)
    shell.addWidget(main, 1)
    win.hud._tmr.stop()
    win._metric_tmr.stop()
    win._clock_tmr.stop()
    win._hud_btn.setEnabled(False)
    win._hud_btn.setText('Visuals off')
    win.setMinimumSize(980, 690)
    win.resize(1280, 850)
    win._input.setFocus()
