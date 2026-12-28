"""Local desktop data helpers: JSON backup IO and per-section password storage."""

import hashlib
import hmac
import json
import secrets
import shutil
import time
from pathlib import Path

from PySide6.QtCore import (
    QCalendar,
    QDateTime,
    QIODevice,
    QLocale,
    QObject,
    QSaveFile,
    QSettings,
    QThreadPool,
    Signal,
    Slot,
)

LOCALE = QLocale(QLocale.Language.Persian, QLocale.Country.Iran)
CALENDAR = QCalendar(QCalendar.System.Jalali)
ACCESS_SECTIONS = ("men", "women", "accounts")
ACCESS_FILENAME = "access.ini"
LEGACY_ACCESS_FILENAME = "demo-access.ini"


class LocalAccess(QObject):
    """Store per-section password salts/hashes in the local data folder.

    There is deliberately no default password: the first ``change`` call for a
    section performs initial setup, while ``verify`` fails closed until a
    password has been set for that section.
    """

    finished = Signal(bool, str)

    def __init__(self, folder):
        super().__init__()
        folder = Path(folder)
        self.path = str(folder / ACCESS_FILENAME)
        self._migrate_legacy_store(folder)

    def _migrate_legacy_store(self, folder):
        current = Path(self.path)
        legacy = Path(folder) / LEGACY_ACCESS_FILENAME
        if current.exists() or not legacy.is_file():
            return
        try:
            shutil.copyfile(legacy, current)
        except OSError:
            pass

    def has_password(self, section):
        store = QSettings(self.path, QSettings.Format.IniFormat)
        return bool(store.value(section, ""))

    def missing_password_sections(self):
        return tuple(section for section in ACCESS_SECTIONS if not self.has_password(section))

    @Slot(str, str, str)
    def change(self, section, current, new):
        QThreadPool.globalInstance().start(lambda: self._check(section, current, new))

    def verify(self, section, candidate):
        QThreadPool.globalInstance().start(lambda: self._check(section, candidate))

    def _check(self, section, current, new=None):
        try:
            store = QSettings(self.path, QSettings.Format.IniFormat)
            saved = store.value(section, "")
            if store.status() != QSettings.Status.NoError:
                raise OSError
            if saved:
                salt, encoded = saved.split(":")
                hashed = self._derive(current, bytes.fromhex(salt))
                valid = hmac.compare_digest(hashed, encoded)
            else:
                # Initial setup only: setting a password for a section that has
                # none yet. Verification (new is None) fails closed.
                valid = new is not None
            if not valid:
                message = (
                    "رمز درست نیست."
                    if saved
                    else "برای این بخش هنوز رمز تعیین نشده است؛ ابتدا آن را در تنظیمات، امنیت تعیین کنید."
                )
                self.finished.emit(False, message)
                return
            if new is not None:
                salt = secrets.token_bytes(16)
                store.setValue(section, salt.hex() + ":" + self._derive(new, salt))
                store.sync()
                if store.status() != QSettings.Status.NoError:
                    raise OSError
        except (TypeError, ValueError, OSError):
            self.finished.emit(False, "دسترسی به فایل رمزهای محلی ممکن نبود.")
            return
        self.finished.emit(True, "")

    @staticmethod
    def _derive(secret, salt):
        return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, 600_000).hex()


# Backward-compatible name for hosts/tests written against the preview adapter.
DemoAccess = LocalAccess


def now():
    return int(time.time() * 1000)


def date_text(timestamp):
    date = QDateTime.fromMSecsSinceEpoch(timestamp).date()
    return LOCALE.toString(date, QLocale.FormatType.ShortFormat, CALENDAR)


def time_text(timestamp):
    return LOCALE.toString(QDateTime.fromMSecsSinceEpoch(timestamp).time(), "HH:mm")


def fa(value):
    return LOCALE.toString(value)


def save_club(path, data):
    out = QSaveFile(str(path))
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if (
        not out.open(QIODevice.OpenModeFlag.WriteOnly)
        or out.write(payload) != len(payload)
        or not out.commit()
    ):
        raise OSError(out.errorString())


def read_club(path):
    """Keep the demo JSON separate from login settings and validate before replacing it."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))

    def text(value):
        if not isinstance(value, str) or len(value) > 500:
            raise ValueError

    def number(value):
        if type(value) is not int or value < 0 or value > 2**53 - 1:
            raise ValueError

    for field in ("name", "phone", "manager", "address"):
        text(data[field])
    if "managerPhoto" in data and (
        not isinstance(data["managerPhoto"], str) or len(data["managerPhoto"]) > 2_000_000
    ):
        raise ValueError
    for key in ("men", "women"):
        b = data[key]
        if type(b["allowGuests"]) is not bool or not b["plans"]:
            raise ValueError
        number(b["fee"])
        if "debtLimit" in b:
            number(b["debtLimit"])
        for group in ("plans", "members", "visits", "entries"):
            if not isinstance(b[group], list):
                raise TypeError
        for p in b["plans"]:
            text(p["name"])
            for field in ("price", "days", "id"):
                number(p[field])
        ids = {p["id"] for p in b["plans"]}
        for m in b["members"]:
            text(m["name"])
            text(m["phone"])
            number(m["id"])
            if type(m["active"]) is not bool or (not m.get("isGuest", False) and m["plan"] not in ids):
                raise ValueError
        for v in b["visits"]:
            text(v["name"])
            number(v["enter"])
            for field in ("exit", "member"):
                if v[field] is not None:
                    number(v[field])
        for e in b["entries"]:
            text(e["label"])
            number(e["time"])
            number(abs(e["amount"]))
    return data
