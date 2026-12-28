"""Run the standalone Padra Gym desktop app with: python main.py"""

import base64
import sys
from datetime import date, datetime
from pathlib import Path

from club_db import (
    AUTO_BACKUP_PREFIX,
    ClubStoreError,
    auto_backup_due,
    empty_club,
    migrate_legacy_data_folder,
    prune_auto_backups,
    read_club_db,
    save_club_db,
    touch_backup_timestamps,
)
from demo_data import CALENDAR, LOCALE, LocalAccess, now as current_time_ms, read_club, save_club
from demo_dialogs import AccessDialog, Editor, help_dialog
from demo_pages import DemoPage, action
from padra import SecurityPanel
from padra.security import SECTIONS
from padra.ui import (
    ALIGN,
    ASSETS,
    GOLD,
    MUTED,
    RTL,
    Artwork,
    Button,
    Icon,
    Text,
    box,
    divider,
    font,
    frame,
    scale_content,
    theme,
)
from PySide6.QtCore import QByteArray, QDate, QPoint, QStandardPaths, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QWidget,
)

NAV = {
    "dashboard": ("داشبورد", "LayoutDashboard"),
    "reception": ("پذیرش", "DoorOpen"),
    "members": ("اعضا", "UsersRound"),
    "plans": ("پلن‌های عضویت", "IdCard"),
    "finance": ("حساب و کتاب", "Wallet"),
    "visits": ("گزارش تردد", "History"),
    "reports": ("گزارش‌ها", "ChartColumn"),
    "settings": ("تنظیمات", "Settings"),
}
TABS = {
    "club": ("باشگاه", "Dumbbell"),
    "guests": ("پذیرش و مهمان", "UsersRound"),
    "security": ("امنیت", "ShieldCheck"),
    "backup": ("پشتیبان و داده‌ها", "Database"),
}


