"""Small Qt Widgets primitives shared by the editor and the demo window."""

import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
STYLE = (ROOT / "theme.qss").read_text(encoding="utf-8")
ICONS = json.loads((ASSETS / "icons.json").read_text(encoding="utf-8"))
GOLD = "#D6A629"
GOLD_LIGHT = "#F3C94F"
INK = "#242016"
TEXT = "#F5F5F5"
MUTED = "#A5A5AD"
ERROR = GOLD_LIGHT
RTL = Qt.LayoutDirection.RightToLeft
ALIGN = Qt.AlignmentFlag


@lru_cache(maxsize=1)
def load_fonts():
    for path in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(path))


def font(size=15, weight=400):
    load_fonts()
    f = QFont("Vazirmatn")
    f.setPixelSize(size)
    # Setting both the weight and the variable axis can apply synthetic bold twice.
    f.setVariableAxis(QFont.Tag("wght"), weight)
    return f


def theme(widget):
    widget.setFont(font())
    widget.setLayoutDirection(RTL)
    widget.setStyleSheet(STYLE)


def scale_content(root, factor):
    if getattr(root, "_padra_scale", 1) == factor:
        return
    root._padra_scale = factor
    for label in root.findChildren(Text):
        label.setFont(font(round(label.base_size * factor), label.weight))
    for icon in root.findChildren(Icon):
        icon.setFixedSize(icon.base_size * factor)
        icon.display(icon.name, icon.color)
    for edit in root.findChildren(QLineEdit):
        edit.setFont(font(round(15 * factor)))


def box(parent=None, *, horizontal=False, gap=0, margins=(0, 0, 0, 0)):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    return layout


