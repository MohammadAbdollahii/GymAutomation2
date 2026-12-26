"""Small, dependency-free Jalali calendar helpers for the desktop app.

The conversion formulas mirror the web app's ``src/jalali.ts`` so both
applications display and parse the same dates.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

JALALI_MONTHS = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

_OFFSETS = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_LATIN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


class JalaliDateError(ValueError):
    """A user-readable invalid Jalali date."""


def to_persian_digits(value: str) -> str:
    return value.translate(_LATIN_DIGITS)


def _latin_digits(value: str) -> str:
    return value.translate(_PERSIAN_DIGITS)


def month_length(jy: int, jm: int) -> int:
    if not 1 <= jm <= 12:
        raise JalaliDateError("ماه شمسی معتبر نیست.")
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if jy % 33 in (1, 5, 9, 13, 17, 22, 26, 30) else 29


def to_jalali(value: date) -> tuple[int, int, int]:
    """Convert a Gregorian date to ``(year, month, day)`` in the Jalali calendar."""
    gy, gm, gd = value.year, value.month, value.day
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + _OFFSETS[gm - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def _jalali_day_number(jy: int, jm: int, jd: int) -> int:
    doy = (jm - 1) * 31 + jd - 1 if jm <= 6 else 186 + (jm - 7) * 30 + jd - 1
    q33, rem = divmod(jy + 1595, 33)
    q4, add = divmod(rem, 4)
    within = doy if add == 0 else 365 * add + 1 + doy
    return 12053 * q33 + 1461 * q4 + within


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Convert a Jalali date to a Gregorian ``date``."""
    if not 1 <= jy <= 9999:
        raise JalaliDateError("سال شمسی معتبر نیست.")
    if not 1 <= jd <= month_length(jy, jm):
        raise JalaliDateError("روز شمسی معتبر نیست.")
    anchor = date(2025, 3, 21)  # 1404/01/01
    delta = _jalali_day_number(jy, jm, jd) - _jalali_day_number(1404, 1, 1)
    try:
        return anchor + timedelta(days=delta)
    except OverflowError as error:
        raise JalaliDateError("تاریخ خارج از محدودهٔ تقویم است.") from error


def parse_jalali_date(value: str) -> date:
    """Parse ``1405/09/01`` with Latin/Persian digits and /, - or . separators."""
    cleaned = _latin_digits(str(value or "").strip())
    cleaned = re.sub(r"\s+", "", cleaned).replace("-", "/").replace(".", "/")
    parts = [part for part in cleaned.split("/") if part]
    if len(parts) != 3:
        raise JalaliDateError("تاریخ را کامل وارد کنید؛ مثلاً ۱۴۰۵/۰۹/۰۱")
    if not all(re.fullmatch(r"[0-9]+", part) for part in parts):
        raise JalaliDateError("تاریخ باید فقط عدد باشد؛ مثلاً ۱۴۰۵/۰۹/۰۱")
    jy, jm, jd = (int(part) for part in parts)
    if not 1200 <= jy <= 1600 or not 1 <= jm <= 12 or not 1 <= jd <= month_length(jy, jm):
        raise JalaliDateError("تاریخ شمسی معتبر نیست.")
    return jalali_to_gregorian(jy, jm, jd)


def format_jalali(value: date, persian_digits: bool = False) -> str:
    jy, jm, jd = to_jalali(value)
    result = f"{jy:04d}/{jm:02d}/{jd:02d}"
    return to_persian_digits(result) if persian_digits else result


def start_of_jalali_month(value: date) -> date:
    jy, jm, _ = to_jalali(value)
    return jalali_to_gregorian(jy, jm, 1)


def shift_month(jy: int, jm: int, amount: int) -> tuple[int, int]:
    index = jy * 12 + jm - 1 + amount
    year, month = divmod(index, 12)
    return year, month + 1


def jalali_first_weekday(jy: int, jm: int) -> int:
    """Return the first weekday column, with Saturday as column zero."""
    return (jalali_to_gregorian(jy, jm, 1).weekday() + 2) % 7
