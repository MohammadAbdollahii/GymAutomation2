"""Example club screens for trying the navigation, independent of the editor."""

import csv
from pathlib import Path

from demo_data import date_text, fa, now, read_club, save_club, time_text
from demo_dialogs import Dialog, Editor, action_row, input_line
from desktop_migration import MigrationError, migrate_desktop
from padra.security import SECTIONS
from padra.ui import ALIGN, GOLD, MUTED, Button, Text, box, divider, font, heading
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHeaderView,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
)


def digits(text):
    return "".join(str(int(c)) if c.isdecimal() else c for c in text)


def action(title, handler, *, primary=False, glyph=None, width=160):
    button = Button(
        title, glyph, "primary" if primary else "secondary", size=14, icon_size=18, weight=680, height=44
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
            "reports": self.reports,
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
        description = "قوانین پذیرش مهمان در " + SECTIONS[self.host.department] + " را مشخص کنید."
        self.body.addLayout(heading("UsersRound", "پذیرش و مهمان", description))
        check = QCheckBox("امکان ثبت ورود مهمان بدون عضویت")
        check.setChecked(self.data["allowGuests"])
        self.body.addWidget(check, 0, ALIGN.AlignAbsolute | ALIGN.AlignRight)
        fee = input_line(self.body, "هزینه هر جلسه مهمان (تومان)", self.data["fee"], 12)
        fee.setEnabled(check.isChecked())
        check.toggled.connect(fee.setEnabled)

        def submit():
            if check.isChecked() and not fee.text().isdecimal():
                self.host.notify("هزینه هر جلسه را به عدد وارد کنید.")
                return
            self.data["allowGuests"] = check.isChecked()
            if check.isChecked():
                self.data["fee"] = int(fee.text())
            self.host.commit()

        action_row(self.body, submit, self.host.show_page)

    def backup(self):
        self.body.addLayout(
            heading(
                "Database",
                "پشتیبان و داده‌ها",
                "فایل پشتیبان شامل اطلاعات هر دو بخش است و رمزها را در بر نمی‌گیرد.",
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
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.host.notify("فایل پشتیبان معتبر نیست یا بیشتر از ۴ مگابایت است.")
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
            ("اعضای فعال", sum(m["active"] for m in self.data["members"]), "members"),
            ("حاضرین در باشگاه", sum(v["exit"] is None for v in visits), "reception"),
            ("ورودهای امروز", sum(date_text(v["enter"]) == today for v in visits), "visits"),
            ("پلن‌های عضویت", len(self.data["plans"]), "plans"),
        ):
            self.body.addWidget(divider())
            row = Button(label, style="icon", height=44, align_start=True)
            row.row.addWidget(Text(fa(count), 17, 700, GOLD))
            row.clicked.connect(lambda _=False, key=destination: self.host.navigate(key))
            self.body.addWidget(row)

    def table(self, columns, rows):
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
            for j, value in enumerate(row):
                if isinstance(value, tuple):
                    text, handler = value
                    button = Button(text, style="icon", color=GOLD, height=49, size=14)
                    button.clicked.connect(lambda _=False, fn=handler: fn())
                    grid.setCellWidget(i, j, button)
                else:
                    item = QTableWidgetItem(value)
                    item.setTextAlignment(ALIGN.AlignCenter)
                    grid.setItem(i, j, item)
        self.body.addWidget(grid)
        return grid

    def members(self):
        reception = self.name == "reception"
        controls = box(horizontal=True)
        query = QLineEdit()
        query.setMaximumWidth(350)
        query.setPlaceholderText("جستجوی نام یا شماره همراه")
        controls.addWidget(query)
        controls.addStretch()
        if not reception:
            controls.addWidget(action("عضو جدید", self.edit_member, primary=True, glyph="Plus"))
        elif self.data["allowGuests"]:
            controls.addWidget(action("پذیرش مهمان", self.guest, primary=True, glyph="Plus"))
        else:
            controls.addWidget(action("تنظیمات پذیرش", lambda: self.host.navigate("settings", "guests")))
        self.body.addLayout(controls)
        visits = [v for v in self.data["visits"] if not v["exit"]]
        plans = {p["id"]: p["name"] for p in self.data["plans"]}
        rows = []
        if reception:
            for guest in (v for v in visits if v["member"] is None):
                rows.append(
                    [guest["name"], "مهمان", "تک‌جلسه", "حاضر", ("ثبت خروج", lambda g=guest: self.exit(g))]
                )
        for m in self.data["members"]:
            status = "فعال" if m["active"] else "غیرفعال"
            edit = ("ویرایش", lambda item=m: self.edit_member(item))
            if reception:
                visit = next((v for v in visits if v["member"] == m["id"]), None)
                status = "حاضر از " + time_text(visit["enter"]) if visit else "خارج از باشگاه"
                if visit:
                    edit = ("ثبت خروج", lambda v=visit: self.exit(v))
                elif m["active"]:
                    edit = ("ثبت ورود", lambda item=m: self.check_in(item["name"], item["id"]))
                else:
                    edit = "غیرفعال"
            rows.append([m["name"], m["phone"], plans[m["plan"]], status, edit])
        grid = self.table(["نام و نام خانوادگی", "شماره همراه", "پلن عضویت", "وضعیت", "عملیات"], rows)

        def filter_rows(value):
            for index, row in enumerate(rows):
                grid.setRowHidden(index, digits(value.strip()) not in " ".join(row[:2]))

        query.textChanged.connect(filter_rows)

    def edit_member(self, member=None):
        m = member or {}
        editor = Editor(self, "ویرایش عضو" if member else "عضو جدید")
        editor.line("name", "نام و نام خانوادگی", m.get("name", ""))
        editor.line("phone", "شماره همراه", m.get("phone", ""), 11)
        editor.options(
            "plan", "پلن عضویت", [(p["id"], p["name"]) for p in self.data["plans"]], m.get("plan")
        )
        editor.flag("active", "عضویت فعال", m.get("active", True))

        def validate(changes):
            value = changes["phone"] = digits(changes["phone"])
            if not value.isdecimal() or len(value) != 11 or not value.startswith("09"):
                return "شماره همراه باید ۱۱ رقم و با ۰۹ شروع شود."
            if any(other["phone"] == value and other is not member for other in self.data["members"]):
                return "این شماره قبلا ثبت شده است."

        changes = editor.get_values(validate)
        if changes:
            if member:
                member.update(changes)
            else:
                self.data["members"].insert(0, dict(id=now(), **changes))
            self.host.commit("اطلاعات عضو ذخیره شد.")

    def check_in(self, name, member=None):
        t = now()
        self.data["visits"].insert(0, {"name": name, "member": member, "enter": t, "exit": None})
        if member is None and self.data["fee"]:
            self.data["entries"].insert(
                0, {"label": "پذیرش مهمان: " + name, "amount": self.data["fee"], "time": t}
            )
        self.host.commit("ورود ثبت شد.")

    def guest(self):
        editor = Editor(self, "پذیرش مهمان")
        editor.line("name", "نام و نام خانوادگی مهمان")
        editor.body.addWidget(Text("هزینه: " + fa(self.data["fee"]) + " تومان", 14, 450, MUTED))
        value = editor.get_values(label="ثبت ورود")
        if value:
            self.check_in(value["name"])

    def exit(self, visit):
        visit["exit"] = now()
        self.host.commit("خروج ثبت شد.")

    def plans(self):
        self.body.addWidget(action("پلن جدید", self.edit_plan, primary=True, glyph="Plus"))
        rows = [
            [p["name"], fa(p["days"]), fa(p["price"]), ("ویرایش", lambda plan=p: self.edit_plan(plan))]
            for p in self.data["plans"]
        ]
        self.table(["نام پلن", "اعتبار (روز)", "مبلغ (تومان)", "عملیات"], rows)

    def edit_plan(self, plan=None):
        p = plan or {}
        editor = Editor(self, "ویرایش پلن" if plan else "پلن جدید")
        editor.line("name", "نام پلن", p.get("name", ""))
        editor.line("days", "مدت اعتبار (روز)", p.get("days", 30), 4)
        editor.line("price", "مبلغ (تومان)", p.get("price", ""), 12)

        def validate(changes):
            for key in ("days", "price"):
                if not changes[key].isdecimal() or not int(changes[key]):
                    return "مدت اعتبار و مبلغ باید عدد مثبت باشند."
                changes[key] = int(changes[key])

        changes = editor.get_values(validate)
        if changes:
            if plan:
                plan.update(changes)
            else:
                self.data["plans"].append(dict(id=now(), **changes))
            self.host.commit()

    def finance(self):
        entries = self.data["entries"]
        total = sum(e["amount"] for e in entries)
        row = box(horizontal=True)
        row.addWidget(Text("مانده: " + fa(total) + " تومان", 18, 700))
        row.addStretch()
        row.addWidget(action("تراکنش جدید", self.new_entry, primary=True, glyph="Plus"))
        self.body.addLayout(row)
        self.table(
            ["شرح تراکنش", "تاریخ", "نوع", "مبلغ (تومان)"],
            [
                [
                    e["label"],
                    date_text(e["time"]),
                    "درآمد" if e["amount"] > 0 else "هزینه",
                    fa(abs(e["amount"])),
                ]
                for e in entries
            ],
        )

    def new_entry(self):
        editor = Editor(self, "ثبت تراکنش")
        editor.options("sign", "نوع تراکنش", [(1, "درآمد"), (-1, "هزینه")])
        editor.line("label", "شرح تراکنش")
        editor.line("amount", "مبلغ (تومان)", limit=12)

        def validate(changes):
            if not changes["amount"].isdecimal() or not int(changes["amount"]):
                return "مبلغ باید بیشتر از صفر باشد."

        value = editor.get_values(validate, "ثبت تراکنش")
        if value:
            amount = int(value["amount"]) * value["sign"]
            self.data["entries"].insert(0, {"label": value["label"], "amount": amount, "time": now()})
            self.host.commit("تراکنش ثبت شد.")

    def reports(self):
        visits = self.data["visits"]
        if self.name == "visits":
            columns = ["نام", "نوع پذیرش", "تاریخ", "ورود", "خروج"]
            rows = [
                [
                    v["name"],
                    "عضو" if v["member"] else "مهمان",
                    date_text(v["enter"]),
                    time_text(v["enter"]),
                    time_text(v["exit"]) if v["exit"] else "حاضر",
                ]
                for v in visits
            ]
            date_index = 2
        else:
            columns = ["تاریخ", "تعداد ورود", "مهمان", "تعداد خروج"]
            days = {}
            for v in visits:
                days.setdefault(date_text(v["enter"]), []).append(v)
            rows = [
                [
                    day,
                    fa(len(group)),
                    fa(sum(not v["member"] for v in group)),
                    fa(sum(bool(v["exit"]) for v in group)),
                ]
                for day, group in days.items()
            ]
            date_index = 0

        def download():
            path, _ = QFileDialog.getSaveFileName(self, "خروجی گزارش", "Padra-report.csv", "CSV (*.csv)")
            if not path:
                return
            try:
                with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(columns)
                    for i, row in enumerate(rows):
                        if not grid.isRowHidden(i):
                            writer.writerow(
                                ["'" + s if s.startswith(("+", "-", "=", "@")) else s for s in row]
                            )
                self.host.notify("گزارش ذخیره شد.")
            except OSError:
                self.host.notify("ذخیره فایل ممکن نبود.")

        controls = box(horizontal=True)
        today = QCheckBox("فقط امروز")
        controls.addWidget(today)
        controls.addStretch()
        controls.addWidget(action("خروجی CSV", download, glyph="Download"))
        self.body.addLayout(controls)
        grid = self.table(columns, rows)

        def filter_date(checked):
            for i, row in enumerate(rows):
                grid.setRowHidden(i, checked and row[date_index] != date_text(now()))

        today.toggled.connect(filter_date)
