"""Small Qt-only KPI and chart widgets used by the desktop reports."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QGridLayout, QSizePolicy, QWidget

from padra.ui import GOLD, MUTED, TEXT, Text, font


def _number(value: float) -> str:
    if abs(value) >= 1_000_000:
        text = f"{value / 1_000_000:.1f}م"
    elif abs(value) >= 1_000:
        text = f"{value / 1_000:.1f}ه"
    else:
        text = f"{value:.0f}"
    return text.replace(".", "٫").translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


class KpiGrid(QWidget):
    def __init__(self, items, parent=None):
        super().__init__(parent)
        columns = len(items) if 1 <= len(items) <= 5 else 4
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for index, item in enumerate(items):
            card = QFrame()
            card.setStyleSheet(
                "QFrame { background:#17171C; border:1px solid #34343D; border-radius:12px; }"
            )
            card_layout = QGridLayout(card)
            card_layout.setContentsMargins(16, 12, 16, 12)
            card_layout.addWidget(Text(item["label"], 13, 500, MUTED), 0, 0)
            card_layout.addWidget(Text(str(item["value"]), 23, 760, GOLD), 1, 0)
            if item.get("note"):
                card_layout.addWidget(Text(str(item["note"]), 11, 400, MUTED, wrap=True), 2, 0)
            layout.addWidget(card, index // columns, index % columns)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class BarChart(QWidget):
    def __init__(self, title, labels, values, highlight=None, parent=None):
        super().__init__(parent)
        self.title = title
        self.labels = [str(label) for label in labels]
        self.values = [float(value or 0) for value in values]
        self.highlight = highlight
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(12, 10, -12, -10)
        painter.setFont(font(15, 700))
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 28), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.title)
        chart = QRectF(rect.left() + 8, rect.top() + 42, rect.width() - 16, rect.height() - 92)
        if chart.height() <= 0 or not self.values:
            painter.setFont(font(14))
            painter.setPen(QColor(MUTED))
            painter.drawText(chart, Qt.AlignmentFlag.AlignCenter, "داده‌ای برای نمایش نیست")
            painter.end()
            return
        maximum = max(self.values) or 1
        for index in range(1, 5):
            y = chart.bottom() - chart.height() * index / 4
            painter.setPen(QPen(QColor("#34343D"), 1))
            painter.drawLine(int(chart.left()), int(y), int(chart.right()), int(y))
        slot = chart.width() / len(self.values)
        width = min(38, max(5, slot * 0.58))
        for index, value in enumerate(self.values):
            height = chart.height() * value / maximum if maximum else 0
            x = chart.left() + index * slot + (slot - width) / 2
            bar = QRectF(x, chart.bottom() - height, width, height)
            color = GOLD if self.highlight == index else QColor(214, 166, 41, 85)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRect(bar)
            if value:
                painter.setFont(font(11, 600))
                painter.setPen(QColor(TEXT))
                painter.drawText(QRectF(x - 8, bar.top() - 20, width + 16, 18), Qt.AlignmentFlag.AlignCenter, _number(value))
            if len(self.values) <= 12 or index % 2 == 0:
                painter.setFont(font(10))
                painter.setPen(QColor(MUTED))
                painter.drawText(
                    QRectF(chart.left() + index * slot, chart.bottom() + 7, slot, 22),
                    Qt.AlignmentFlag.AlignCenter,
                    self.labels[index] if index < len(self.labels) else "",
                )
        painter.end()


class LineChart(QWidget):
    def __init__(self, title, current, previous, length, parent=None):
        super().__init__(parent)
        self.title = title
        self.current = [float(value or 0) for value in current]
        self.previous = [float(value or 0) for value in previous]
        self.length = max(1, length)
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(12, 10, -12, -10)
        painter.setFont(font(15, 700))
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 28), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.title)
        chart = QRectF(rect.left() + 18, rect.top() + 48, rect.width() - 36, rect.height() - 88)
        maximum = max(self.current + self.previous + [1])
        for index in range(1, 5):
            y = chart.bottom() - chart.height() * index / 4
            painter.setPen(QPen(QColor("#34343D"), 1))
            painter.drawLine(int(chart.left()), int(y), int(chart.right()), int(y))

        def points(values):
            if not values:
                return QPolygonF()
            result = QPolygonF()
            denominator = max(1, self.length - 1, len(self.previous) - 1)
            for index, value in enumerate(values):
                x = chart.left() + (chart.width() * index / denominator)
                y = chart.bottom() - chart.height() * value / maximum
                result.append(QPointF(x, y))
            return result

        for values, color, width in ((self.previous, MUTED, 2), (self.current, GOLD, 3)):
            polygon = points(values)
            if not polygon.isEmpty():
                painter.setPen(QPen(QColor(color), width))
                painter.drawPolyline(polygon)
        painter.setFont(font(11))
        painter.setPen(QColor(MUTED))
        painter.drawText(QRectF(chart.left(), chart.bottom() + 8, chart.width(), 22), Qt.AlignmentFlag.AlignCenter, "روزهای ماه شمسی")
        painter.end()
