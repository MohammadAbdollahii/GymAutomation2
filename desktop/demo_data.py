"""Local sample data for the preview. Not part of the reusable settings widget."""

import hashlib
import hmac
import json
import secrets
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
DEMO_PASSWORD = "12345678"


class DemoAccess(QObject):
    """Only the standalone example uses this adapter. Never send real credentials."""

    finished = Signal(bool, str)

    def __init__(self, folder):
        super().__init__()
        self.path = str(folder / "demo-access.ini")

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
                valid = current in (DEMO_PASSWORD, "۱۲۳۴۵۶۷۸")
            if not valid:
                self.finished.emit(False, "رمز فعلی درست نیست. برای رمز اولیه، راهنما را ببینید.")
                return
            if new is not None:
                salt = secrets.token_bytes(16)
                store.setValue(section, salt.hex() + ":" + self._derive(new, salt))
                store.sync()
                if store.status() != QSettings.Status.NoError:
                    raise OSError
        except (TypeError, ValueError, OSError):
            self.finished.emit(False, "دسترسی به فایل رمزهای نمونه ممکن نبود.")
            return
        self.finished.emit(True, "")

    @staticmethod
    def _derive(secret, salt):
        return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, 600_000).hex()


def now():
    return int(time.time() * 1000)


def date_text(timestamp):
    date = QDateTime.fromMSecsSinceEpoch(timestamp).date()
    return LOCALE.toString(date, QLocale.FormatType.ShortFormat, CALENDAR)


def time_text(timestamp):
    return LOCALE.toString(QDateTime.fromMSecsSinceEpoch(timestamp).time(), "HH:mm")


def fa(value):
    return LOCALE.toString(value)


def _branch(names):
    t, hour = now(), 3_600_000
    day = 86_400_000
    return {
        "allowGuests": True,
        "fee": 180_000,
        "guestHours": 2,
        "resetSeconds": 5,
        "debtLimit": 2_000_000,
        "autoBackup": True,
        "lastBackup": None,
        "lastReset": None,
        "plans": [
            {"id": 1, "name": "ماهانه", "days": 30, "sessions": 16, "price": 1_500_000, "active": True},
            {"id": 2, "name": "سه ماهه", "days": 90, "sessions": 48, "price": 3_900_000, "active": True},
            {"id": 3, "name": "شش ماهه", "days": 180, "sessions": 72, "price": 7_200_000, "active": True},
        ],
        "members": [
            {
                "id": i + 1,
                "name": name,
                "phone": f"0912000000{i + 1}",
                "cardId": f"{1001 + i}",
                "plan": i % 3 + 1,
                "active": True,
                "expires": t + (30 + (i % 3) * 30) * day,
                "sessionsLeft": 16 - (i % 3),
                "debt": 0,
                "isGuest": False,
            }
            for i, name in enumerate(names)
        ],
        "visits": [
            {"id": 1, "member": 1, "name": names[0], "enter": t - hour // 2, "exit": None},
            {"id": 2, "member": 2, "name": names[1], "enter": t - 2 * hour, "exit": t - hour},
            {"id": 3, "member": 3, "name": names[2], "enter": t - 24 * hour, "exit": t - 23 * hour},
        ],
        "entries": [
            {"id": 1, "label": f"شهریه ماهانه {names[0]}", "amount": 1_500_000, "time": t - hour // 2},
            {"id": 2, "label": "خرید لوازم باشگاه", "amount": -500_000, "time": t - 24 * hour},
        ],
        "payments": [],
        "adjustments": [],
    }


def sample():
    return {
        "manager": "امیر رضایی",
        "name": "باشگاه پادرا",
        "phone": "02100000000",
        "address": "تهران، سعادت‌آباد",
        "men": _branch(["مهدی شریفی", "علی محمدی", "فرهاد حیدری", "سامان کریمی", "آرش نوری"]),
        "women": _branch(["الهام احمدی", "سارا حقیقی", "نیکا حیدری", "مینا نوری", "مهسا یوسفی"]),
    }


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
    if path.stat().st_size > 4_000_000:
        raise ValueError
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
