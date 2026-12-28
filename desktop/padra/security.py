"""Reusable password editor. The host, not the widget, verifies and stores passwords."""

import secrets
import string
import unicodedata

from PySide6.QtCore import Signal, Slot
from PySide6.QtWidgets import QButtonGroup, QFrame, QSizePolicy

from .ui import (
    ERROR,
    GOLD,
    MUTED,
    TEXT,
    Artwork,
    Button,
    Icon,
    SecretField,
    Text,
    box,
    divider,
    frame,
    heading,
    scale_content,
    theme,
)

SECTIONS = {"men": "بخش آقایان", "women": "بخش بانوان", "accounts": "حساب و کتاب"}
CAPTIONS = ("رمز عبور فعلی", "رمز عبور جدید", "تکرار رمز عبور جدید")
RULES = (
    "حداقل ۸ کاراکتر",
    "ترکیبی از حروف بزرگ و کوچک انگلیسی",
    "حداقل یک عدد",
    "حداقل یک نماد خاص مثل !، @ یا #",
)


def checks(value):
    return (
        len(value) >= 8,
        any(c in string.ascii_uppercase for c in value) and any(c in string.ascii_lowercase for c in value),
        any(c.isdecimal() for c in value),
        any(unicodedata.category(c)[0] in "PS" for c in value),
    )


def strong_password():
    alphabet = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%&*"
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(16))
        if all(checks(value)):
            return value


