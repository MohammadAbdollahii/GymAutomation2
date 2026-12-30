"""Qt widgets for entering a Jalali date and choosing it from a calendar."""

from __future__ import annotations

from datetime import date

try:  # Support standalone execution and package imports.
    from .jalali import (
        JALALI_MONTHS,
        JalaliDateError,
        format_jalali,
        jalali_first_weekday,
        jalali_to_gregorian,
        month_length,
        parse_jalali_date,
        shift_month,
        to_jalali,
        to_persian_digits,
    )
except ImportError:  # pragma: no cover - standalone desktop application
    from jalali import (
        JALALI_MONTHS,
        JalaliDateError,
        format_jalali,
        jalali_first_weekday,
        jalali_to_gregorian,
        month_length,
        parse_jalali_date,
        shift_month,
        to_jalali,
        to_persian_digits,
    )

from padra.ui import Button, Text, box, theme
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QLineEdit, QPushButton, QWidget

_SHORT_WEEKDAYS = ("ش", "ی", "د", "س", "چ", "پ", "ج")


class JalaliCalendarDialog(QDialog):
    """A modal month calendar; selecting a day returns a Gregorian date."""

    def __init__(self, parent, initial: date):
        super().__init__(parent)
        self.setWindowTitle("انتخاب تاریخ شمسی")
        self.setModal(True)
        theme(self)
        self.selected = initial
        jy, jm, _ = to_jalali(initial)
        self.view = (jy, jm)

        layout = box(self, gap=12, margins=(18, 16, 18, 16))
        header = box(horizontal=True, gap=8)
        self.previous = QPushButton("‹")
        self.next = QPushButton("›")
        self.previous.setObjectName("calendarNav")
        self.next.setObjectName("calendarNav")
        self.previous.setFixedSize(36, 36)
        self.next.setFixedSize(36, 36)
        self.previous.setAccessibleName("ماه قبل")
        self.next.setAccessibleName("ماه بعد")
        self.previous.clicked.connect(lambda: self.change_month(-1))
        self.next.clicked.connect(lambda: self.change_month(1))
        self.month_label = Text("", 18, 700)
        header.addWidget(self.previous)
        header.addWidget(self.month_label, 1)
        header.addWidget(self.next)
        layout.addLayout(header)

        weekdays = QWidget()
        weekday_layout = QGridLayout(weekdays)
        weekday_layout.setContentsMargins(0, 0, 0, 0)
        for column, label in enumerate(_SHORT_WEEKDAYS):
            item = QLabel(label)
            item.setObjectName("calendarWeekday")
            item.setAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setMinimumWidth(40)
            weekday_layout.addWidget(item, 0, column)
        layout.addWidget(weekdays)

        self.days_layout = QGridLayout()
        self.days_layout.setContentsMargins(0, 0, 0, 0)
        self.days_layout.setHorizontalSpacing(4)
        self.days_layout.setVerticalSpacing(4)
        layout.addLayout(self.days_layout)

        footer = box(horizontal=True, gap=8)
        today_button = Button("امروز", "CalendarDays", "secondary", height=38)
        close_button = Button("بستن", height=38)
        today_button.clicked.connect(lambda: self.choose(date.today()))
        close_button.clicked.connect(self.reject)
        footer.addWidget(today_button)
        footer.addStretch()
        footer.addWidget(close_button)
        layout.addLayout(footer)
        self.refresh()

    def refresh(self):
        while self.days_layout.count():
            item = self.days_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        jy, jm = self.view
        self.month_label.setText(f"{JALALI_MONTHS[jm - 1]} {to_persian_digits(str(jy))}")
        first = jalali_first_weekday(jy, jm)
        for index in range(first):
            self.days_layout.addWidget(QLabel(""), index // 7, index % 7)
        for day in range(1, month_length(jy, jm) + 1):
            current = jalali_to_gregorian(jy, jm, day)
            button = QPushButton(to_persian_digits(str(day)))
            button.setObjectName("calendarDay")
            button.setFixedSize(40, 34)
            button.setCheckable(True)
            button.setChecked(current == self.selected)
            button.setAccessibleName(format_jalali(current, True))
            button.clicked.connect(lambda _=False, chosen=current: self.choose(chosen))
            position = first + day - 1
            self.days_layout.addWidget(button, position // 7, position % 7)

    def change_month(self, amount: int):
        try:
            self.view = shift_month(*self.view, amount)
            self.refresh()
        except JalaliDateError:
            # Do not let navigation beyond the supported calendar crash the UI.
            return

    def choose(self, value: date):
        self.selected = value
        self.accept()


class JalaliDateField(QWidget):
    """A free-text Jalali field with a calendar button."""

    def __init__(self, label: str, value: str = "", parent=None):
        super().__init__(parent)
        self.setMinimumWidth(180)
        layout = box(self, gap=6)
        layout.addWidget(Text(label, 14, 580))
        row = box(horizontal=True, gap=6)
        self.edit = QLineEdit()
        self.edit.setAccessibleName(label)
        self.edit.setPlaceholderText("۱۴۰۵/۰۹/۰۱")
        self.edit.setMaxLength(20)
        self.edit.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.edit.setText(value)
        self.calendar_button = Button(
            "", "CalendarDays", "secondary", icon_size=19, height=38, hint="انتخاب از تقویم"
        )
        self.calendar_button.setFixedWidth(42)
        self.calendar_button.setAccessibleName(f"انتخاب {label} از تقویم")
        self.calendar_button.clicked.connect(self.open_calendar)
        row.addWidget(self.edit, 1)
        row.addWidget(self.calendar_button)
        layout.addLayout(row)

    def text(self) -> str:
        return self.edit.text()

    def setText(self, value: str):
        self.edit.setText(value)

    def open_calendar(self):
        try:
            initial = parse_jalali_date(self.edit.text())
        except ValueError:
            initial = date.today()
        dialog = JalaliCalendarDialog(self, initial)
        if dialog.exec():
            self.edit.setText(format_jalali(dialog.selected, True))
            self.edit.setFocus()