def frame(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def divider():
    line = frame("divider")
    line.setFixedHeight(1)
    return line


class Text(QLabel):
    def __init__(self, value, size=15, weight=400, color=TEXT, *, wrap=False):
        super().__init__()
        self.base_size, self.weight = size, weight
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(value)
        self.setWordWrap(wrap)
        self.setAlignment(ALIGN.AlignAbsolute | ALIGN.AlignRight | ALIGN.AlignVCenter)
        self.setFont(font(size, weight))
        self.tint(color)

    def tint(self, color):
        self.setStyleSheet(f"color: {color};")


@lru_cache(maxsize=160)
def graphic(name, color, width, height):
    # Render at double resolution so the lines also look sharp on HiDPI screens.
    svg = (
        QSvgRenderer(str(ASSETS / "padra.svg"))
        if name == "logo"
        else QSvgRenderer(QByteArray(ICONS[name].replace("currentColor", color).encode()))
    )
    image = QPixmap(width * 2, height * 2)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    svg.render(painter)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


class Icon(QLabel):
    def __init__(self, name, size=20, color=MUTED, *, width=None):
        super().__init__()
        self.setFixedSize(width or size, size)
        self.base_size = self.size()
        self.display(name, color)

    def display(self, name, color):
        self.name, self.color = name, color
        self.setPixmap(graphic(name, color, self.width(), self.height()))


class Button(QPushButton):
    """Icon and caption share one hit area, including in an RTL host."""

    def __init__(
        self,
        title="",
        glyph=None,
        style="secondary",
        *,
        size=15,
        weight=600,
        icon_size=20,
        color=None,
        icon_color=None,
        height=46,
        gap=9,
        align_start=False,
        hint=None,
    ):
        super().__init__()
        self.setObjectName(style)
        self.setAccessibleName(title or hint or "")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoDefault(False)
        if hint:
            self.setToolTip(hint)
        if height:
            self.setFixedHeight(height)
        self.glyph = glyph
        self.ink = color or (INK if style == "primary" else TEXT)
        self.icon_ink = icon_color or self.ink
        self.row = box(self, horizontal=True, gap=gap)
        if not align_start:
            self.row.addStretch()
        self.symbol = Icon(glyph, icon_size, self.icon_ink) if glyph else None
        self.caption = Text(title, size, weight, self.ink) if title else None
        for item in (self.symbol, self.caption):
            if item is not None:
                item.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                self.row.addWidget(item)
        self.row.addStretch()
        if style in ("nav", "segment", "tab"):
            self.setCheckable(True)
            self.toggled.connect(self._recolor)

    def _recolor(self, checked):
        if self.objectName() == "nav":
            highlight = INK
        elif self.objectName() == "tab":
            highlight = GOLD_LIGHT
        else:
            highlight = GOLD
        if self.caption:
            self.caption.tint(highlight if checked else self.ink)
        if self.symbol:
            self.symbol.display(self.glyph, highlight if checked else self.icon_ink)

    def sizeHint(self):
        return self.row.sizeHint()

    def minimumSizeHint(self):
        return self.row.minimumSize()


class Artwork(QWidget):
    """The artwork follows the panel width and fades into its actual surface."""

    def __init__(self, security=True):
        super().__init__()
        self.security = security
        self.set_image("security.webp" if security else "training.webp")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(150 if security else 0)

    def set_image(self, filename):
        self.source = QPixmap(str(ASSETS / filename))
        self.scaled = QPixmap()
        self.update()

    def paintEvent(self, event):
        if self.source.isNull() or not self.height():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        if self.security:
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, w, h + 20), 17, 17)
            painter.setClipPath(clip)
            painter.fillRect(self.rect(), QColor("#0B0B0D"))
        else:
            h = min(h, int(w * 1.15))
            painter.translate(0, self.height() - h)
            painter.setOpacity(0.82)
        sw, sh = self.source.width(), self.source.height()
        scale = max(w / sw, h / sh)
        if self.security:
            scale = min(scale, 1.07 * h / sh)
        target = QRectF((w - sw * scale) / 2, (h - sh * scale) * 0.4, sw * scale, sh * scale)
        size = target.size().toSize() * self.devicePixelRatioF()
        if self.scaled.size() != size:
            self.scaled = self.source.scaled(
                size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        painter.drawPixmap(target, self.scaled, QRectF(self.scaled.rect()))
        painter.setOpacity(1)
        fade = QLinearGradient(0, 0, 0, h)
        if self.security:
            if target.left() > 0:
                edges = QLinearGradient(target.left(), 0, target.right(), 0)
                for point in (0, 1):
                    edges.setColorAt(point, QColor("#0B0B0D"))
                for point in (0.17, 0.83):
                    edges.setColorAt(point, QColor("#000B0B0D"))
                painter.fillRect(self.rect(), edges)
            fade.setColorAt(0.76, QColor("#0017171C"))
            fade.setColorAt(1, QColor("#17171C"))
        else:
            fade.setColorAt(0, QColor("#17171C"))
            fade.setColorAt(0.30, QColor("#0017171C"))
            fade.setColorAt(0.85, QColor("#0017171C"))
            fade.setColorAt(1, QColor("#5517171C"))
        painter.fillRect(0, 0, w, h, fade)
        painter.end()


def heading(glyph, title, description):
    row = box(horizontal=True, gap=16)
    tile = frame("iconTile")
    tile.setFixedSize(48, 48)
    box(tile).addWidget(Icon(glyph, 25, GOLD), 0, ALIGN.AlignCenter)
    row.addWidget(tile)
    words = box(gap=3)
    words.addWidget(Text(title, 21, 760))
    words.addWidget(Text(description, 14, 400, MUTED, wrap=True))
    row.addLayout(words, 1)
    return row


class SecretField(QFrame):
    def __init__(self, title, placeholder=None):
        super().__init__()
        self.setObjectName("passwordInput")
        self.setFixedHeight(52)
        self.invalid = False
        inner = box(self, horizontal=True, margins=(5, 1, 15, 1))
        self.lock = Icon("LockKeyhole", 19, "#A5A5AD")
        self.edit = QLineEdit()
        self.edit.setObjectName("secret")
        self.edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.edit.setAccessibleName(title)
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setFont(font(15))
        self.edit.setMaxLength(128)
        self.edit.setPlaceholderText(placeholder or title + " را وارد کنید")
        self.edit.setAlignment(ALIGN.AlignAbsolute | ALIGN.AlignRight | ALIGN.AlignVCenter)
        self.edit.installEventFilter(self)
        self.copy = Button(
            glyph="Copy", style="icon", icon_size=18, color=MUTED, height=34, hint="کپی رمز پیشنهادی"
        )
        self.copy.setFixedWidth(38)
        self.copy.clicked.connect(self._copy)
        self.copy.hide()
        self.copy_timer = QTimer(self, singleShot=True, interval=1700)
        self.copy_timer.timeout.connect(lambda: self.copy.symbol.display("Copy", MUTED))
        self.eye = Button(glyph="Eye", style="icon", color=MUTED, height=34, hint="نمایش رمز")
        self.eye.setFixedWidth(42)
        self.eye.setCheckable(True)
        self.eye.toggled.connect(self._reveal)
        self.edit.textEdited.connect(self.copy.hide)
        inner.addWidget(self.lock)
        inner.addSpacing(12)
        inner.addWidget(self.edit, 1)
        inner.addWidget(self.copy)
        inner.addWidget(self.eye)

    def mousePressEvent(self, event):
        self.edit.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.set_invalid(self.invalid)
        return super().eventFilter(obj, event)

    def set_invalid(self, invalid):
        self.invalid = invalid
        active = self.edit.hasFocus()
        self.setProperty("state", "error" if invalid else "active" if active else "idle")
        self.style().unpolish(self)
        self.style().polish(self)
        self.lock.display("LockKeyhole", GOLD if active else "#A5A5AD")
        self.update()

    def _reveal(self, show):
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        self.eye.symbol.display("EyeOff" if show else "Eye", TEXT if show else MUTED)
        self.eye.setToolTip("پنهان کردن رمز" if show else "نمایش رمز")
        self.eye.setAccessibleName(self.eye.toolTip())

    def _copy(self):
        QApplication.clipboard().setText(self.edit.text())
        self.copy.symbol.display("Check", GOLD)
        self.copy_timer.start()

    def clear(self):
        self.eye.setChecked(False)
        self.copy.hide()
        self.edit.clear()
        self.set_invalid(False)
