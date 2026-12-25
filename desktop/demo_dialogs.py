"""The demo's dialogs are separate from the embeddable security panel."""

from demo_data import DEMO_PASSWORD, DemoAccess
from padra.security import SECTIONS
from padra.ui import ERROR, GOLD, MUTED, Button, SecretField, Text, box, divider, theme
from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QLineEdit


def input_line(layout, label, value="", limit=70):
    field = QLineEdit()
    field.setAccessibleName(label)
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

    def fail(self, message):
        self.error.setText(message)
        self.error.show()


class Editor(Dialog):
    """Small edit forms used by the example member, plan and finance views."""

    def __init__(self, parent, title):
        super().__init__(parent, title)
        self.fields = {}

    def line(self, key, label, initial="", limit=70):
        self.fields[key] = input_line(self.body, label, initial, limit)

    def options(self, key, label, items, selected=None):
        choice = QComboBox()
        choice.setAccessibleName(label)
        for value, text in items:
            choice.addItem(text, value)
        if selected is not None:
            choice.setCurrentIndex(choice.findData(selected))
        self.fields[key] = choice
        self.body.addWidget(Text(label, 14, 580))
        self.body.addWidget(choice)

    def flag(self, key, label, checked):
        checkbox = QCheckBox(label)
        checkbox.setChecked(checked)
        self.body.addWidget(checkbox)
        self.fields[key] = checkbox

    def get_values(self, validate=None, label="ذخیره تغییرات"):
        self.body.addWidget(self.error)
        result = {}

        def submit():
            for key, field in self.fields.items():
                if isinstance(field, QLineEdit):
                    result[key] = field.text().strip()
                    if not result[key]:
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
        self.access = DemoAccess(folder)
        self.access.finished.connect(self.complete)
        self.field = SecretField("رمز عبور")
        self.field.edit.returnPressed.connect(self.check)
        self.body.addWidget(self.field)
        self.body.addWidget(self.error)
        self.body.addWidget(Text("رمز اولیه در پیش‌نمایش: " + DEMO_PASSWORD, 14, 450, MUTED))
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
    dialog.body.addWidget(Text("رمز اولیه هر سه بخش: " + DEMO_PASSWORD, 16, 650, GOLD))
    dialog.body.addWidget(
        Text(
            "این برنامه نمونه طراحی است. داده‌ها فقط روی همین رایانه ذخیره می‌شوند. از رمز یا اطلاعات واقعی استفاده نکنید.",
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
