"""Desktop dialogs, separate from the embeddable security panel."""

from demo_data import LocalAccess
from padra.security import SECTIONS
from padra.ui import ERROR, MUTED, Button, SecretField, Text, box, divider, theme
from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QGridLayout, QLineEdit, QToolButton, QWidget


MONEY_STEP = 50_000


class NumericLineEdit(QLineEdit):
    """A line edit with spin buttons, mouse-wheel and arrow-key stepping."""

    def __init__(self, value="", limit=70, *, signed=False, step=1):
        super().__init__()
        self.step = max(1, int(step))
        # Keep the original QLineEdit length limit, including room for a sign when needed.
        self._maximum = min(2**53 - 1, 10**max(1, limit) - 1)
        negative_digits = max(0, limit - 1)
        negative_maximum = min(self._maximum, 10**negative_digits - 1) if negative_digits else 0
        self._minimum = -negative_maximum if signed else 0
        self.setMaxLength(limit)
        self.setText(str(value))
        self.setTextMargins(0, 0, 28, 0)
        self.up_button = QToolButton(self)
        self.down_button = QToolButton(self)
        for button, label, glyph, direction in (
            (self.up_button, "افزایش مقدار", "▲", 1),
            (self.down_button, "کاهش مقدار", "▼", -1),
        ):
            button.setText(glyph)
            button.setAccessibleName(label)
            button.setToolTip(label)
            button.setFixedSize(20, 16)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoRaise(True)
            button.setStyleSheet(
                "QToolButton { background: transparent; border: none; color: #A5A5AD; padding: 0; }"
                "QToolButton:hover { color: #D6A629; }"
            )
            button.clicked.connect(
                lambda _=False, direction=direction: self.step_by(direction * self.step)
            )
        self._place_buttons()

    def _place_buttons(self):
        if not hasattr(self, "up_button") or not hasattr(self, "down_button"):
            return
        # Keep both arrows inside the field, including when it is shorter than the theme default.
        button_height = max(2, min(16, (self.height() - 4) // 2))
        gap = max(0, (self.height() - 4 - 2 * button_height) // 2)
        y = max(0, (self.height() - (2 * button_height + gap)) // 2)
        x = max(0, self.width() - 22)
        for button in (self.up_button, self.down_button):
            button.setFixedSize(20, button_height)
            button.move(x, y)
        self.down_button.move(x, y + button_height + gap)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_buttons()

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        if hasattr(self, "up_button") and hasattr(self, "down_button"):
            self.up_button.setEnabled(enabled and not self.isReadOnly())
            self.down_button.setEnabled(enabled and not self.isReadOnly())

    def setReadOnly(self, readonly):
        super().setReadOnly(readonly)
        if hasattr(self, "up_button") and hasattr(self, "down_button"):
            enabled = self.isEnabled() and not readonly
            self.up_button.setEnabled(enabled)
            self.down_button.setEnabled(enabled)

    def set_step(self, step):
        self.step = max(1, int(step))

    def step_by(self, amount):
        if self.isReadOnly() or not self.isEnabled():
            return
        text = "".join(str(int(char)) if char.isdecimal() else char for char in self.text())
        try:
            current = int(text)
        except ValueError:
            current = 0
        value = current + amount
        self.setText(str(max(self._minimum, min(self._maximum, value))))

    def wheelEvent(self, event):
        if self.isReadOnly() or not self.isEnabled():
            event.ignore()
            return
        delta = event.angleDelta().y()
        if delta == 0:
            event.ignore()
            return
        self.step_by(self.step if delta > 0 else -self.step)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Up:
            self.step_by(self.step)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Down:
            self.step_by(-self.step)
            event.accept()
            return
        super().keyPressEvent(event)


def input_line(layout, label, value="", limit=70, *, numeric=False, signed=False, step=1):
    field = NumericLineEdit(value, limit, signed=signed, step=step) if numeric else QLineEdit()
    field.setAccessibleName(label)
    if not numeric:
        field.setMaxLength(limit)
        field.setText(str(value))
    stack = box(gap=6)
    stack.addWidget(Text(label, 14, 580))
    stack.addWidget(field)
    layout.addLayout(stack)
    return field


def action_row(layout, submit, cancel, label="ذخیره تغییرات", glyph="Save"):
    layout.addWidget(divider())
    row = box(horizontal=True, gap=12)
    save = Button(label, glyph, "primary", weight=740, icon_size=18)
    save.setFixedWidth(180)
    save.clicked.connect(submit)
    back = Button("انصراف")
    back.setFixedWidth(104)
    back.clicked.connect(cancel)
    row.addWidget(save)
    row.addWidget(back)
    row.addStretch()
    layout.addLayout(row)
    return save


class Dialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        theme(self)
        self.setMinimumWidth(416)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.body = box(self, margins=(26, 24, 26, 24), gap=16)
        self.body.addWidget(Text(title, 20, 760))
        self.error = Text("", 13, 480, ERROR, wrap=True)
        self.error.hide()
        self._center_timer = QTimer(self, singleShot=True, interval=0)
        self._center_timer.timeout.connect(self._center_when_visible)

    def fail(self, message):
        self.error.setText(message)
        self.error.show()

    def _center_on_screen(self):
        """Center using the final layout size and the parent's screen."""
        if self.layout() is not None:
            self.layout().activate()
        self.adjustSize()
        size = self.sizeHint()
        if size.width() > 0 and size.height() > 0:
            self.resize(size)
        parent = self.parentWidget()
        screen = parent.screen() if parent is not None else self.screen()
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            frame = self.frameGeometry()
            frame.moveCenter(screen.availableGeometry().center())
            self.move(frame.topLeft())

    def _center_when_visible(self):
        # Qt can resize a dialog while showing it; repeat centering after that.
        if self.isVisible():
            self._center_on_screen()

    def exec(self):
        """Open centered horizontally and vertically on the parent's screen."""
        self._center_on_screen()
        self._center_timer.start()
        return super().exec()

    def showEvent(self, event):
        super().showEvent(event)
        self._center_on_screen()


class Editor(Dialog):
    """Small edit forms, optionally arranged in equal-width columns."""

    def __init__(self, parent, title, columns=1):
        super().__init__(parent, title)
        self.fields = {}
        self.optional_fields = set()
        self.columns = max(1, int(columns))
        self.grid = None
        self.grid_row = 0
        self.grid_column = 0
        if self.columns > 1:
            self.setMinimumWidth(720)
            self.grid = QGridLayout()
            self.grid.setContentsMargins(0, 0, 0, 0)
            self.grid.setHorizontalSpacing(16)
            self.grid.setVerticalSpacing(12)
            for column in range(self.columns):
                self.grid.setColumnStretch(column, 1)
            self.body.addLayout(self.grid)

    def _grid_field(self, key, label, field, show_label=True):
        self.fields[key] = field
        container = QWidget()
        layout = box(container, gap=6)
        if show_label:
            layout.addWidget(Text(label, 14, 580))
        layout.addWidget(field)
        self.grid.addWidget(container, self.grid_row, self.grid_column)
        self.grid_column += 1
        if self.grid_column >= self.columns:
            self.grid_column = 0
            self.grid_row += 1

    def line(self, key, label, initial="", limit=70, *, numeric=False, signed=False, step=1, optional=False):
        if optional:
            self.optional_fields.add(key)
        if self.grid is None:
            self.fields[key] = input_line(
                self.body, label, initial, limit, numeric=numeric, signed=signed, step=step
            )
            return
        field = NumericLineEdit(initial, limit, signed=signed, step=step) if numeric else QLineEdit()
        field.setAccessibleName(label)
        if not numeric:
            field.setMaxLength(limit)
            field.setText(str(initial))
        self._grid_field(key, label, field)

    def options(self, key, label, items, selected=None):
        choice = QComboBox()
        choice.setAccessibleName(label)
        for value, text in items:
            choice.addItem(text, value)
        if selected is not None:
            choice.setCurrentIndex(choice.findData(selected))
        if self.grid is None:
            self.fields[key] = choice
            self.body.addWidget(Text(label, 14, 580))
            self.body.addWidget(choice)
        else:
            self._grid_field(key, label, choice)

    def flag(self, key, label, checked):
        checkbox = QCheckBox(label)
        checkbox.setChecked(checked)
        if self.grid is None:
            self.body.addWidget(checkbox)
            self.fields[key] = checkbox
        else:
            self._grid_field(key, label, checkbox, show_label=False)

    def get_values(self, validate=None, label="ذخیره تغییرات"):
        self.body.addWidget(self.error)
        result = {}

        def submit():
            for key, field in self.fields.items():
                if isinstance(field, QLineEdit):
                    result[key] = field.text().strip()
                    if not result[key] and key not in self.optional_fields:
                        self.fail("همه فیلدها را کامل کنید.")
                        field.setFocus()
                        return
                elif isinstance(field, QComboBox):
                    result[key] = field.currentData()
                else:
                    result[key] = field.isChecked()
            error = validate(result) if validate else None
            if error:
                self.fail(error)
            else:
                self.accept()

        action_row(self.body, submit, self.reject, label).setDefault(True)
        ok = self.exec()
        self.deleteLater()
        return result if ok else None


class AccessDialog(Dialog):
    def __init__(self, parent, section, folder):
        super().__init__(parent, "ورود به " + SECTIONS[section])
        self.section = section
        self.access = LocalAccess(folder)
        self.access.finished.connect(self.complete)
        self.field = SecretField("رمز عبور")
        self.field.edit.returnPressed.connect(self.check)
        self.body.addWidget(self.field)
        self.body.addWidget(self.error)
        if not self.access.has_password(section):
            self.body.addWidget(
                Text(
                    "برای این بخش هنوز رمز تعیین نشده است؛ ابتدا از تنظیمات ← امنیت رمز را تعیین کنید.",
                    14,
                    450,
                    MUTED,
                    wrap=True,
                )
            )
        self.enter = action_row(self.body, self.check, self.reject, "ورود", "LockKeyhole")
        self.field.edit.setFocus()

    def check(self):
        if not self.enter.isEnabled():
            return
        self.enter.setEnabled(False)
        self.access.verify(self.section, self.field.edit.text())

    @Slot(bool, str)
    def complete(self, success, message):
        self.enter.setEnabled(True)
        if success:
            self.accept()
        else:
            self.fail(message)
            self.field.edit.selectAll()
            self.field.edit.setFocus()


def help_dialog(parent):
    dialog = Dialog(parent, "راهنمای برنامه")
    dialog.setFixedWidth(450)
    dialog.body.addWidget(
        Text(
            "برای تغییر رمز، بخش مورد نظر را در زبانه امنیت انتخاب کنید. تغییر رمز یک بخش روی بخش‌های دیگر اثری ندارد.",
            wrap=True,
        )
    )
    dialog.body.addWidget(
        Text(
            "رمز هر بخش فقط روی همین رایانه و به‌صورت هش نگهداری می‌شود و داخل فایل پشتیبان قرار نمی‌گیرد. اگر برای بخشی هنوز رمز تعیین نشده باشد، ورود به آن بخش ممکن نیست تا رمز آن از زبانه امنیت تعیین شود.",
            14,
            400,
            MUTED,
            wrap=True,
        )
    )
    close = Button("متوجه شدم", style="primary")
    close.clicked.connect(dialog.accept)
    dialog.body.addWidget(close)
    dialog.exec()
    dialog.deleteLater()