def avatar_pixmap(photo=""):
    """Return the circular manager avatar, falling back to the sample portrait."""
    source = QPixmap(str(ASSETS / "portrait.webp"))
    if isinstance(photo, str) and photo:
        try:
            header, encoded = photo.split(",", 1)
            if header not in {
                "data:image/png;base64",
                "data:image/jpeg;base64",
                "data:image/webp;base64",
            }:
                raise ValueError
            image = QPixmap()
            if image.loadFromData(QByteArray(base64.b64decode(encoded, validate=True))):
                source = image
        except (TypeError, ValueError):
            pass
    image = QPixmap(88, 88)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addEllipse(0, 0, 86, 86)
    painter.setClipPath(clip)
    scaled = source.scaled(
        86,
        86,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter.drawPixmap((86 - scaled.width()) // 2, (86 - scaled.height()) // 2, scaled)
    painter.setClipping(False)
    painter.setPen(QPen(QColor("#17171C"), 4))
    painter.setBrush(QColor(GOLD))
    painter.drawEllipse(2, 64, 19, 19)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


def avatar(photo=""):
    label = QLabel()
    label.setAccessibleName("عکس مدیر")
    label.setPixmap(avatar_pixmap(photo))
    return label


class Sidebar(QFrame):
    navigate = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.collapsed = False
        layout = box(self)
        self.brand = QWidget()
        self.brand.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        logo = box(self.brand, horizontal=True, gap=8)
        logo.addStretch()
        logo.addWidget(Icon("logo", 33, width=62))
        self.wordmark = QLabel(
            f'<span style="color:#F5F5F5">PADRA</span> <span style="color:{GOLD}">GYM</span>'
        )
        logo.addWidget(self.wordmark)
        logo.addStretch()
        layout.addWidget(self.brand)

        self.menu = box()
        layout.addLayout(self.menu)
        self.department = Button(
            SECTIONS["men"], "Dumbbell", "department", weight=650, icon_color=GOLD, align_start=True, gap=13
        )
        self.arrow = Icon("ChevronDown", 18)
        self.department.row.addWidget(self.arrow)
        self.menu.addWidget(self.department)
        self.menu.addWidget(divider())
        self.nav = box()
        self.menu.addLayout(self.nav)
        self.group = QButtonGroup(self)
        self.links = {}
        for key, (title, glyph) in NAV.items():
            link = Button(
                title,
                glyph,
                "nav",
                size=16,
                weight=510,
                gap=14,
                icon_size=21,
                color="#A5A5AD",
                icon_color="#A5A5AD",
                align_start=True,
            )
            link.clicked.connect(lambda _=False, destination=key: self.navigate.emit(destination))
            self.group.addButton(link)
            self.nav.addWidget(link)
            self.links[key] = link
        self.photo = Artwork(False)
        layout.addWidget(self.photo, 1)
        self.filler = QWidget()
        layout.addWidget(self.filler, 1)
        layout.addWidget(divider())
        self.profile = Button(style="profile", align_start=True, gap=12)
        self.profile.setAccessibleName("ویرایش پروفایل")
        self.avatar = avatar()
        self.profile.row.insertWidget(0, self.avatar)
        self.profile_info = QWidget()
        names = box(self.profile_info)
        self.manager = Text("", 15, 740)
        self.manager.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        names.addWidget(self.manager)
        names.addWidget(Text("مدیر باشگاه", 13, 400, MUTED))
        self.profile.row.insertWidget(1, self.profile_info, 1)
        self.more = Icon("EllipsisVertical", 20)
        self.profile.row.addWidget(self.more)
        layout.addWidget(self.profile)

    def update_layout(self, width, height, bar_height, zoom):
        compact = self.collapsed
        scale_content(self, 1 if compact else zoom)
        panel_width = 84 if compact else min(max(round(width * 0.1835), 210), round(287 * zoom))
        self.setFixedWidth(panel_width)
        self.brand.setFixedHeight(bar_height)
        brand_font = QFont("Barlow Condensed Black")
        brand_font.setItalic(True)
        brand_font.setPixelSize(round(panel_width * 0.12))
        self.wordmark.setFont(brand_font)
        pad = 15 if compact else round(panel_width * 0.073)
        self.menu.setContentsMargins(pad, 0, pad, 0)
        self.menu.setSpacing(min(round(23 * zoom), round(height * 0.021)))
        self.department.setFixedHeight(max(44, min(round(57 * zoom), round(height * 0.059))))
        self.nav.setSpacing(max(3, min(round(height * 0.0055), 7)))
        for link in self.links.values():
            link.setFixedHeight(max(36, min(round(54 * zoom), round(height * 0.0522))))
        for button in (*self.links.values(), self.department):
            button.row.setContentsMargins(14, 0, 15, 0)
            button.caption.setVisible(not compact)
            button.setToolTip(button.caption.text() if compact else "")
        for widget in (self.wordmark, self.arrow, self.more, self.profile_info):
            widget.setVisible(not compact)
        self.photo.setVisible(not compact)
        self.filler.setVisible(compact)
        self.profile_info.setFixedHeight(round(46 * zoom))
        self.profile.setFixedHeight(max(64, min(round(height * 0.095), round(95 * zoom))))
        self.profile.row.setContentsMargins(pad + 4, 0, pad + 4, 0)


class PadraWindow(QMainWindow):
    def __init__(self, folder=None):
        super().__init__()
        theme(self)
        self.setWindowIcon(QIcon(str(ASSETS / "padra.ico")))
        self.setMinimumSize(950, 600)
        self.folder = Path(
            folder or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        migrate_legacy_data_folder(self.folder)
        self.database_file = self.folder / "club.db"
        self.data_file = self.folder / "club.json"
        self.backups_dir = self.folder / "backups"
        was_first_run = not self.database_file.exists() and not self.data_file.exists()
        try:
            if self.database_file.exists():
                self.club = read_club_db(self.database_file)
            elif self.data_file.exists():
                # One-time migration from the previous JSON-only store.
                self.club = read_club(self.data_file)
                save_club_db(self.database_file, self.club)
            else:
                self.club = empty_club()
                save_club_db(self.database_file, self.club)
        except (OSError, ValueError, KeyError, TypeError, RecursionError, ClubStoreError):
            self.database_file = self.folder / "club-recovery.db"
            self.data_file = self.folder / "club-recovery.json"
            try:
                self.club = (
                    read_club_db(self.database_file)
                    if self.database_file.exists()
                    else read_club(self.data_file)
                    if self.data_file.exists()
                    else empty_club()
                )
                if not self.database_file.exists():
                    save_club_db(self.database_file, self.club)
            except (OSError, ValueError, KeyError, TypeError, RecursionError, ClubStoreError):
                self.club = empty_club()
                try:
                    save_club_db(self.database_file, self.club)
                except (OSError, ClubStoreError):
                    pass
            QTimer.singleShot(
                0,
                lambda: self.notify(
                    "فایل اصلی باشگاه قابل خواندن نبود. برای جلوگیری از خرابی، تغییرات در فایل جداگانه ذخیره می‌شود؛ برای بازیابی آن را از پشتیبان برگردانید."
                ),
            )
        self.access = LocalAccess(self.folder)
        self._finance_locked = True
        self._clock_day = date.today()
        self.department, self.page, self.tab = "men", "reception", "security"
        club_info_complete = all(
            isinstance(self.club.get(key), str) and self.club.get(key, "").strip()
            for key in ("name", "phone", "address")
        )
        if was_first_run or not club_info_complete:
            # First run (or incomplete club info): open club settings so the
            # operator completes the club identity before daily work.
            self.page, self.tab = "settings", "club"
            QTimer.singleShot(0, self._offer_first_run_setup)
        self._auto_backup_timer = QTimer(self)
        self._auto_backup_timer.setInterval(90_000)
        self._auto_backup_timer.timeout.connect(self._maybe_auto_backup)
        self._auto_backup_timer.start()
        self.dynamic = None
        self._setup()
        self.show_page()
        self._maybe_auto_backup()
        screen = self.screen().availableGeometry()
        self.resize(min(1440, screen.width() - 60), min(900, screen.height() - 100))

    def _setup(self):
        self.security_password_lookup = getattr(self.access, "has_password", None)
        central = frame("workspace")
        self.setCentralWidget(central)
        outer = box(central, horizontal=True)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.department.clicked.connect(self.choose_department)
        self.sidebar.profile.clicked.connect(self.edit_profile)
        outer.addWidget(self.sidebar)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(ALIGN.AlignHCenter | ALIGN.AlignTop)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(self.scroll, 1)
        self.content = QWidget()
        self.layout_main = box(self.content)
        self._setup_topbar()
        self._setup_tabs()
        self.top_gap = QWidget()
        self.layout_main.addWidget(self.top_gap)
        self.security = SecurityPanel()
        self.security.password_lookup = self.security_password_lookup
        if self.security.section:
            self.security.set_initial_setup(not self.security_password_lookup(self.security.section))
        self.security.changeRequested.connect(self.access.change)
        self.access.finished.connect(self.security.finish_change)
        self.security.passwordChanged.connect(
            lambda key: self.notify(f"رمز عبور {SECTIONS[key]} تغییر کرد.")
        )
        self.layout_main.addWidget(self.security)
        self.layout_main.addStretch(1)
        self.scroll.setWidget(self.content)
        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setTextFormat(Qt.TextFormat.PlainText)
        self.toast.setFont(font(15, 550))
        self.toast.hide()
        self.toast_timer = QTimer(self, singleShot=True, interval=3000)
        self.toast_timer.timeout.connect(self.toast.hide)

    def _setup_topbar(self):
        self.topbar = QWidget()
        row = box(self.topbar, horizontal=True, gap=12)
        self.toggle = Button(
            glyph="PanelRight", style="icon", color=MUTED, icon_size=23, height=38, hint="نوار کناری"
        )
        self.toggle.setFixedWidth(35)
        self.toggle.clicked.connect(self.toggle_sidebar)
        row.addWidget(self.toggle)
        self.title = Text("", 28, 800)
        row.addWidget(self.title)
        self.finance_lock_button = Button(
            glyph="LockKeyhole", style="icon", color=MUTED, icon_size=20, height=38, hint="قفل کردن"
        )
        self.finance_lock_button.setFixedWidth(38)
        self.finance_lock_button.clicked.connect(lambda _=False: self.toggle_finance_lock())
        row.addWidget(self.finance_lock_button)
        row.addStretch()
        row.addWidget(Icon("CalendarDays", 19))
        self.date = Text("", 14, 510, "#A5A5AD")
        self.show_date()
        self.clock = QTimer(self, interval=60_000)
        self.clock.timeout.connect(self.refresh_clock)
        self.clock.start()
        row.addWidget(self.date)
        row.addSpacing(10)
        line = frame("divider")
        line.setFixedSize(1, 25)
        row.addWidget(line)
        row.addSpacing(10)
        bell = Button(glyph="Bell", style="round", icon_size=21, height=42, hint="اعلان‌ها")
        bell.setFixedWidth(42)
        self.dot = QFrame(bell)
        self.dot.setGeometry(24, 7, 10, 10)
        self.dot.setStyleSheet(f"background:{GOLD}; border:2px solid #17171C; border-radius:5px;")
        bell.clicked.connect(lambda: self.notifications(bell))
        row.addWidget(bell)
        help_button = Button(
            glyph="CircleHelp", style="round", icon_size=21, height=42, hint="راهنمای برنامه"
        )
        help_button.setFixedWidth(42)
        help_button.clicked.connect(lambda: help_dialog(self))
        row.addWidget(help_button)
        self.layout_main.addWidget(self.topbar)

    def _setup_tabs(self):
        self.tab_bar = frame("tabBar")
        self.tab_group = QButtonGroup(self)
        self.tab_row = box(self.tab_bar, horizontal=True)
        self.tab_row.setContentsMargins(0, 4, 0, 4)
        self.tabs = {}
        for key, (title, glyph) in TABS.items():
            tab = Button(title, glyph, "tab", size=16, weight=600, color="#A5A5AD", height=None)
            tab.setFixedWidth(max(92, tab.sizeHint().width() + 18))
            tab.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            tab.clicked.connect(lambda _=False, name=key: self.navigate("settings", name))
            self.tab_group.addButton(tab)
            self.tabs[key] = tab
            self.tab_row.addWidget(tab)
        self.tab_row.addStretch()
        self.layout_main.addWidget(self.tab_bar)
        self.tab_line = divider()
        self.layout_main.addWidget(self.tab_line)

    def show_date(self):
        value = LOCALE.toString(QDate.currentDate(), LOCALE.FormatType.LongFormat, CALENDAR)
        self.date.setText(value.replace(" ", "، ", 1))

    def refresh_clock(self):
        self.show_date()
        today = date.today()
        if today == self._clock_day:
            return
        self._clock_day = today
        if self.page == "members":
            self.show_page()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "security"):
            self.update_spacing()

    def update_spacing(self):
        w, h = self.width(), self.height()
        zoom = max(1, min(1.30, round(min(w / 1560, h / 915) * 20) / 20))
        scale_content(self.topbar, zoom)
        scale_content(self.tab_bar, zoom)
        for tab in self.tabs.values():
            tab.setFixedWidth(max(round(92 * zoom), tab.sizeHint().width() + 18))
        self.content.setMaximumWidth(round(1500 * zoom))
        bar_height = max(68, min(round(h * 0.105), round(108 * zoom)))
        self.sidebar.update_layout(w, h, bar_height, zoom)
        self.topbar.setFixedHeight(bar_height)
        self.tab_bar.setFixedHeight(max(47, min(round(h * 0.071), round(72 * zoom))))
        self.tab_row.setSpacing(max(22, min(round(w * 0.031), 58)))
        pad = 21 if w < 1130 else min(round(56 * zoom), round(w * 0.0325))
        self.layout_main.setContentsMargins(pad, 0, pad, 8 if h < 710 else 12)
        gap = 16 if h < 710 else round(min(h * 0.036, 40 * zoom))
        self.top_gap.setFixedHeight(gap if self.page == "settings" else 12)
        self.security.set_spacing(h, w < 1130, zoom)

    def toggle_sidebar(self):
        self.sidebar.collapsed = not self.sidebar.collapsed
        self.update_spacing()

    def notify(self, message):
        self.toast.setText(message)
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 22)
        self.toast.raise_()
        self.toast.show()
        self.toast_timer.start()

    def notifications(self, bell):
        self.dot.hide()
        menu = QMenu(self)
        item = menu.addAction("یادآوری: از اطلاعات باشگاه نسخه پشتیبان بگیرید.")
        if menu.exec(bell.mapToGlobal(QPoint(0, bell.height() + 6))) == item:
            self.navigate("settings", "backup")
        menu.deleteLater()

    def edit_profile(self):
        dialog = Editor(self, "ویرایش پروفایل")
        dialog.line("manager", "نام و نام خانوادگی مدیر", self.club["manager"], 35)
        photo = self.club.get("managerPhoto", "")
        photo_preview = avatar(photo)
        dialog.body.addWidget(photo_preview, 0, ALIGN.AlignHCenter)
        photo_label = Text("عکس انتخاب شده" if photo else "بدون عکس", 13, 500, MUTED)
        dialog.body.addWidget(photo_label)

        def update_photo():
            photo_preview.setPixmap(avatar_pixmap(photo))
            photo_label.setText("عکس انتخاب شده" if photo else "بدون عکس")

        def choose_photo():
            nonlocal photo
            path, _ = QFileDialog.getOpenFileName(
                dialog, "انتخاب عکس مدیر", "", "Images (*.png *.jpg *.jpeg *.webp)"
            )
            if not path:
                return
            source = Path(path)
            try:
                if source.stat().st_size > 1_000_000:
                    self.notify("حجم عکس نباید بیشتر از ۱ مگابایت باشد.")
                    return
                mime = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                }.get(source.suffix.lower())
                if not mime:
                    self.notify("فرمت عکس پشتیبانی نمی‌شود.")
                    return
                photo = "data:" + mime + ";base64," + base64.b64encode(source.read_bytes()).decode("ascii")
                update_photo()
            except OSError:
                self.notify("خواندن عکس ممکن نبود.")

        def remove_photo():
            nonlocal photo
            photo = ""
            update_photo()

        photo_actions = box(horizontal=True, gap=10)
        photo_actions.addWidget(action("انتخاب عکس", choose_photo, width=150))
        photo_actions.addWidget(action("حذف عکس", remove_photo, width=150))
        photo_actions.addStretch()
        dialog.body.addLayout(photo_actions)

        changes = dialog.get_values()
        if changes:
            self.club.update(changes)
            if photo:
                self.club["managerPhoto"] = photo
            else:
                self.club.pop("managerPhoto", None)
            self.commit()

    def finance_locked(self):
        return self._finance_locked

    def set_finance_locked(self, locked):
        self._finance_locked = bool(locked)

    def toggle_finance_lock(self):
        if self._finance_locked:
            if not self.unlock("accounts"):
                return
            self._finance_locked = False
        else:
            self._finance_locked = True
        self.show_page()

    def unlock(self, section):
        dialog = AccessDialog(self, section, self.folder)
        result = dialog.exec()
        dialog.field.clear()
        dialog.deleteLater()
        return bool(result)

    def choose_department(self):
        if self.security.busy:
            return
        button = self.sidebar.department
        menu = QMenu(self)
        menu.setMinimumWidth(button.width())
        items = {menu.addAction(SECTIONS[k]): k for k in ("men", "women")}
        key = items.get(menu.exec(button.mapToGlobal(QPoint(0, button.height() + 6))))
        menu.deleteLater()
        if key and key != self.department and self.unlock(key):
            self.department = key
            self.sidebar.photo.set_image("training-women.webp" if key == "women" else "training.webp")
            self.security.clear()
            self.security.select_section(key)
            if self.page == "finance":
                self.page = "dashboard"
            self.show_page()
            self.notify(SECTIONS[key] + " فعال شد.")

    def navigate(self, page, tab=None):
        if self.security.busy:
            return
        if page == "finance" and self.page != page and self._finance_locked:
            if not self.unlock("accounts"):
                self.sidebar.links[self.page].setChecked(True)
                self.tabs[self.tab].setChecked(True)
                return
            self._finance_locked = False
        if page != self.page or tab and self.tab != tab:
            self.security.clear()
        self.page, self.tab = page, tab or self.tab
        self.show_page()

    def show_page(self):
        settings = self.page == "settings"
        title = NAV[self.page][0]
        self.title.setText(title)
        self.finance_lock_button.setVisible(self.page == "finance")
        lock_hint = "باز کردن قفل" if self._finance_locked else "قفل کردن"
        self.finance_lock_button.setToolTip(lock_hint)
        self.finance_lock_button.setAccessibleName(lock_hint)
        self.setWindowTitle(title + " | " + self.club["name"])
        self.sidebar.manager.setText(self.club["manager"])
        self.sidebar.avatar.setPixmap(avatar_pixmap(self.club.get("managerPhoto", "")))
        self.sidebar.department.caption.setText(SECTIONS[self.department])
        self.sidebar.department.setAccessibleName(SECTIONS[self.department])
        for key, button in self.sidebar.links.items():
            button.setChecked(key == self.page)
            button.caption.weight = 760 if key == self.page else 510
            button.caption.setFont(font(button.caption.font().pixelSize(), button.caption.weight))
        self.tab_bar.setVisible(settings)
        self.tab_line.setVisible(settings)
        self.tabs[self.tab].setChecked(True)
        if self.dynamic is not None:
            self.layout_main.removeWidget(self.dynamic)
            self.dynamic.hide()
            self.dynamic.deleteLater()
            self.dynamic = None
        is_security = settings and self.tab == "security"
        self.security.setVisible(is_security)
        if not is_security:
            self.dynamic = DemoPage(self, self.tab if settings else self.page)
            self.layout_main.insertWidget(self.layout_main.count() - 1, self.dynamic)
        self.update_spacing()
        self.scroll.verticalScrollBar().setValue(0)

    def commit(self, message="تغییرات ذخیره شد."):
        try:
            save_club_db(self.database_file, self.club)
        except (OSError, ClubStoreError, TypeError, ValueError):
            message = "ذخیره تغییرات در پایگاه داده ممکن نبود."
        self.show_page()
        self.notify(message)

    def _offer_first_run_setup(self):
        self.notify(
            "راه‌اندازی اولیه: اطلاعات باشگاه را در تنظیمات کامل کنید و برای هر بخش (مردان، بانوان و حساب) در زبانه امنیت رمز تعیین کنید."
        )

    def _maybe_auto_backup(self):
        try:
            if not hasattr(self, "_auto_backup_timer"):
                return
            now_ms = current_time_ms()
            if not auto_backup_due(self.club, now_ms):
                return
            self.backups_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.fromtimestamp(now_ms / 1000).strftime("%Y%m%d-%H%M%S")
            target = self.backups_dir / f"{AUTO_BACKUP_PREFIX}{stamp}.json"
            save_club(target, self.club)
            touch_backup_timestamps(self.club, now_ms)
            save_club_db(self.database_file, self.club)
            prune_auto_backups(self.backups_dir)
        except (OSError, TypeError, ValueError, ClubStoreError):
            pass

    def closeEvent(self, event):
        try:
            self._maybe_auto_backup()
        finally:
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ASSETS / "padra.ico")))
    app.setApplicationName("PadraGym")
    app.setStyle("Fusion")
    app.setLayoutDirection(RTL)
    app.setFont(font())
    window = PadraWindow()
    if window.screen().availableGeometry().height() < 900:
        window.showMaximized()
    else:
        window.show()
    code = app.exec()
    QThreadPool.globalInstance().waitForDone()
    return code


if __name__ == "__main__":
    sys.exit(main())