class Guide(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        layout = box(self, margins=(1, 1, 1, 1))
        layout.addWidget(Artwork(), 1)
        self.content = box()
        layout.addLayout(self.content)
        self.content.addWidget(Text("شرایط رمز عبور", 18, 750))
        self.rows = box()
        self.content.addLayout(self.rows)
        self.criteria = []
        for rule in RULES:
            row = box(horizontal=True, gap=11)
            icon, label = Icon("CircleCheck", 19), Text(rule, 14, wrap=True)
            row.addWidget(icon)
            row.addWidget(label, 1)
            self.criteria.append((icon, label))
            self.rows.addLayout(row)
        self.content.addWidget(divider())
        self.meter = box(gap=13)
        header = box(horizontal=True)
        self.level = Text("", 14)
        header.addWidget(Text("قدرت رمز عبور", 15, 650))
        header.addStretch()
        header.addWidget(self.level)
        self.meter.addLayout(header)
        bars = box(horizontal=True, gap=7)
        self.bars = [QFrame() for _ in range(4)]
        for bar in self.bars:
            bar.setFixedHeight(6)
            bars.addWidget(bar, 1)
        self.meter.addLayout(bars)
        self.content.addLayout(self.meter)
        self.evaluate("")

    @Slot(str)
    def evaluate(self, password):
        result = checks(password)
        for (icon, label), passed in zip(self.criteria, result):
            icon.display("CircleCheck", GOLD if passed else "#A5A5AD")
            label.tint(TEXT if passed else "#A5A5AD")
        score = max(1, sum(result)) if password else 0
        color = (MUTED, "#A5A5AD", "#D6A629", "#F3C94F", GOLD)[score]
        self.level.setText(("وارد نشده", "ضعیف", "متوسط", "خوب", "قوی")[score])
        self.level.tint(color)
        for index, bar in enumerate(self.bars):
            fill = color if index < score else "#45454F"
            bar.setStyleSheet(f"background: {fill}; border-radius: 3px;")

    def set_spacing(self, x, y, gap, scale):
        self.content.setContentsMargins(x, 5, x, y + 2)
        self.rows.setSpacing(round(16 * scale))
        self.rows.setContentsMargins(0, round(15 * scale), 0, gap)
        self.meter.setContentsMargins(0, gap - 3, 0, 0)


class SecurityPanel(QFrame):
    """Connect changeRequested and call finish_change when the operation completes."""

    changeRequested = Signal(str, str, str)  # section key, current password, new password
    passwordChanged = Signal(str)  # section key only

    def __init__(self, parent=None, *, section="men"):
        super().__init__(parent)
        self.setObjectName("security")
        theme(self)
        self.busy = False
        self.initial_setup = False
        self.password_lookup = None
        self.field_labels = []
        self.section = ""
        self.root = box(self, horizontal=True)
        self.editor = frame("panel")
        self.form = box(self.editor)
        self.form.addLayout(
            heading("KeyRound", "تغییر رمز عبور", "بخش مورد نظر را برای تغییر رمز عبور انتخاب کنید.")
        )
        self._build_selector()
        self._build_fields()
        self._build_actions()
        self.guide = Guide()
        self.inputs[1].edit.textChanged.connect(self.guide.evaluate)
        self.root.addWidget(self.editor, 8)
        self.root.addWidget(self.guide, 5)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.set_spacing(850)
        self.select_section(section)

    def _build_selector(self):
        self.segment = frame("segments")
        row = box(self.segment, horizontal=True, gap=4, margins=(4, 4, 4, 4))
        self.section_group = QButtonGroup(self)
        self.buttons = {}
        for (key, label), glyph in zip(SECTIONS.items(), ("Mars", "Venus", "Wallet")):
            button = Button(
                label, glyph, "segment", size=14, height=None, icon_size=19, color="#A5A5AD", gap=7
            )
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.section_group.addButton(button)
            button.clicked.connect(lambda _=False, target=key: self.select_section(target))
            self.buttons[key] = button
            row.addWidget(button, 1)
        self.form.addWidget(self.segment)

    def _build_fields(self):
        self.fields = box()
        self.inputs = []
        self.errors = []
        for i, title in enumerate(CAPTIONS):
            group = box()
            row = box(horizontal=True)
            title_label = Text(title, 15, 600)
            self.field_labels.append(title_label)
            row.addWidget(title_label)
            row.addStretch()
            if i == 1:
                self.suggest = Button(
                    "ساخت رمز قوی",
                    "WandSparkles",
                    "link",
                    size=13,
                    color=GOLD,
                    icon_size=16,
                    gap=6,
                    height=23,
                )
                self.suggest.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
                self.suggest.clicked.connect(self.suggest_password)
                row.addWidget(self.suggest)
            group.addLayout(row)
            field = SecretField(title, "رمز عبور جدید را دوباره وارد کنید" if i == 2 else None)
            field.edit.textChanged.connect(lambda _, index=i: self._clear_error(index))
            field.edit.returnPressed.connect(lambda index=i: self._advance(index))
            self.inputs.append(field)
            error = Text("", 13, 450, ERROR, wrap=True)
            error.hide()
            self.errors.append(error)
            group.addWidget(field)
            group.addWidget(error)
            self.fields.addLayout(group)
        self.form.addLayout(self.fields)

    def _build_actions(self):
        self.footer = box()
        self.footer.addWidget(divider())
        row = box(horizontal=True, gap=14)
        self.save = Button("ذخیره تغییرات", "Save", "primary", weight=760, icon_size=19)
        self.save.clicked.connect(self.submit)
        self.cancel = Button("انصراف", color="#F5F5F5")
        self.cancel.clicked.connect(self.clear)
        row.addWidget(self.save)
        row.addWidget(self.cancel)
        row.addStretch()
        self.footer.addLayout(row)
        self.form.addLayout(self.footer)

    def set_spacing(self, window_height, compact=False, zoom=1):
        """Use compact spacing on laptops without reducing the type size."""
        scale_content(self, zoom)
        scale = max(0.75, min(window_height / 900, 1.1 * zoom))
        x, y, gap = 20 if compact else round(31 * zoom), round(32 * scale), round(25 * scale)
        self.root.setSpacing(17 if compact else round(25 * zoom))
        self.form.setContentsMargins(x, y, x, y)
        self.form.setSpacing(gap)
        self.segment.setFixedHeight(round(56 * scale))
        self.suggest.setFixedHeight(round(23 * zoom))
        self.fields.setSpacing(round(22 * scale))
        for index, field in enumerate(self.inputs):
            self.fields.itemAt(index).layout().setSpacing(round(9 * scale))
            field.setFixedHeight(max(44, round(53 * scale)))
        self.footer.setSpacing(gap)
        self.save.setFixedWidth(round(184 * zoom))
        self.cancel.setFixedWidth(round(104 * zoom))
        self.save.setFixedHeight(max(44, round(51 * scale)))
        self.cancel.setFixedHeight(self.save.height())
        self.guide.set_spacing(x, y, gap, scale)
        self.updateGeometry()

    def _advance(self, index):
        if index == 2:
            self.submit()
        else:
            self.inputs[index + 1].edit.setFocus()

    def _clear_error(self, index):
        if index == 1:
            self._clear_error(2)
        self.inputs[index].set_invalid(False)
        self.errors[index].hide()

    def _show_errors(self, messages):
        for index, message in enumerate(messages):
            self.inputs[index].set_invalid(bool(message))
            self.errors[index].setText(message)
            self.errors[index].setVisible(bool(message))
        first = next((i for i, value in enumerate(messages) if value), None)
        if first is not None:
            self.inputs[first].edit.setFocus()

    @Slot()
    def suggest_password(self):
        value = strong_password()
        self.inputs[1].edit.setText(value)
        self.inputs[1].eye.setChecked(True)
        self.inputs[1].copy.symbol.display("Copy", MUTED)
        self.inputs[1].copy.show()
        self.inputs[2].edit.setText(value)
        self.inputs[2].eye.setChecked(False)

    def set_initial_setup(self, enabled):
        """Allow setting a password for a section that has none yet.

        In this mode the current-password field may stay empty; the host is
        responsible for only enabling it when no password exists.
        """
        self.initial_setup = bool(enabled)
        if not self.inputs:
            return
        caption = "رمز فعلی (برای تعیین اولیه خالی بماند)" if enabled else CAPTIONS[0]
        self.field_labels[0].setText(caption)
        self.field_labels[0].setAccessibleName(caption)
        placeholder = "خالی بماند" if enabled else CAPTIONS[0] + " را وارد کنید"
        self.inputs[0].edit.setPlaceholderText(placeholder)
        self.inputs[0].edit.setAccessibleName(caption)

    @Slot(str)
    def select_section(self, section):
        if self.busy or self.section == section:
            return
        if section not in SECTIONS:
            raise ValueError("Expected men, women or accounts")
        self.clear()
        self.section = section
        self.buttons[section].setChecked(True)
        if callable(self.password_lookup):
            self.set_initial_setup(not self.password_lookup(section))

    @Slot()
    def clear(self):
        for field, error in zip(self.inputs, self.errors):
            field.clear()
            error.hide()

    @Slot()
    def submit(self):
        if self.busy:
            return
        current, new, confirm = values = [field.edit.text() for field in self.inputs]
        messages = []
        for index, (value, title) in enumerate(zip(values, CAPTIONS)):
            if index == 0 and self.initial_setup and not value:
                messages.append("")
            else:
                messages.append("" if value else title + " را وارد کنید.")
        if new and not all(checks(new)):
            messages[1] = "رمز جدید باید همه شرایط را داشته باشد."
        elif new and current == new:
            messages[1] = "رمز جدید باید با رمز فعلی متفاوت باشد."
        if confirm and new != confirm:
            messages[2] = "رمز عبور و تکرار آن یکسان نیستند."
        if any(messages):
            self._show_errors(messages)
            return
        self.busy = True
        self.editor.setEnabled(False)
        self.save.caption.setText("در حال ذخیره...")
        self.changeRequested.emit(self.section, current, new)

    @Slot(bool, str)
    def finish_change(self, success, error=""):
        if not self.busy:
            return
        self.busy = False
        self.editor.setEnabled(True)
        self.save.caption.setText("ذخیره تغییرات")
        if success:
            self.clear()
            if callable(self.password_lookup):
                self.set_initial_setup(not self.password_lookup(self.section))
            self.passwordChanged.emit(self.section)
        else:
            self._show_errors([error or "رمز فعلی درست نیست.", "", ""])
