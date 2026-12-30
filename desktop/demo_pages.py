"""Example club screens for trying the navigation, independent of the editor."""

import base64
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

from club_logic import (
    DAY_MS,
    DEFAULT_DEBT_LIMIT,
    MAX_SAFE_INTEGER,
    adjust_member as adjust_member_logic,
    absent_members,
    calculate_discount_amount,
    calculate_remaining_debt,
    create_member as create_member_logic,
    days_left,
    enter_member,
    financial_records,
    last_visits,
    next_id,
    normalize_card_id,
    normalize_member,
    register_guest as register_guest_logic,
    renew_member as renew_member_logic,
    scan_card as scan_card_logic,
    revenue_stats,
    start_of_day,
    status_of,
    visit_stats,
    visits_between,
)
from charts import BarChart, KpiGrid, LineChart
from demo_data import date_text, fa, now, read_club, save_club, time_text
from jalali import format_jalali, parse_jalali_date, start_of_jalali_month
from jalali_date import JalaliDateField
from demo_dialogs import Dialog, Editor, MONEY_STEP, action_row, input_line
from desktop_migration import MigrationError, migrate_desktop, validate_desktop_club
from padra.security import SECTIONS
from padra.ui import ALIGN, GOLD, MUTED, TEXT, Button, Text, box, divider, font, heading
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)


def digits(text):
    return "".join(str(int(c)) if c.isdecimal() else c for c in text)


STATUS_LABELS = {
    "active": "فعال",
    "expired": "منقضی",
    "nosessions": "بدون جلسه",
    "debt": "بدهکار",
    "inactive": "غیرفعال",
}
STATUS_COLORS = {
    "active": "#4ADE80",
    "debt": "#F3C94F",
    "inactive": "#F87171",
    "nosessions": "#FB923C",
}
ENTRY_COLOR = "#4ADE80"
EXIT_COLOR = "#F87171"


class RowSeparator:
    """Marker row rendered as a thin line between present and absent groups."""


class ColoredStatus(str):
    def __new__(cls, text, color):
        value = super().__new__(cls, text)
        value.color = color
        return value


def colored_status(status_key, text=None):
    value = STATUS_LABELS[status_key] if text is None else text
    color = STATUS_COLORS.get(status_key)
    return ColoredStatus(value, color) if color else value


WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        child = item.layout()
        if child is not None:
            clear_layout(child)


def action(title, handler, *, primary=False, glyph=None, width=160, height=44):
    button = Button(
        title, glyph, "primary" if primary else "secondary", size=14, icon_size=18, weight=680, height=height
    )
    button.setFixedWidth(width)
    button.clicked.connect(lambda: handler())
    return button


class DemoPage(QFrame):
    def __init__(self, window, name):
        super().__init__()
        self.host = window
        self.club = window.club
        self.data = self.club[window.department]
        self.name = name
        self.setObjectName("panel")
        self.body = box(self, gap=22, margins=(28, 28, 28, 28))
        build = {
            "club": self.club_settings,
            "guests": self.guest_settings,
            "backup": self.backup,
            "dashboard": self.dashboard,
            "reception": self.members,
            "members": self.members,
            "plans": self.plans,
            "finance": self.finance,
            "visits": self.reports,
            "reports": self.summary_reports,
        }
        build[name]()

    def club_settings(self):
        self.body.addLayout(
            heading("Dumbbell", "اطلاعات باشگاه", "اطلاعات تماس باشگاه برای هر دو بخش یکسان است.")
        )
        name = input_line(self.body, "نام باشگاه", self.club["name"])
        phone = input_line(self.body, "شماره تماس", self.club["phone"], 15)
        address = input_line(self.body, "نشانی", self.club["address"], 250)

        def submit():
            if not name.text().strip() or not phone.text().isdecimal() or not address.text().strip():
                self.host.notify("نام، شماره تماس و نشانی را بررسی کنید.")
                return
            self.club.update(
                name=name.text().strip(), phone=digits(phone.text()), address=address.text().strip()
            )
            self.host.commit()

        action_row(self.body, submit, self.host.show_page)

    def guest_settings(self):
        description = (
            "قوانین پذیرش مهمان و سقف بدهی مجاز برای ورود در "
            + SECTIONS[self.host.department]
            + " را مشخص کنید."
        )
        self.body.addLayout(heading("UsersRound", "پذیرش و مهمان", description))
        check = QCheckBox("امکان ثبت ورود مهمان بدون عضویت")
        check.setChecked(self.data["allowGuests"])
        self.body.addWidget(check, 0, ALIGN.AlignAbsolute | ALIGN.AlignRight)
        fee = input_line(
            self.body,
            "هزینه هر جلسه مهمان (تومان)",
            self.data["fee"],
            12,
            numeric=True,
            step=MONEY_STEP,
        )
        fee.setEnabled(check.isChecked())
        check.toggled.connect(fee.setEnabled)
        debt_limit = input_line(
            self.body,
            "سقف بدهی مجاز برای ورود (تومان)",
            self.data.get("debtLimit", DEFAULT_DEBT_LIMIT),
            12,
            numeric=True,
            step=MONEY_STEP,
        )
        self.body.addWidget(Text(
            "تا این سقف بدهی، ورود مجاز است و بیشتر از آن رد می‌شود. مقدار صفر یعنی فقط اعضای بدون بدهی می‌توانند وارد شوند.",
            13, 400, MUTED, wrap=True,
        ))

        def submit():
            limit = digits(debt_limit.text())
            if not limit.isdecimal() or int(limit) > MAX_SAFE_INTEGER:
                self.host.notify("سقف بدهی باید عدد صحیح و غیر منفی باشد.")
                return
            if check.isChecked() and not fee.text().isdecimal():
                self.host.notify("هزینه هر جلسه را به عدد وارد کنید.")
                return
            self.data["allowGuests"] = check.isChecked()
            if check.isChecked():
                self.data["fee"] = int(fee.text())
            self.data["debtLimit"] = int(limit)
            self.host.commit()

        action_row(self.body, submit, self.host.show_page)

    def backup(self):
        self.body.addLayout(
            heading(
                "Database",
                "پشتیبان و داده‌ها",
                "فایل پشتیبان شامل اطلاعات هر دو بخش است و رمزها را در بر نمی‌گیرد. "
                "پشتیبان خودکار هر روز هنگام باز شدن برنامه در پوشه backups کنار دیتابیس ذخیره می‌شود.",
            )
        )
        setting_rows = [
            (
                "پشتیبان خودکار (بخش مردان)",
                bool(self.club["men"].get("autoBackup", True)),
                lambda value: (
                    self.club["men"].__setitem__("autoBackup", bool(value)),
                    self.host.commit(),
                ),
            ),
            (
                "پشتیبان خودکار (بخش بانوان)",
                bool(self.club["women"].get("autoBackup", True)),
                lambda value: (
                    self.club["women"].__setitem__("autoBackup", bool(value)),
                    self.host.commit(),
                ),
            ),
        ]
        for label, initial, handler in setting_rows:
            self.body.addWidget(divider())
            row = box(horizontal=True)
            row.addWidget(Text(label, 17, 700))
            row.addStretch()
            switch = QCheckBox("")
            switch.setChecked(initial)
            switch.toggled.connect(lambda _checked, h=handler: h(switch.isChecked()))
            row.addWidget(switch)
            self.body.addLayout(row)
        self.body.addWidget(
            Text(
                "نکته: اگر برای هر دو بخش پشتیبان خودکار خاموش باشد، بکاپ خودکار انجام نمی‌شود.",
                13,
                400,
                MUTED,
                wrap=True,
            )
        )
        for label, title, handler, glyph in (
            ("تهیه نسخه پشتیبان", "دریافت فایل", self.export, "Download"),
            ("بازیابی اطلاعات", "انتخاب فایل", self.restore, "Upload"),
            ("وارد کردن gym.db قدیمی", "انتخاب دیتابیس", self.import_legacy, "Database"),
        ):
            self.body.addWidget(divider())
            row = box(horizontal=True)
            row.addWidget(Text(label, 17, 700))
            row.addStretch()
            row.addWidget(action(title, handler, primary=glyph == "Download", glyph=glyph))
            self.body.addLayout(row)

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "دریافت فایل", "Padra.json", "JSON (*.json)")
        if path:
            try:
                save_club(path, self.club)
                self.host.notify("نسخه پشتیبان ذخیره شد.")
            except OSError:
                self.host.notify("ذخیره فایل ممکن نبود.")

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل پشتیبان", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = read_club(path)
            validate_desktop_club(data)
        except (MigrationError, OSError, ValueError, KeyError, TypeError, RecursionError):
            self.host.notify("فایل پشتیبان معتبر نیست.")
            return
        confirm = Dialog(self, "بازیابی اطلاعات")
        confirm.body.addWidget(
            Text("اطلاعات فعلی با اطلاعات این فایل جایگزین می‌شود. ادامه می‌دهید؟", wrap=True)
        )
        action_row(confirm.body, confirm.accept, confirm.reject, "بازیابی اطلاعات")
        if confirm.exec():
            self.host.club = data
            self.host.commit("اطلاعات بازیابی شد.")
        confirm.deleteLater()

    def import_legacy(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "انتخاب gym.db قدیمی", "", "SQLite (*.db *.sqlite *.sqlite3)"
        )
        if not path:
            return
        try:
            result = migrate_desktop(Path(path), self.host.club)
        except (MigrationError, OSError, ValueError, KeyError, TypeError) as error:
            self.host.notify(f"وارد کردن gym.db ممکن نبود: {error}")
            return

        confirm = Dialog(self, "وارد کردن اطلاعات مردان")
        confirm.body.addWidget(
            Text(
                f"{result['members']} عضو و {result['guests']} مهمان از gym.db خوانده شد. "
                "بخش مردان جایگزین می‌شود؛ بخش بانوان تغییر نمی‌کند. "
                "قبل از جایگزینی نسخهٔ پشتیبان ذخیره می‌شود.",
                wrap=True,
            )
        )
        if result["warnings"]:
            confirm.body.addWidget(Text("هشدارها: " + " ".join(result["warnings"]), wrap=True))
        action_row(confirm.body, confirm.accept, confirm.reject, "وارد کردن")
        if confirm.exec():
            backup = self.host.folder / f"club-before-gym-import-{now()}.json"
            try:
                save_club(backup, self.host.club)
            except OSError:
                self.host.notify("ساخت نسخهٔ پشتیبان ممکن نبود؛ تغییری اعمال نشد.")
            else:
                self.host.club = result["club"]
                self.host.commit("اطلاعات مردان از gym.db وارد شد؛ بانوان تغییر نکردند.")
        confirm.deleteLater()

    def dashboard(self):
        self.body.addLayout(
            heading("ChartColumn", self.club["name"], "نمای کلی " + SECTIONS[self.host.department])
        )
        visits = self.data["visits"]
        today = date_text(now())
        for label, count, destination in (
            ("اعضای فعال", sum(m.get("active", True) and not m.get("isGuest", False) for m in self.data["members"]), "members"),
            ("حاضرین در باشگاه", sum(v["exit"] is None for v in visits), "reception"),
            ("ورودهای امروز", sum(date_text(v["enter"]) == today and v.get("kind", "in") != "denied" for v in visits), "visits"),
            ("پلن‌های عضویت", len(self.data["plans"]), "plans"),
        ):
            self.body.addWidget(divider())
            row = Button(label, style="icon", height=44, align_start=True)
            row.row.addWidget(Text(fa(count), 17, 700, GOLD))
            row.clicked.connect(lambda _=False, key=destination: self.host.navigate(key))
            self.body.addWidget(row)

    def table_widget(self, columns, rows):
        grid = QTableWidget(len(rows), len(columns))
        grid.setHorizontalHeaderLabels(columns)
        grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        grid.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        grid.setFont(font(14))
        grid.setShowGrid(False)
        grid.verticalHeader().hide()
        grid.verticalHeader().setDefaultSectionSize(56)
        grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        grid.horizontalHeader().setFixedHeight(47)
        grid.setMinimumHeight(min(500, max(120, 52 + len(rows) * 56)))
        grid.setStyleSheet("""
            QTableWidget { background: #17171C; color: #F5F5F5; border: none; }
            QHeaderView::section { border: none; background: #24242B; color: #A5A5AD; }
            QTableWidget::item { border-bottom: 1px solid #34343D; }
        """)
        for i, row in enumerate(rows):
            if isinstance(row, RowSeparator):
                grid.setSpan(i, 0, 1, len(columns))
                grid.setRowHeight(i, 14)
                wrap = QWidget()
                wrap_layout = box(wrap, margins=(14, 6, 14, 6))
                line = divider()
                line.setStyleSheet("background: #6E5A2E;")
                wrap_layout.addWidget(line)
                grid.setCellWidget(i, 0, wrap)
                continue
            for j, value in enumerate(row):
                if isinstance(value, tuple):
                    text, handler = value[0], value[1]
                    color = value[2] if len(value) > 2 else GOLD
                    button = Button(text, style="icon", color=color, height=49, size=14)
                    button.clicked.connect(lambda _=False, fn=handler: fn())
                    grid.setCellWidget(i, j, button)
                else:
                    item = QTableWidgetItem(str(value))
                    if isinstance(value, ColoredStatus):
                        item.setForeground(QBrush(QColor(value.color)))
                    item.setTextAlignment(ALIGN.AlignCenter)
                    grid.setItem(i, j, item)
        return grid

    def table(self, columns, rows):
        grid = self.table_widget(columns, rows)
        self.body.addWidget(grid)
        return grid

    def members(self):
        reception = self.name == "reception"
        if reception:
            self.body.addWidget(Text(
                "کد یا شماره کارت را وارد کنید؛ ورود و خروج با همان کد ثبت می‌شود.",
                14, 500, MUTED, wrap=True,
            ))
            scan_row = box(horizontal=True, gap=10)
            code_input = QLineEdit()
            code_input.setAccessibleName("کد یا شماره کارت")
            code_input.setPlaceholderText("مثلاً 11000")
            code_input.setMaxLength(100)
            scan_row.addWidget(code_input, 1)
            scan_row.addWidget(action(
                "ثبت تردد", lambda: self.scan_code(code_input.text()),
                primary=True, glyph="IdCard", width=150,
            ))
            self.body.addLayout(scan_row)
            code_input.returnPressed.connect(lambda: self.scan_code(code_input.text()))
        controls = box(horizontal=True)
        query = QLineEdit()
        query.setMaximumWidth(350)
        query.setPlaceholderText("جستجوی نام، شماره همراه یا کد")
        controls.addWidget(query)
        controls.addStretch()
        if not reception:
            controls.addWidget(action("عضو جدید", self.edit_member, primary=True, glyph="Plus"))
        elif self.data["allowGuests"]:
            controls.addWidget(action("پذیرش مهمان", self.guest, primary=True, glyph="Plus"))
        else:
            controls.addWidget(action("تنظیمات پذیرش", lambda: self.host.navigate("settings", "guests")))
        self.body.addLayout(controls)
        visits = [v for v in self.data["visits"] if not v.get("exit")]
        plans = {p["id"]: p["name"] for p in self.data["plans"]}
        timestamp = now()
        rows = []
        present_member_rows = []
        absent_member_rows = []
        if reception:
            for guest in (v for v in visits if v["member"] is None):
                rows.append(
                    [
                        guest["name"],
                        "مهمان",
                        "",
                        "تک‌جلسه",
                        "حاضر",
                        ("ثبت خروج", lambda g=guest: self.exit(g), EXIT_COLOR),
                    ]
                )
        for m in self.data["members"]:
            if m.get("isGuest", False):
                continue
            normalized = normalize_member(m, self.data, timestamp)
            status_key = status_of(normalized, timestamp)
            status = STATUS_LABELS[status_key]
            edit = ("مدیریت", lambda item=m: self.member_actions(item))
            if reception:
                edit = ("ویرایش", lambda item=m: self.edit_member(item))
                visit = next((v for v in visits if v["member"] == m["id"]), None)
                status = "حاضر از " + time_text(visit["enter"]) if visit else "خارج از باشگاه"
                if visit:
                    edit = ("ثبت خروج", lambda v=visit: self.exit(v), EXIT_COLOR)
                elif not normalized.get("active", True):
                    edit = "غیرفعال"
                elif normalized.get("sessionsLeft", 0) <= 0:
                    edit = "بدون جلسه"
                else:
                    edit = ("ثبت ورود", lambda item=m: self.check_in(item["name"], item["id"]), ENTRY_COLOR)
            else:
                status = colored_status(status_key)
            row = [m["name"], m["phone"], str(m.get("cardId", "") or "—"), plans.get(m["plan"], "—")]
            if not reception:
                row.extend([
                    fa(normalized.get("sessionsLeft", 0)),
                    fa(max(0, days_left(normalized, timestamp))),
                ])
            row.extend([status, edit])
            if reception:
                (present_member_rows if visit else absent_member_rows).append(row)
            else:
                rows.append(row)
        if reception:
            # Present members first so their exit can be registered quickly;
            # a thin separator marks the start of the absent group.
            present_count = len(rows) + len(present_member_rows)
            rows.extend(present_member_rows)
            if absent_member_rows and present_count:
                rows.append(RowSeparator())
            rows.extend(absent_member_rows)
        columns = ["نام و نام خانوادگی", "شماره همراه", "کد عضویت / کارت", "پلن عضویت"]
        if not reception:
            columns.extend(["جلسه باقی‌مانده", "روز باقی‌مانده"])
        columns.extend(["وضعیت", "عملیات"])
        grid = self.table(columns, rows)

        def filter_rows(value):
            term = digits(value.strip()).lower()
            for index, row in enumerate(rows):
                if isinstance(row, RowSeparator):
                    grid.setRowHidden(index, bool(term))
                    continue
                haystack = digits(" ".join(str(row[i]) for i in range(3))).lower()
                grid.setRowHidden(index, term not in haystack)

        query.textChanged.connect(filter_rows)

    def edit_member(self, member=None):
        m = member or {}
        timestamp = now()
        current = normalize_member(m, self.data, timestamp) if member else {}
        first_plan = next((plan for plan in self.data["plans"] if plan.get("active", True)), self.data["plans"][0])
        initial_days = days_left(current, timestamp) if member else first_plan.get("days", 30)
        photo = m.get("photo", "")
        editor = Editor(self, "ویرایش عضو" if member else "عضو جدید", columns=2)
        editor.line("name", "نام و نام خانوادگی", m.get("name", ""))
        editor.line("phone", "شماره همراه (اختیاری)", m.get("phone", ""), 11, optional=True)
        editor.line("cardId", "کد عضویت / شماره کارت", m.get("cardId", ""), 100)
        editor.options(
            "plan",
            "پلن عضویت",
            [
                (p["id"], p["name"])
                for p in self.data["plans"]
                if p.get("active", True) or p["id"] == m.get("plan", first_plan["id"])
            ],
            m.get("plan", first_plan["id"]),
        )
        if member:
            editor.fields["plan"].setEnabled(False)
            editor.fields["plan"].setToolTip("برای تغییر پلن از تمدید عضویت و پرداخت استفاده کنید.")
        if member:
            # In the edit form the operator can still adjust the remaining
            # days/sessions; adjustments are logged by adjust_member.
            editor.line("days", "روز باقی‌مانده", str(initial_days), 4, numeric=True, signed=True)
            editor.line(
                "sessionsLeft",
                "جلسه باقی‌مانده",
                str(current.get("sessionsLeft", first_plan.get("sessions", 0))),
                4,
                numeric=True,
            )
        else:
            # In the registration form days/sessions come from the plan and
            # are shown as information only, not editable fields.
            plan_info = Text(
                f"روز اعتبار پلن: {fa(int(first_plan.get('days', 0)))} روز\n"
                f"جلسات پلن: {fa(int(first_plan.get('sessions', 0)))} جلسه",
                13,
                500,
                MUTED,
                wrap=True,
            )
            editor.body.addWidget(plan_info)
        if member:
            editor.line(
                "debt", "بدهی (تومان)", str(current.get("debt", 0)), 12, numeric=True, step=MONEY_STEP
            )
        else:
            initial_plan = next(
                (plan for plan in self.data["plans"] if plan["id"] == first_plan["id"]),
                first_plan,
            )
            editor.line(
                "paid",
                "مبلغ پرداختی (تومان)",
                str(int(initial_plan.get("price", 0))),
                12,
                numeric=True,
                step=MONEY_STEP,
            )
            editor.line("discount", "تخفیف", "0", 12, numeric=True, step=MONEY_STEP)
            editor.options(
                "unit", "واحد تخفیف", [("amount", "تومان"), ("percent", "درصد")], "amount"
            )
            payment_summary = Text("", 13, 500, MUTED, wrap=True)
            editor.body.addWidget(payment_summary)
            editor.body.addWidget(Text(
                "روز و جلسه از پلن انتخابی گرفته می‌شود. با تغییر پلن یا تخفیف، مبلغ پرداختی به‌روز می‌شود و بدهی باقی‌مانده محاسبه می‌شود.",
                13, 400, MUTED, wrap=True,
            ))

            def selected_plan():
                return next(
                    (
                        plan for plan in self.data["plans"]
                        if plan["id"] == editor.fields["plan"].currentData()
                    ),
                    None,
                )

            def discount_value(plan):
                value_text = digits(editor.fields["discount"].text())
                value = int(value_text) if value_text.isdecimal() else 0
                price = int(plan.get("price", 0)) if plan else 0
                return calculate_discount_amount(
                    price, value, editor.fields["unit"].currentData()
                )

            def update_payment_summary(*_):
                plan = selected_plan()
                price = int(plan.get("price", 0)) if plan else 0
                discount = discount_value(plan)
                paid_text = digits(editor.fields["paid"].text())
                paid_value = int(paid_text) if paid_text.isdecimal() else 0
                debt = calculate_remaining_debt(price, paid_value, discount=discount)
                payment_summary.setText(
                    f"قیمت پلن: {fa(price)} تومان\n"
                    f"تخفیف: {fa(discount)} تومان\n"
                    f"مبلغ پرداختی: {fa(paid_value)} تومان\n"
                    f"بدهی بعد از ثبت: {fa(debt)} تومان"
                )

            def discount_changed(*_):
                plan = selected_plan()
                price = int(plan.get("price", 0)) if plan else 0
                editor.fields["paid"].setText(str(price - discount_value(plan)))
                update_payment_summary()

            def change_plan(*_):
                plan = selected_plan()
                editor.fields["discount"].setText("0")
                if plan is not None:
                    plan_info.setText(
                        f"روز اعتبار پلن: {fa(int(plan.get('days', 0)))} روز\n"
                        f"جلسات پلن: {fa(int(plan.get('sessions', 0)))} جلسه"
                    )
                    editor.fields["paid"].setText(str(int(plan.get("price", 0))))
                update_payment_summary()

            def change_unit(*_):
                editor.fields["discount"].set_step(
                    MONEY_STEP if editor.fields["unit"].currentData() == "amount" else 1
                )
                editor.fields["discount"].setText("0")
                discount_changed()

            editor.fields["plan"].currentIndexChanged.connect(change_plan)
            editor.fields["unit"].currentIndexChanged.connect(change_unit)
            editor.fields["discount"].textChanged.connect(discount_changed)
            editor.fields["paid"].textChanged.connect(update_payment_summary)
            update_payment_summary()
        editor.flag("active", "عضویت فعال", m.get("active", True))
        photo_label = Text("عکس انتخاب شده" if photo else "بدون عکس", 13, 500, MUTED)
        editor.body.addWidget(photo_label)

        def choose_photo():
            nonlocal photo
            path, _ = QFileDialog.getOpenFileName(self, "انتخاب عکس عضو", "", "Images (*.png *.jpg *.jpeg *.webp)")
            if not path:
                return
            source = Path(path)
            try:
                if source.stat().st_size > 1_000_000:
                    self.host.notify("حجم عکس نباید بیشتر از ۱ مگابایت باشد.")
                    return
                mime = {
                    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"
                }.get(source.suffix.lower())
                if not mime:
                    self.host.notify("فرمت عکس پشتیبانی نمی‌شود.")
                    return
                photo = "data:" + mime + ";base64," + base64.b64encode(source.read_bytes()).decode("ascii")
                photo_label.setText("عکس انتخاب شد")
            except OSError:
                self.host.notify("خواندن عکس ممکن نبود.")

        def remove_photo():
            nonlocal photo
            photo = ""
            photo_label.setText("بدون عکس")

        photo_actions = box(horizontal=True, gap=10)
        photo_actions.addWidget(action("انتخاب عکس", choose_photo, width=150))
        photo_actions.addWidget(action("حذف عکس", remove_photo, width=150))
        photo_actions.addStretch()
        editor.body.addLayout(photo_actions)

        def validate(changes):
            if member and changes["plan"] != member.get("plan"):
                return "برای تغییر پلن از تمدید عضویت و پرداخت استفاده کنید."
            value = changes["phone"] = digits(changes["phone"])
            if value:
                if not value.isdecimal() or len(value) != 11 or not value.startswith("09"):
                    return "شماره همراه باید ۱۱ رقم و با ۰۹ شروع شود."
                if any(
                    other.get("phone", "") == value and other is not member
                    for other in self.data["members"]
                ):
                    return "این شماره قبلا ثبت شده است."
            code = normalize_card_id(changes["cardId"])
            changes["cardId"] = code
            if not code:
                return "کد عضویت یا شماره کارت را وارد کنید."
            if any(
                other is not member
                and normalize_card_id(other.get("cardId", "")) == code
                for other in self.data["members"]
            ):
                return "این کد برای عضو دیگری ثبت شده است."
            money_fields = ("sessionsLeft", "debt") if member else ("paid", "discount")
            for key in money_fields:
                number = digits(changes[key])
                if not number.isdecimal():
                    return "جلسه و مبلغ باید اعداد صحیح و غیر منفی باشند."
                changes[key] = int(number)
            if member:
                day_value = digits(changes["days"])
                unsigned_day = day_value[1:] if day_value.startswith("-") else day_value
                if not unsigned_day.isdecimal():
                    return "روز باقی‌مانده باید عدد صحیح باشد."
                changes["days"] = int(day_value)
                if changes["days"] < 0 and changes["days"] != initial_days:
                    return "روز باقی‌مانده نمی‌تواند منفی باشد."
            if not member:
                plan = next(
                    (row for row in self.data["plans"] if row["id"] == changes["plan"]),
                    None,
                )
                if plan is None:
                    return "پلن معتبر نیست."
                changes["days"] = int(plan.get("days", 0))
                changes["sessionsLeft"] = int(plan.get("sessions", 0))
                if changes["unit"] == "percent" and changes["discount"] > 100:
                    return "تخفیف درصدی نمی‌تواند بیشتر از ۱۰۰ باشد."
                changes["discountAmount"] = calculate_discount_amount(
                    int(plan.get("price", 0)), changes["discount"], changes["unit"]
                )

        changes = editor.get_values(validate)
        if not changes:
            return
        timestamp = now()
        if member:
            adjustment_values = {"sessions": changes["sessionsLeft"], "debt": changes["debt"]}
            if changes["days"] != initial_days:
                adjustment_values["days"] = changes["days"]
            adjusted, logged = adjust_member_logic(
                self.data, member["id"], adjustment_values, timestamp,
            )
            adjusted_member = next(row for row in adjusted["members"] if row["id"] == member["id"])
            basic = dict(member)
            basic.update(
                name=changes["name"].strip(),
                phone=changes["phone"],
                cardId=changes["cardId"],
                plan=changes["plan"],
                active=changes["active"],
                sessionsLeft=adjusted_member["sessionsLeft"],
                expires=adjusted_member["expires"],
                debt=adjusted_member["debt"],
            )
            if photo:
                basic["photo"] = photo
            else:
                basic.pop("photo", None)
            adjusted["members"] = [basic if row["id"] == member["id"] else row for row in adjusted["members"]]
            self.club[self.host.department] = adjusted
            self.data = adjusted
            self.host.commit("اطلاعات عضو ذخیره شد و اصلاح دستی ثبت شد." if logged else "اطلاعات عضو ذخیره شد.")
        else:
            days = changes["days"]
            created = {
                "id": next_id(self.data["members"]),
                "name": changes["name"].strip(),
                "phone": changes["phone"],
                "cardId": changes["cardId"],
                "plan": changes["plan"],
                "active": changes["active"],
                "expires": start_of_day(timestamp) + days * DAY_MS,
                "sessionsLeft": changes["sessionsLeft"],
                "isGuest": False,
            }
            if photo:
                created["photo"] = photo
            try:
                updated, _, payment = create_member_logic(
                    self.data, created, changes["paid"], timestamp, discount=changes["discountAmount"]
                )
            except ValueError as error:
                self.host.notify(str(error))
                return
            self.data = updated
            self.club[self.host.department] = updated
            self.host.commit(
                "عضو جدید و پرداخت ثبت شد." if payment else "عضو جدید ثبت شد."
            )

    def member_actions(self, member):
        dialog = Dialog(self, member["name"])
        dialog.body.addWidget(Text("مدیریت عضویت و پرداخت", 15, 600, MUTED))

        def run(handler):
            dialog.reject()
            handler()

        actions = [
            ("ویرایش اطلاعات", lambda: self.edit_member(member)),
            ("تمدید عضویت و پرداخت", lambda: self.renew(member)),
            ("تاریخچه", lambda: self.member_history(member)),
            (
                "غیرفعال کردن کارت" if member.get("active", True) else "فعال‌سازی کارت",
                lambda: self.toggle_member(member),
            ),
        ]
        for label, handler in actions:
            dialog.body.addWidget(
                action(label, lambda h=handler: run(h), width=300), 0, ALIGN.AlignHCenter
            )
        dialog.exec()

    def toggle_member(self, member):
        member["active"] = not member.get("active", True)
        self.host.commit("وضعیت کارت تغییر کرد.")

    def renew(self, member):
        current = normalize_member(member, self.data, now())
        editor = Editor(self, "تمدید عضویت و پرداخت")
        editor.body.addWidget(
            Text(f"{current['name']} — بدهی فعلی: {fa(current['debt'])} تومان", 14, 500, MUTED)
        )
        plans = [(None, "فقط پرداخت بدهی")] + [
            (plan["id"], plan["name"]) for plan in self.data["plans"] if plan.get("active", True)
        ]
        selected = current.get("plan") if any(plan[0] == current.get("plan") for plan in plans) else None
        editor.options("plan", "پلن", plans, selected)
        editor.line("discount", "تخفیف", "0", 12, numeric=True, step=MONEY_STEP)
        editor.options("unit", "واحد تخفیف", [("amount", "تومان"), ("percent", "درصد")], "amount")
        initial_plan = next((plan for plan in self.data["plans"] if plan["id"] == selected), None)
        editor.line(
            "paid",
            "مبلغ پرداختی (تومان)",
            initial_plan["price"] if initial_plan else current["debt"],
            12,
            numeric=True,
            step=MONEY_STEP,
        )
        summary = Text("", 13, 500, MUTED, wrap=True)
        editor.body.addWidget(summary)

        def selected_plan():
            return next(
                (row for row in self.data["plans"] if row["id"] == editor.fields["plan"].currentData()),
                None,
            )

        def discount_amount_for(plan):
            discount_text = digits(editor.fields["discount"].text())
            discount_value = int(discount_text) if discount_text.isdecimal() else 0
            price = int(plan.get("price", 0)) if plan else 0
            return calculate_discount_amount(
                price, discount_value, editor.fields["unit"].currentData()
            )

        def update_summary(*_):
            plan = selected_plan()
            price = int(plan.get("price", 0)) if plan else 0
            paid_text = digits(editor.fields["paid"].text())
            paid_value = int(paid_text) if paid_text.isdecimal() else 0
            discount_amount = discount_amount_for(plan)
            debt_after = calculate_remaining_debt(
                price, paid_value, prior_debt=current.get("debt", 0), discount=discount_amount
            )
            summary.setText(
                f"قیمت پلن: {fa(price)} تومان\n"
                f"تخفیف: {fa(discount_amount)} تومان\n"
                f"مبلغ پرداختی: {fa(paid_value)} تومان\n"
                f"بدهی بعد از ثبت: {fa(debt_after)} تومان"
            )

        def discount_changed(*_):
            plan = selected_plan()
            price = int(plan.get("price", 0)) if plan else 0
            paid_value = price - discount_amount_for(plan) if plan else current.get("debt", 0)
            editor.fields["paid"].setText(str(paid_value))
            update_summary()

        def change_plan(*_):
            editor.fields["discount"].setText("0")
            plan = selected_plan()
            editor.fields["paid"].setText(
                str(int(plan.get("price", 0)) if plan else current.get("debt", 0))
            )
            update_summary()

        def change_unit(*_):
            editor.fields["discount"].set_step(
                MONEY_STEP if editor.fields["unit"].currentData() == "amount" else 1
            )
            editor.fields["discount"].setText("0")
            discount_changed()

        editor.fields["plan"].currentIndexChanged.connect(change_plan)
        editor.fields["unit"].currentIndexChanged.connect(change_unit)
        editor.fields["discount"].textChanged.connect(discount_changed)
        editor.fields["paid"].textChanged.connect(update_summary)
        update_summary()

        def validate(changes):
            for key in ("discount", "paid"):
                value = digits(changes[key])
                if not value.isdecimal():
                    return "مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند."
                changes[key] = int(value)
            if changes["unit"] == "percent" and changes["discount"] > 100:
                return "تخفیف درصدی نمی‌تواند بیشتر از ۱۰۰ باشد."
            plan = next((row for row in self.data["plans"] if row["id"] == changes["plan"]), None)
            price = int(plan.get("price", 0)) if plan else 0
            changes["discountAmount"] = calculate_discount_amount(
                price, changes["discount"], changes["unit"]
            )

        value = editor.get_values(validate, "ثبت پرداخت")
        if not value:
            return
        try:
            updated, _ = renew_member_logic(
                self.data, current["id"], value["plan"], value["paid"], value["discountAmount"], now()
            )
        except ValueError as error:
            self.host.notify(str(error))
            return
        self.club[self.host.department] = updated
        self.data = updated
        self.host.commit("تمدید عضویت و پرداخت ثبت شد.")

    def member_history(self, member):
        dialog = Dialog(self, f"تاریخچه {member['name']}")
        mode = QComboBox()
        mode.addItem("آخرین مراجعات", "visits")
        mode.addItem("آخرین پرداخت‌ها", "payments")
        mode.addItem("اصلاحات دستی", "adjustments")
        dialog.body.addWidget(mode)
        holder = QWidget()
        holder_layout = box(holder)
        dialog.body.addWidget(holder)

        def refresh():
            while holder_layout.count():
                item = holder_layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
            kind = mode.currentData()
            if kind == "visits":
                rows = [
                    [date_text(v["enter"]), time_text(v["enter"]), time_text(v["exit"]) if v.get("exit") else "حاضر"]
                    for v in sorted(
                        (v for v in self.data.get("visits", []) if v.get("member") == member["id"]),
                        key=lambda v: v["enter"], reverse=True,
                    )[:30]
                ]
                columns = ["تاریخ", "ورود", "خروج"]
            elif kind == "payments":
                payments = self.data.get("payments") or self.data.get("legacyPayments", [])
                rows = [
                    [date_text(p["time"]), p.get("plan", ""), fa(p.get("amount", 0)), fa(p.get("discount", 0)) or "—"]
                    for p in sorted(
                        (p for p in payments if p.get("member") == member["id"]),
                        key=lambda p: p.get("time", 0), reverse=True,
                    )[:30]
                ]
                columns = ["تاریخ", "پلن", "مبلغ", "تخفیف"]
            else:
                adjustments = self.data.get("adjustments") or self.data.get("legacyAdjustments", [])
                rows = [
                    [
                        date_text(row["time"]),
                        {"sessions": "جلسه", "days": "روز", "debt": "بدهی"}.get(row.get("field"), row.get("field", "")),
                        f"{fa(row.get('oldValue', 0))} ← {fa(row.get('newValue', 0))}",
                    ]
                    for row in sorted(
                        (row for row in adjustments if row.get("member") == member["id"]),
                        key=lambda row: row.get("time", 0), reverse=True,
                    )[:30]
                ]
                columns = ["تاریخ", "نوع اصلاح", "مقدار"]
            holder_layout.addWidget(self.table_widget(columns, rows))

        mode.currentIndexChanged.connect(lambda _=None: refresh())
        refresh()
        dialog.exec()

    def apply_scan_result(self, updated, result):
        self.data = updated
        self.club[self.host.department] = updated
        self.host.commit(result["message"])

    def check_in(self, name, member=None, amount=None):
        if member is not None:
            updated, result = enter_member(self.data, member, now())
            self.apply_scan_result(updated, result)
            return
        charge = self.data["fee"] if amount is None else amount
        try:
            updated, _ = register_guest_logic(self.data, charge, now())
        except ValueError as error:
            self.host.notify(str(error))
            return
        self.apply_scan_result(updated, {"message": "ورود مهمان ثبت شد."})

    def scan_code(self, code):
        if not normalize_card_id(code):
            self.host.notify("کد کارت را وارد کنید.")
            return
        try:
            updated, result = scan_card_logic(self.data, code, now())
        except ValueError as error:
            self.host.notify(str(error))
            return
        self.apply_scan_result(updated, result)

    def scan(self):
        editor = Editor(self, "اسکن کارت عضو")
        editor.line("code", "کد کارت", "", 100)

        def validate(changes):
            if not normalize_card_id(changes["code"]):
                return "کد کارت را وارد کنید."

        value = editor.get_values(validate, "ثبت")
        if value:
            self.scan_code(value["code"])

    def guest(self):
        editor = Editor(self, "پذیرش مهمان")
        editor.body.addWidget(Text("نام مهمان: مهمان · بدون کد کارت", 14, 500, MUTED))
        editor.line("amount", "مبلغ دریافتی (تومان)", self.data["fee"], 12, numeric=True, step=MONEY_STEP)

        def validate(changes):
            if not changes["amount"].isdecimal():
                return "مبلغ مهمان باید یک عدد صحیح و غیر منفی باشد."
            changes["amount"] = int(changes["amount"])

        value = editor.get_values(validate, "ثبت ورود")
        if value:
            self.check_in("مهمان", amount=value["amount"])

    def exit(self, visit):
        visit["exit"] = now()
        self.host.commit("خروج ثبت شد.")

    def plans(self):
        self.body.addWidget(action("پلن جدید", self.edit_plan, primary=True, glyph="Plus"))
        rows = [
            [
                p["name"], fa(p["days"]), fa(p.get("sessions", 0)), fa(p["price"]),
                colored_status("active" if p.get("active", True) else "inactive"),
                ("ویرایش", lambda plan=p: self.edit_plan(plan)),
            ]
            for p in self.data["plans"]
        ]
        self.table(["نام پلن", "روز", "جلسه", "مبلغ", "وضعیت", "عملیات"], rows)

    def edit_plan(self, plan=None):
        p = plan or {}
        editor = Editor(self, "ویرایش پلن" if plan else "پلن جدید")
        editor.line("name", "نام پلن", p.get("name", ""))
        editor.line("days", "مدت اعتبار (روز)", p.get("days", 30), 4, numeric=True)
        editor.line("sessions", "تعداد جلسه", p.get("sessions", 16), 4, numeric=True)
        editor.line("price", "مبلغ (تومان)", p.get("price", ""), 12, numeric=True, step=MONEY_STEP)
        editor.flag("active", "پلن فعال", p.get("active", True))

        def validate(changes):
            for key in ("days", "price"):
                if not changes[key].isdecimal() or not int(changes[key]):
                    return "مدت اعتبار و مبلغ باید عدد مثبت باشند."
                changes[key] = int(changes[key])
            if not changes["sessions"].isdecimal():
                return "تعداد جلسه باید عدد صحیح و غیر منفی باشد."
            changes["sessions"] = int(changes["sessions"])

        changes = editor.get_values(validate)
        if changes:
            if plan:
                plan.update(changes)
            else:
                self.data["plans"].append(dict(id=next_id(self.data["plans"]), **changes))
            self.host.commit()

    def finance(self):
        timestamp = now()
        locked = self.host.finance_locked()
        if locked:
            self.body.addWidget(Text("حساب قفل است. برای مشاهده و ثبت تراکنش، رمز حساب را وارد کنید.", 14, 500, MUTED))
        content = QWidget()
        content_layout = box(content, gap=16)
        self.body.addWidget(content)

        def refresh():
            clear_layout(content_layout)
            if self.host.finance_locked():
                return
            stats = revenue_stats(self.data, timestamp)
            debt_members = sum(
                normalize_member(row, self.data, timestamp).get("debt", 0) > 0
                for row in self.data.get("members", []) if not row.get("isGuest", False)
            )
            money = lambda value: fa(round(value)) + " تومان"
            content_layout.addWidget(KpiGrid([
                {"label": "درآمد امروز", "value": money(stats["today"])},
                {"label": "درآمد این ماه", "value": money(stats["month"]), "note": f"تخفیف ماه: {money(stats['discountsMonth'])}"},
                {"label": "پیش‌بینی پایان ماه", "value": money(stats["projection"]), "note": "بر اساس میانگین روزانه این ماه"},
                {"label": "بدهی معوق", "value": money(stats["debt"]), "note": f"{fa(debt_members)} عضو بدهکار"},
            ]))
            month_stats = stats["months"]
            charts = box(horizontal=True, gap=12)
            charts.addWidget(BarChart(
                "سهم پلن‌ها از درآمد این ماه",
                [label for label, _ in stats["plans"]],
                [value for _, value in stats["plans"]],
            ), 1)
            charts.addWidget(BarChart(
                "درآمد ۶ ماه اخیر (تومان)",
                [item["label"] for item in month_stats],
                [item["value"] for item in month_stats],
            ), 1)
            content_layout.addLayout(charts)
            records = financial_records(self.data)
            payments = [row for row in records if row["source"] == "payment"]
            payment_rows = [[
                date_text(row["time"]) + " " + time_text(row["time"]),
                next((m.get("name", "") for m in self.data.get("members", []) if m.get("id") == row.get("member")), "—"),
                row.get("plan", ""), fa(row.get("amount", 0)), fa(row.get("discount", 0)) or "—",
            ] for row in payments[:12]]
            bottom = box(horizontal=True, gap=12)
            bottom.addWidget(self.table_widget(["تاریخ", "نام", "پلن", "مبلغ", "تخفیف"], payment_rows), 1)
            bottom.addWidget(LineChart(
                "درآمد تجمعی این ماه در برابر ماه قبل", stats["current"], stats["previous"], stats["monthLength"]
            ), 1)
            content_layout.addLayout(bottom)
            ledger_rows = [[
                date_text(row["time"]) + " " + time_text(row["time"]),
                "پرداخت عضو" if row["source"] == "payment" else "تراکنش دستی",
                row.get("label", ""), fa(abs(row.get("amount", 0))),
                "درآمد" if row.get("amount", 0) >= 0 else "هزینه",
            ] for row in records]
            content_layout.addWidget(Text("دفتر پرداخت‌ها و تراکنش‌ها", 16, 650, TEXT))
            content_layout.addWidget(self.table_widget(["تاریخ", "نوع", "شرح", "مبلغ", "جهت"], ledger_rows))
            content_layout.addWidget(action("ثبت درآمد / هزینه دستی", self.manual_transaction, glyph="Plus"))

        refresh()

    def toggle_finance_lock(self):
        self.host.toggle_finance_lock()

    def manual_transaction(self):
        if self.host.finance_locked():
            self.host.notify("حساب‌وکتاب قفل است. ابتدا آن را باز کنید.")
            return
        editor = Editor(self, "ثبت درآمد یا هزینه")
        editor.line("label", "شرح", "", 12)
        editor.line("amount", "مبلغ (تومان)", "", 12, numeric=True, step=MONEY_STEP)
        editor.options("kind", "نوع", [("income", "درآمد"), ("expense", "هزینه")], "income")

        def validate(changes):
            if not changes["label"].strip():
                return "شرح تراکنش را وارد کنید."
            value = digits(changes["amount"])
            if not value.isdecimal() or int(value) <= 0:
                return "مبلغ باید عدد صحیح و مثبت باشد."
            changes["amount"] = int(value) * (1 if changes["kind"] == "income" else -1)

        value = editor.get_values(validate)
        if value:
            target = self.data.setdefault("manualEntries", []) if "manualEntries" in self.data else self.data.setdefault("entries", [])
            target.append({
                "id": next_id(target), "label": value["label"].strip(),
                "amount": value["amount"], "time": now(),
            })
            self.host.commit("تراکنش دستی ثبت شد.")

    def visit_code(self, visit, blank=False):
        member = next(
            (m for m in self.data["members"] if m["id"] == visit.get("member")), None
        )
        value = (member.get("cardId", "") if member else "") or visit.get("cardId", "")
        return str(value) if value else ("" if blank else "—")

    def export_csv(self, filename, columns, rows):
        path, _ = QFileDialog.getSaveFileName(self, "خروجی گزارش", filename, "CSV (*.csv)")
        if not path:
            return
        try:
            with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(columns)
                for row in rows:
                    values = [str(value) for value in row]
                    writer.writerow(
                        ["'" + value if value.startswith(("+", "-", "=", "@")) else value for value in values]
                    )
            self.host.notify("گزارش ذخیره شد.")
        except OSError:
            self.host.notify("ذخیره فایل ممکن نبود.")

    def summary_reports(self):
        timestamp = now()
        today = start_of_day(timestamp)
        period = QComboBox()
        period.setAccessibleName("بازه گزارش")
        for label, value in (("امروز", "today"), ("۷ روز اخیر", "7"), ("۳۰ روز اخیر", "30"), ("۹۰ روز اخیر", "90"), ("این ماه", "month")):
            period.addItem(label, value)
        period.setCurrentIndex(2)
        mode = QComboBox()
        mode.setAccessibleName("نوع جدول گزارش")
        mode.addItem("پرمراجعه‌ترین اعضا", "frequent")
        mode.addItem("غایب‌ها (بیش از ۱۴ روز)", "absent")
        controls = box(horizontal=True, gap=10)
        controls.addWidget(period)
        controls.addWidget(mode)
        controls.addStretch()
        controls.addWidget(action("خروجی تردد", lambda: export_visits_report(period), glyph="Download"))
        controls.addWidget(action("خروجی اعضا", lambda: export_members_report(period), glyph="Download"))
        self.body.addLayout(controls)
        content = QWidget()
        content_layout = box(content, gap=16)
        self.body.addWidget(content)

        def selected_range():
            value = period.currentData()
            if value == "today":
                start, days = today, 1
            elif value == "month":
                month_date = start_of_jalali_month(datetime.fromtimestamp(timestamp / 1000).date())
                start = int(datetime.combine(month_date, datetime.min.time()).timestamp() * 1000)
                days = max(1, round((today - start) / DAY_MS) + 1)
            else:
                days = int(value)
                start = today - (days - 1) * DAY_MS
            return start, today + DAY_MS, days

        def export_visits_report(period_widget):
            start, end, _ = selected_range()
            rows = []
            for visit in visits_between(self.data, start, end):
                name = visit["name"] + (
                    " (مهمان)"
                    if not visit.get("member") and visit.get("kind", "in") != "denied"
                    else ""
                )
                code = self.visit_code(visit, blank=True)
                entered = datetime.fromtimestamp(visit["enter"] / 1000)
                if visit.get("kind", "in") == "denied":
                    rows.append([format_jalali(entered.date(), True), time_text(visit["enter"]), name, code, "رد شد"])
                    continue
                rows.append([format_jalali(entered.date(), True), time_text(visit["enter"]), name, code, "ورود"])
                if visit.get("exit"):
                    exited = datetime.fromtimestamp(visit["exit"] / 1000)
                    rows.append([format_jalali(exited.date(), True), time_text(visit["exit"]), name, code, "خروج"])
            self.export_csv(
                "gym-visits-report.csv", ["تاریخ", "ساعت", "نام", "کد", "نوع"], rows
            )

        def export_members_report(period_widget):
            start, end, days = selected_range()
            stats = visit_stats(self.data, start, end, days)
            last = last_visits(self.data)
            rows = []
            for row in self.data.get("members", []):
                member = normalize_member(row, self.data, timestamp)
                if member.get("isGuest"):
                    continue
                member_id = member["id"]
                last_at = last.get(member_id)
                rows.append([
                    member["name"], member.get("phone", ""), member.get("cardId", ""),
                    fa(stats["perMember"].get(member_id, {}).get("count", 0)),
                    format_jalali(datetime.fromtimestamp(last_at / 1000).date(), True) if last_at else "",
                    fa(member.get("sessionsLeft", 0)), STATUS_LABELS[status_of(member, timestamp)],
                ])
            self.export_csv(
                "gym-members.csv",
                ["نام", "تلفن", "کد", "مراجعه در بازه", "آخرین مراجعه", "جلسه مانده", "وضعیت"],
                rows,
            )

        def refresh():
            clear_layout(content_layout)
            start, end, days = selected_range()
            stats = visit_stats(self.data, start, end, days)
            average, stay_count = stats["stayAll"]
            peak_hour = stats["peakHour"]
            self_body_items = [
                {"label": "مراجعه در این بازه", "value": fa(stats["total"]), "note": f"{fa(stats['guests'])} مهمان"},
                {"label": "اعضای متمایز", "value": fa(stats["unique"]), "note": f"از {fa(len(self.data.get('members', [])))} ثبت‌شده"},
                {"label": "میانگین روزانه", "value": fa(round(stats["perDay"], 1)), "note": "هر عضو در هر روز یک بار"},
                {
                    "label": "میانگین مدت حضور",
                    "value": f"{fa(round(average))} دقیقه" if average is not None else "—",
                    "note": f"{fa(stay_count)} خروج ثبت‌شده" if stay_count else "خروجی ثبت نشده",
                },
                {
                    "label": "شلوغ‌ترین ساعت",
                    "value": f"{fa(peak_hour)} تا {fa(peak_hour + 1)}" if peak_hour is not None else "—",
                    "note": f"{fa(stats['hours'][peak_hour])} مراجعه" if peak_hour is not None else "",
                },
            ]
            content_layout.addWidget(KpiGrid(self_body_items))
            charts = box(horizontal=True, gap=12)
            charts.addWidget(BarChart("ساعات شلوغی (ساعت ورود)", [fa(hour) for hour in range(24)], stats["hours"], stats["peakHour"]), 1)
            charts.addWidget(BarChart("مراجعه به تفکیک روز هفته", WEEKDAYS, stats["weekdays"], stats["peakDay"]), 1)
            content_layout.addLayout(charts)
            last = last_visits(self.data)
            if mode.currentData() == "frequent":
                rows = []
                ordered = sorted(stats["perMember"].items(), key=lambda item: item[1]["count"], reverse=True)
                for member_id, item in ordered:
                    member = next((row for row in self.data["members"] if row["id"] == member_id), {})
                    rows.append([
                        item["name"], fa(item["count"]), date_text(item["last"]) + " " + time_text(item["last"]),
                        fa(member.get("sessionsLeft", 0)),
                    ])
                columns = ["نام", "تعداد مراجعه", "آخرین مراجعه", "جلسه مانده"]
            else:
                rows = []
                for member in absent_members(self.data, timestamp):
                    last_at = last.get(member["id"])
                    rows.append([
                        member["name"], date_text(last_at) if last_at else "—",
                        fa((today - start_of_day(last_at)) // DAY_MS) if last_at else "—",
                        fa(member.get("sessionsLeft", 0)),
                    ])
                columns = ["نام", "آخرین مراجعه", "روز غیبت", "جلسه مانده"]
            content_layout.addWidget(self.table_widget(columns, rows))

        period.currentIndexChanged.connect(lambda _=None: refresh())
        mode.currentIndexChanged.connect(lambda _=None: refresh())
        refresh()

    def reports(self):
        visits = self.data["visits"]
        is_visits = self.name == "visits"

        def local_day(timestamp):
            return datetime.fromtimestamp(timestamp / 1000).date()

        def visit_code(visit):
            member = next(
                (m for m in self.data["members"] if m["id"] == visit.get("member")), None
            )
            value = (member.get("cardId", "") if member else "") or visit.get("cardId", "")
            return str(value) if value else "—"

        if is_visits:
            columns = ["نام", "کد عضویت / کارت", "نوع", "تاریخ", "ورود", "خروج"]
            rows = [
                [
                    v["name"],
                    visit_code(v),
                    "رد شد" if v.get("kind", "in") == "denied" else ("عضو" if v["member"] else "مهمان"),
                    date_text(v["enter"]),
                    time_text(v["enter"]),
                    time_text(v["exit"]) if v["exit"] else "حاضر",
                ]
                for v in visits
            ]
            row_days = [local_day(v["enter"]) for v in visits]
            first_day = min(row_days) if row_days else date.today() - timedelta(days=29)
            last_day = max(row_days) if row_days else date.today()
        else:
            columns = ["تاریخ", "تعداد ورود", "مهمان", "تعداد خروج"]
            days = {}
            for v in visits:
                days.setdefault(local_day(v["enter"]), []).append(v)
            rows = [
                [
                    date_text(group[0]["enter"]),
                    fa(len(group)),
                    fa(sum(not v["member"] for v in group)),
                    fa(sum(bool(v["exit"]) for v in group)),
                ]
                for group in days.values()
            ]
            row_days = list(days)
            first_day = min(row_days) if row_days else date.today() - timedelta(days=29)
            last_day = max(row_days) if row_days else date.today()

        visible = [True] * len(rows)

        def download():
            path, _ = QFileDialog.getSaveFileName(self, "خروجی گزارش", "Padra-report.csv", "CSV (*.csv)")
            if not path:
                return
            try:
                with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(columns)
                    for i, row in enumerate(rows):
                        if visible[i]:
                            values = [str(value) for value in row]
                            writer.writerow(
                                ["'" + value if value.startswith(("+", "-", "=", "@")) else value for value in values]
                            )
                self.host.notify("گزارش ذخیره شد.")
            except OSError:
                self.host.notify("ذخیره فایل ممکن نبود.")

        controls = box(horizontal=True, gap=10)
        if is_visits:
            start_field = JalaliDateField("از تاریخ (شمسی)", format_jalali(first_day, True))
            end_field = JalaliDateField("تا تاریخ (شمسی)", format_jalali(last_day, True))
            start_field.setMaximumWidth(250)
            end_field.setMaximumWidth(250)

            def apply_range():
                try:
                    start = parse_jalali_date(start_field.text())
                    end = parse_jalali_date(end_field.text())
                except ValueError as error:
                    self.host.notify(str(error))
                    return
                if start > end:
                    self.host.notify("تاریخ شروع نمی‌تواند بعد از تاریخ پایان باشد.")
                    return
                for i, day in enumerate(row_days):
                    visible[i] = start <= day <= end
                refresh()

            def reset_range():
                start_field.setText(format_jalali(first_day, True))
                end_field.setText(format_jalali(last_day, True))
                visible[:] = [True] * len(rows)
                refresh()

            controls.addWidget(start_field)
            controls.addWidget(end_field)
        else:
            today = QCheckBox("فقط امروز")

            def filter_date(checked):
                for i, day in enumerate(row_days):
                    visible[i] = not checked or day == date.today()
                refresh()

            today.toggled.connect(filter_date)
            controls.addWidget(today)
        controls.addStretch()
        controls.addWidget(action("خروجی CSV", download, glyph="Download"))
        self.body.addLayout(controls)
        if is_visits:
            # Match the date input/calendar row, not the label above the field.
            date_height = max(
                38,
                start_field.edit.sizeHint().height(),
                end_field.edit.sizeHint().height(),
                start_field.calendar_button.height(),
                end_field.calendar_button.height(),
            )
            range_actions = box(horizontal=True, gap=10)
            range_actions.addWidget(action(
                "نمایش", apply_range, primary=True, width=110, height=date_height,
            ))
            range_actions.addWidget(action("همه", reset_range, width=90, height=date_height))
            range_actions.addStretch()
            self.body.addLayout(range_actions)

        def refresh():
            for i in range(len(rows)):
                grid.setRowHidden(i, not visible[i])

        grid = self.table(columns, rows)
        refresh()
