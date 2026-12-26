#!/usr/bin/env python3
"""Migrate a legacy per-section GymManager SQLite database (men only) to Padra JSON.

The SQLite file is opened read-only; the legacy application's _init_db is never
called.  A current Padra backup can be supplied to preserve club details and the
women's section.  Without one, a clearly marked men-only fragment is written;
that fragment is not a complete backup and must not be imported as one.

Only the Python standard library is required.  Passwords, PINs, recovery keys,
and their salts/hashes are never copied from the legacy settings table.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import math
import mimetypes
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

MAX_JSON_BYTES = 4_000_000
MAX_PHOTO_DATA_URL = 2_000_000
MAX_SAFE_INTEGER = 9_007_199_254_740_991
VISIT_KIND_ALIASES = {
    "in": "in",
    "entry": "in",
    "enter": "in",
    "checkin": "in",
    "check_in": "in",
    "out": "out",
    "exit": "out",
    "leave": "out",
    "checkout": "out",
    "check_out": "out",
    "denied": "denied",
    "deny": "denied",
    "refused": "denied",
}
ADJUSTMENT_FIELD_ALIASES = {
    "sessions": "sessions",
    "sessions_left": "sessions",
    "days": "days",
    "debt": "debt",
}
SENSITIVE_SETTING_MARKERS = ("login", "password", "pin", "recovery", "salt", "hash", "secret", "token")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


class MigrationError(Exception):
    """A safe, user-readable migration error."""


def _digits(value: Any) -> str:
    return str(value).translate(DIGITS)


def _get(row: dict[str, Any], *names: str, default: Any = None) -> Any:
    """Read a column while tolerating camelCase/snake_case SQLite headers."""
    for name in names:
        if name in row:
            return row[name]
    lowered = {str(key).lower(): value for key, value in row.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return default


def _text(value: Any, label: str, fallback: str = "", max_length: int = 500) -> str:
    if value is None:
        value = fallback
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8")
        except UnicodeDecodeError as error:
            raise MigrationError(f"متن {label} با UTF-8 خوانا نیست.") from error
    elif not isinstance(value, str):
        value = str(value)
    if len(value) > max_length:
        raise MigrationError(f"{label} از حد مجاز طولانی‌تر است.")
    return value


def _integer(value: Any, label: str, *, minimum: int | None = 0) -> int:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise MigrationError(f"مقدار عددی {label} خالی است.")
    try:
        if isinstance(value, bool):
            result = int(value)
        elif isinstance(value, int):
            result = value
        elif isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                raise ValueError
            result = int(value)
        else:
            raw = _digits(value).strip()
            if not re.fullmatch(r"[+-]?\d+", raw):
                raise ValueError
            result = int(raw)
    except (TypeError, ValueError, OverflowError) as error:
        raise MigrationError(f"مقدار عددی {label} معتبر نیست.") from error
    if result > MAX_SAFE_INTEGER or result < -MAX_SAFE_INTEGER:
        raise MigrationError(f"مقدار عددی {label} خارج از محدوده مجاز است.")
    if minimum is not None and result < minimum:
        raise MigrationError(f"مقدار عددی {label} خارج از محدوده مجاز است.")
    return result


def _boolean(value: Any, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = _digits(value).strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    raise MigrationError(f"مقدار بولین {label} معتبر نیست.")


def _epoch_ms(value: float, label: str) -> int:
    if not math.isfinite(value):
        raise MigrationError(f"تاریخ {label} معتبر نیست.")
    result = int(round(value))
    if result < 0 or result > MAX_SAFE_INTEGER:
        raise MigrationError(f"تاریخ {label} خارج از محدوده مجاز است.")
    return result


def _datetime_ms(value: datetime, label: str, zone: tzinfo | None) -> int:
    if value.tzinfo is None and zone is not None:
        value = value.replace(tzinfo=zone)
    try:
        return _epoch_ms(value.timestamp() * 1000, label)
    except (OverflowError, OSError, ValueError) as error:
        raise MigrationError(f"تاریخ {label} خارج از محدوده است.") from error


def _timestamp(
    value: Any,
    label: str,
    *,
    missing: int | None = None,
    zone: tzinfo | None = None,
) -> int:
    """Convert legacy local ISO/Unix timestamps to JavaScript epoch milliseconds."""
    if value is None or (isinstance(value, str) and not value.strip()):
        if missing is not None:
            return missing
        raise MigrationError(f"تاریخ {label} خالی است.")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numeric = float(value)
    else:
        raw = _digits(value).strip()
        if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", raw):
            numeric = float(raw)
        else:
            # Python 3.10 does not accept a trailing Z in fromisoformat.
            normalized = raw.replace(" ", "T", 1)
            if normalized.endswith(("Z", "z")):
                normalized = normalized[:-1] + "+00:00"
            try:
                parsed = datetime.fromisoformat(normalized)
            except ValueError as error:
                raise MigrationError(f"تاریخ {label} معتبر نیست.") from error
            return _datetime_ms(parsed, label, zone)

    if not math.isfinite(numeric):
        raise MigrationError(f"تاریخ عددی {label} معتبر نیست.")
    # Accept Unix seconds, milliseconds, and microseconds.  Legacy files mainly
    # use ISO strings, but numeric values occur in some exports.
    magnitude = abs(numeric)
    if magnitude >= 1_000_000_000_000_000:  # microseconds
        epoch_ms = numeric / 1000
    elif magnitude >= 100_000_000_000:  # milliseconds
        epoch_ms = numeric
    elif magnitude >= 100_000_000:  # seconds
        epoch_ms = numeric * 1000
    else:
        raise MigrationError(f"تاریخ عددی {label} معتبر نیست.")
    return _epoch_ms(epoch_ms, label)


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]).lower() for row in conn.execute(f"PRAGMA table_info({table})")}


def _rows(conn: sqlite3.Connection, table: str, *, required: bool = True) -> list[dict[str, Any]]:
    columns = _columns(conn, table)
    if not columns:
        if required:
            raise MigrationError(f"جدول {table} در پایگاه داده قدیمی پیدا نشد.")
        return []
    order = " ORDER BY id" if "id" in columns else ""
    return [dict(row) for row in conn.execute(f"SELECT * FROM {table}{order}")]


def _normal_card(value: str) -> str:
    return _digits(value).strip().lower()


def _image_mime(payload: bytes, name: str = "") -> str:
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    return mimetypes.guess_type(name)[0] or ""


def _photo_data(
    value: Any,
    database: Path,
    photos_dir: Path,
    *,
    embed: bool,
    stats: dict[str, int],
) -> str | None:
    """Return a data URL only for self-contained, reasonably small images."""
    if value is None:
        return None
    if isinstance(value, bytes):
        if not embed:
            stats["skipped"] += 1
            return None
        mime = _image_mime(value)
        if not mime.startswith("image/"):
            stats["skipped"] += 1
            return None
        encoded = base64.b64encode(value).decode("ascii")
        data_url = f"data:{mime};base64,{encoded}"
        if len(data_url) > MAX_PHOTO_DATA_URL:
            stats["skipped"] += 1
            return None
        stats["embedded"] += 1
        return data_url

    raw = _text(value, "مسیر عکس", max_length=4000).strip()
    if not raw:
        return None
    if raw.lower().startswith("data:"):
        # An already embedded image does not depend on the old computer's paths.
        header, separator, payload = raw.partition(",")
        mime = header[5:].split(";", 1)[0].lower()
        if separator and mime.startswith("image/") and ";base64" in header.lower() and len(raw) <= MAX_PHOTO_DATA_URL:
            stats["embedded"] += 1
            return raw
        stats["skipped"] += 1
        return None
    if not embed:
        stats["skipped"] += 1
        return None

    # Legacy values are commonly just a filename, a relative path, or an
    # absolute Windows path.  On Windows Path handles the latter directly.
    raw_path = Path(raw)
    candidates = [raw_path] if raw_path.is_absolute() else [
        database.parent / raw_path,
        database.parent / "photos" / raw_path,
        photos_dir / raw_path,
        # The supplied schema uses photos-<section>/; only the men branch is
        # migrated, so photos-men is safe to search here.
        database.parent / "photos-men" / raw_path,
    ]
    source = next((candidate for candidate in candidates if candidate.is_file()), None)
    if source is None:
        stats["missing"] += 1
        return None
    try:
        payload = source.read_bytes()
    except OSError:
        stats["missing"] += 1
        return None
    mime = _image_mime(payload, source.name)
    if not mime.startswith("image/"):
        stats["skipped"] += 1
        return None
    encoded = base64.b64encode(payload).decode("ascii")
    data_url = f"data:{mime};base64,{encoded}"
    if len(data_url) > MAX_PHOTO_DATA_URL:
        stats["skipped"] += 1
        return None
    stats["embedded"] += 1
    return data_url


def _setting(settings: dict[str, Any], keys: tuple[str, ...], default: Any) -> Any:
    for key in keys:
        if key.lower() in settings:
            return settings[key.lower()]
    return default


def _setting_int(settings: dict[str, Any], keys: tuple[str, ...], default: int, label: str) -> int:
    value = _setting(settings, keys, default)
    return _integer(value, label)


def _setting_bool(settings: dict[str, Any], keys: tuple[str, ...], default: bool, label: str) -> bool:
    value = _setting(settings, keys, default)
    return _boolean(value, label)


def _read_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    settings: dict[str, Any] = {}
    for row in _rows(conn, "settings", required=False):
        key = _text(_get(row, "key", "name"), "کلید تنظیمات", max_length=100).strip()
        normalized = _digits(key).lower()
        if not normalized:
            continue
        # Do not even retain credential values in the migration's settings map.
        if any(marker in normalized for marker in SENSITIVE_SETTING_MARKERS):
            continue
        settings[normalized] = _get(row, "value")
    return settings


def _migrate_branch(
    conn: sqlite3.Connection,
    database: Path,
    photos_dir: Path,
    *,
    embed_photos: bool,
    zone: tzinfo | None,
) -> tuple[dict[str, Any], list[str], dict[str, int]]:
    warnings: list[str] = []
    photo_stats = {"embedded": 0, "missing": 0, "skipped": 0}
    settings = _read_settings(conn)

    # The schema can store one database per section.  Never accidentally turn
    # a women database into the men branch; older gym.db files may omit it.
    section = _text(settings.get("section"), "بخش پایگاه داده", fallback="").strip().lower()
    section = section.replace("-", "_")
    if section in {"women", "woman", "female", "gym_women", "زنان", "زن"}:
        raise MigrationError("این فایل مربوط به بخش بانوان است؛ فقط فایل بخش مردان را انتخاب کنید.")
    if section and section not in {"men", "male", "gym_men", "مردان", "مرد"}:
        raise MigrationError("بخش پایگاه داده قدیمی مشخص نیست؛ فقط فایل بخش مردان را انتخاب کنید.")

    plans: list[dict[str, Any]] = []
    plan_by_name: dict[str, int] = {}
    plan_by_id: dict[int, dict[str, Any]] = {}
    for row in _rows(conn, "plans"):
        plan_id = _integer(_get(row, "id"), "شناسه پلن", minimum=1)
        if plan_id in plan_by_id:
            raise MigrationError("شناسه پلن تکراری است.")
        name = _text(_get(row, "name"), "نام پلن").strip()
        if not name:
            raise MigrationError("نام پلن خالی است.")
        if name in plan_by_name:
            raise MigrationError("نام پلن تکراری است؛ نقشه عضویت‌ها مبهم خواهد شد.")
        plan = {
            "id": plan_id,
            "name": name,
            "days": _integer(_get(row, "days", default=30), "روز پلن"),
            "sessions": _integer(_get(row, "sessions", default=0), "جلسات پلن"),
            "price": _integer(_get(row, "price", default=0), "قیمت پلن"),
            "active": _boolean(_get(row, "active", default=1), "وضعیت پلن"),
        }
        plans.append(plan)
        plan_by_id[plan_id] = plan
        plan_by_name[name] = plan_id

    if not plans:
        plan = {"id": 1, "name": "ماهانه", "days": 30, "sessions": 16, "price": 0, "active": True}
        plans.append(plan)
        plan_by_id[1] = plan
        plan_by_name[plan["name"]] = 1
        warnings.append("چون پلنی در فایل نبود، یک پلن پیش‌فرض ساخته شد.")
    next_plan_id = max(plan_by_id) + 1
    unknown_plans = 0

    def plan_for_member(raw_plan: Any) -> int:
        nonlocal next_plan_id, unknown_plans
        name = _text(raw_plan, "نام پلن عضو", fallback="").strip()
        if name in plan_by_name:
            return plan_by_name[name]
        if _digits(name).isdigit() and int(_digits(name)) in plan_by_id:
            return int(_digits(name))
        # Preserve an unknown plan name rather than silently assigning a
        # different membership to the member.
        new_name = name or "بدون پلن"
        if new_name in plan_by_name:
            return plan_by_name[new_name]
        while next_plan_id in plan_by_id:
            next_plan_id += 1
        if next_plan_id > MAX_SAFE_INTEGER:
            raise MigrationError("تعداد پلن‌ها از حد مجاز بیشتر است.")
        plan_id = next_plan_id
        next_plan_id += 1
        plan = {
            "id": plan_id,
            "name": new_name,
            "days": 30 if name else 0,
            "sessions": 0,
            "price": 0,
            "active": True,
        }
        plans.append(plan)
        plan_by_id[plan_id] = plan
        plan_by_name[new_name] = plan_id
        unknown_plans += 1
        return plan_id

    member_rows = _rows(conn, "members")
    raw_cards: dict[int, str] = {}
    member_ids: set[int] = set()
    reserved_cards: set[str] = set()
    for row in member_rows:
        member_id = _integer(_get(row, "id"), "شناسه عضو", minimum=1)
        if member_id in member_ids:
            raise MigrationError("شناسه عضو تکراری است.")
        member_ids.add(member_id)
        card = _text(_get(row, "card_id", "cardId", "card"), "شماره کارت", fallback="", max_length=100).strip()
        raw_cards[member_id] = card
        if card and not _boolean(_get(row, "is_guest", "isGuest", default=0), "وضعیت مهمان"):
            reserved_cards.add(_normal_card(card))

    members: list[dict[str, Any]] = []
    member_by_id: dict[int, dict[str, Any]] = {}
    used_cards: set[str] = set()
    replaced_cards = 0
    now = datetime.now(zone) if zone is not None else datetime.now()
    yesterday = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    fallback_expiry = _datetime_ms(yesterday, "انقضای پیش‌فرض", zone)
    now_ms = _datetime_ms(now, "زمان فعلی", zone)

    for row in member_rows:
        member_id = _integer(_get(row, "id"), "شناسه عضو", minimum=1)
        is_guest = _boolean(_get(row, "is_guest", "isGuest", default=0), "وضعیت مهمان")
        name = _text(_get(row, "name"), "نام عضو").strip()
        if not name:
            raise MigrationError("نام عضو خالی است.")
        raw_card = raw_cards[member_id]
        if is_guest:
            card_id = ""
        else:
            card_id = raw_card
            card_key = _normal_card(card_id)
            if not card_id or (card_key in used_cards):
                # Missing/duplicate cards need a usable unique value for the new
                # scanner.  The warning makes this transformation visible.
                replaced_cards += 1
                base = 1000 + member_id
                offset = 0
                card_id = str(base)
                while _normal_card(card_id) in used_cards or _normal_card(card_id) in reserved_cards:
                    offset += 1
                    card_id = str(base + offset)
            used_cards.add(_normal_card(card_id))
        plan_id = 0 if is_guest else plan_for_member(_get(row, "plan"))
        default_sessions = 0 if is_guest else plan_by_id[plan_id]["sessions"]
        raw_sessions = _get(row, "sessions_left", "sessionsLeft")
        sessions_left = default_sessions if raw_sessions is None or raw_sessions == "" else _integer(
            raw_sessions, "جلسات باقی‌مانده عضو"
        )
        member = {
            "id": member_id,
            "name": name,
            "phone": _text(_get(row, "phone"), "شماره تماس عضو", fallback="", max_length=100).strip(),
            "cardId": card_id,
            "plan": plan_id,
            "active": _boolean(_get(row, "active", default=1), "وضعیت عضو"),
            "expires": _timestamp(
                _get(row, "expires"),
                f"انقضای عضو {member_id}",
                missing=now_ms if is_guest else fallback_expiry,
                zone=zone,
            ),
            "sessionsLeft": sessions_left,
            "debt": _integer(_get(row, "debt", default=0), "بدهی عضو"),
            "isGuest": is_guest,
        }
        photo = _photo_data(
            _get(row, "photo", "image"), database, photos_dir, embed=embed_photos, stats=photo_stats
        )
        if photo:
            member["photo"] = photo
        members.append(member)
        member_by_id[member_id] = member

    if replaced_cards:
        warnings.append(f"{replaced_cards} کارت خالی یا تکراری برای سازگاری با اسکنر بازسازی شد.")
    if unknown_plans:
        warnings.append(f"{unknown_plans} پلن نامشخص برای حفظ اطلاعات اعضا ساخته شد.")

    def ensure_guest(name: str) -> dict[str, Any]:
        for member in members:
            if member["isGuest"] and member["name"] == name:
                return member
        member_id = max(member_by_id, default=0) + 1
        if member_id > MAX_SAFE_INTEGER:
            raise MigrationError("شناسه مهمان خارج از محدوده مجاز است.")
        guest = {
            "id": member_id,
            "name": name or "مهمان",
            "phone": "",
            "cardId": "",
            "plan": 0,
            "active": True,
            "expires": now_ms,
            "sessionsLeft": 0,
            "debt": 0,
            "isGuest": True,
        }
        members.append(guest)
        member_by_id[member_id] = guest
        return guest

    visits: list[dict[str, Any]] = []
    visit_ids: set[int] = set()
    created_guests = 0
    for row in _rows(conn, "visits", required=False):
        visit_id = _integer(_get(row, "id"), "شناسه تردد", minimum=1)
        if visit_id in visit_ids:
            raise MigrationError("شناسه تردد تکراری است.")
        raw_member = _get(row, "member_id", "memberId", "member")
        member_id = None if raw_member is None or raw_member == "" else _integer(
            raw_member, "عضو تردد", minimum=1
        )
        member = member_by_id.get(member_id) if member_id is not None else None
        if member_id is not None and member is None:
            raise MigrationError(f"تردد {visit_id} به عضوی ناموجود اشاره دارد.")
        raw_kind = _text(_get(row, "kind", "type"), "نوع تردد").strip().lower()
        kind = VISIT_KIND_ALIASES.get(raw_kind)
        if kind is None:
            raise MigrationError(f"نوع تردد {raw_kind!r} پشتیبانی نمی‌شود.")
        row_name = _text(_get(row, "name", "member_name"), "نام در تردد", fallback="").strip()
        if member is None and kind != "denied":
            before = len(members)
            member = ensure_guest(row_name or "مهمان")
            member_id = member["id"]
            created_guests += len(members) - before
        at = _timestamp(_get(row, "at", "time", "timestamp"), f"زمان تردد {visit_id}", zone=zone)
        if member is not None:
            visit = {
                "id": visit_id,
                "member": member["id"],
                "name": member["name"],
                "kind": kind,
                "at": at,
                "guest": member["isGuest"],
            }
            if member["cardId"]:
                visit["cardId"] = member["cardId"]
        else:
            card_id = _text(
                _get(row, "card_id", "cardId", "card", "code"), "کارت در تردد", fallback="", max_length=100
            ).strip()
            visit = {
                "id": visit_id,
                "member": None,
                "name": row_name or "کارت ناشناس",
                "kind": kind,
                "at": at,
                "guest": False,
            }
            if card_id:
                visit["cardId"] = card_id
        visits.append(visit)
        visit_ids.add(visit_id)
    if created_guests:
        warnings.append(f"{created_guests} مهمان برای ترددهای بدون عضو ساخته شد.")

    payments: list[dict[str, Any]] = []
    payment_ids: set[int] = set()
    for row in _rows(conn, "payments", required=False):
        payment_id = _integer(_get(row, "id"), "شناسه پرداخت", minimum=1)
        if payment_id in payment_ids:
            raise MigrationError("شناسه پرداخت تکراری است.")
        raw_member = _get(row, "member_id", "memberId", "member")
        member_id = None if raw_member is None or raw_member == "" else _integer(
            raw_member, "عضو پرداخت", minimum=1
        )
        if member_id is not None and member_id not in member_by_id:
            raise MigrationError(f"پرداخت {payment_id} به عضوی ناموجود اشاره دارد.")
        raw_plan = _get(row, "plan")
        plan_text = _text(raw_plan, "پلن پرداخت", fallback="پرداخت بدهی", max_length=150).strip()
        if plan_text.isdigit() and int(plan_text) in plan_by_id:
            plan_text = plan_by_id[int(plan_text)]["name"]
        payments.append({
            "id": payment_id,
            "member": member_id,
            "plan": plan_text or "پرداخت بدهی",
            "amount": _integer(_get(row, "amount"), "مبلغ پرداخت"),
            "discount": _integer(_get(row, "discount", default=0), "تخفیف پرداخت"),
            "time": _timestamp(_get(row, "at", "time", "timestamp"), f"زمان پرداخت {payment_id}", zone=zone),
        })
        payment_ids.add(payment_id)

    adjustments: list[dict[str, Any]] = []
    adjustment_ids: set[int] = set()
    for row in _rows(conn, "adjustments", required=False):
        adjustment_id = _integer(_get(row, "id"), "شناسه اصلاح", minimum=1)
        if adjustment_id in adjustment_ids:
            raise MigrationError("شناسه اصلاح تکراری است.")
        member_id = _integer(_get(row, "member_id", "memberId", "member"), "عضو اصلاح", minimum=1)
        if member_id not in member_by_id:
            raise MigrationError(f"اصلاح {adjustment_id} به عضوی ناموجود اشاره دارد.")
        raw_field = _text(_get(row, "field"), "نوع اصلاح").strip().lower()
        field = ADJUSTMENT_FIELD_ALIASES.get(raw_field)
        if field is None:
            raise MigrationError(f"نوع اصلاح {raw_field!r} پشتیبانی نمی‌شود.")
        adjustments.append({
            "id": adjustment_id,
            "member": member_id,
            "field": field,
            "oldValue": _integer(_get(row, "old", "oldValue"), "مقدار قبلی اصلاح", minimum=None),
            "newValue": _integer(_get(row, "new", "newValue"), "مقدار جدید اصلاح", minimum=None),
            "time": _timestamp(
                _get(row, "at", "time", "timestamp"), f"زمان اصلاح {adjustment_id}", zone=zone
            ),
        })
        adjustment_ids.add(adjustment_id)

    # Some exports have a separate entries table even though the original
    # schema does not.  Preserve it when present; otherwise leave it empty.
    entries: list[dict[str, Any]] = []
    entry_ids: set[int] = set()
    for row in _rows(conn, "entries", required=False):
        entry_id = _integer(_get(row, "id"), "شناسه تراکنش", minimum=1)
        if entry_id in entry_ids:
            raise MigrationError("شناسه تراکنش تکراری است.")
        entries.append({
            "id": entry_id,
            "label": _text(_get(row, "label", "description", "name"), "شرح تراکنش", fallback="تراکنش").strip()
            or "تراکنش",
            "amount": _integer(_get(row, "amount"), "مبلغ تراکنش", minimum=None),
            "time": _timestamp(_get(row, "at", "time", "timestamp"), f"زمان تراکنش {entry_id}", zone=zone),
        })
        entry_ids.add(entry_id)

    branch = {
        "allowGuests": _setting_bool(
            settings, ("allow_guests", "allowguests", "allowguest", "allow_guest", "guests_allowed"), True, "اجازه مهمان"
        ),
        "fee": _setting_int(settings, ("guest_fee", "guest_price", "fee", "guestfee"), 0, "هزینه مهمان"),
        "guestHours": _setting_int(settings, ("guest_hours", "guesthours"), 2, "ساعت مهمان"),
        "resetSeconds": _setting_int(settings, ("reset_seconds", "resetseconds"), 5, "زمان بازنشانی"),
        "debtLimit": _setting_int(settings, ("debt_limit", "debtlimit"), 2_000_000, "سقف بدهی"),
        "autoBackup": _setting_bool(settings, ("auto_backup", "autobackup"), True, "پشتیبان خودکار"),
        "lastBackup": None,
        "lastReset": None,
        "members": members,
        "plans": plans,
        "visits": visits,
        "entries": entries,
        "payments": payments,
        "adjustments": adjustments,
    }
    for key, output_key in (("last_backup", "lastBackup"), ("last_reset", "lastReset")):
        raw = _setting(settings, (key, output_key), None)
        if raw in (None, ""):
            continue
        try:
            branch[output_key] = _timestamp(raw, key, zone=zone)
        except MigrationError:
            # A malformed bookkeeping timestamp should not discard the actual
            # members and financial records.
            branch[output_key] = None
            warnings.append(f"تنظیم {key} تاریخ معتبر نداشت و نادیده گرفته شد.")

    if photo_stats["skipped"] and not embed_photos:
        warnings.append("عکس‌های مسیرمحور به‌صورت پیش‌فرض منتقل نشدند؛ از --embed-photos برای جاسازی استفاده کنید.")
    if photo_stats["missing"] and embed_photos:
        warnings.append("برخی فایل‌های عکس پیدا نشدند و منتقل نشدند.")
    if photo_stats["skipped"] and embed_photos:
        warnings.append("برخی عکس‌ها به دلیل فرمت نامعتبر یا بزرگ بودن منتقل نشدند.")
    return branch, warnings, photo_stats


def _load_current_backup(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        raise MigrationError("فایل بکاپ فعلی JSON معتبر نیست یا خوانده نشد.") from error
    if not isinstance(data, dict):
        raise MigrationError("بکاپ فعلی باید یک شیء JSON باشد.")
    for key in ("manager", "name", "men", "women"):
        if key not in data:
            raise MigrationError(f"بکاپ فعلی کلید {key} را ندارد؛ ابتدا از برنامه جدید بکاپ بگیرید.")
    if not isinstance(data["men"], dict) or not isinstance(data["women"], dict):
        raise MigrationError("ساختار بخش‌های بکاپ فعلی معتبر نیست.")
    return data


def _full_club(current: dict[str, Any], branch: dict[str, Any]) -> dict[str, Any]:
    # Construct a fresh top-level object rather than copying unknown or
    # credential fields from either database.
    club = {
        "manager": copy.deepcopy(current["manager"]),
        "name": copy.deepcopy(current["name"]),
        "phone": copy.deepcopy(current.get("phone", "")),
        "address": copy.deepcopy(current.get("address", "")),
    }
    if "logo" in current:
        club["logo"] = copy.deepcopy(current["logo"])
    if "managerPhoto" in current:
        club["managerPhoto"] = copy.deepcopy(current["managerPhoto"])
    club["men"] = branch
    # Deep copy is intentional: women must remain byte-for-byte equivalent as
    # JSON data, and no men migration code is allowed to mutate that object.
    club["women"] = copy.deepcopy(current["women"])
    return club


def _fragment(branch: dict[str, Any], database: Path) -> dict[str, Any]:
    return {
        "padraMigration": {
            "format": "men-only-fragment",
            "section": "men",
            "source": database.name,
            "warning": "این فایل کامل نیست و برای بازیابی مستقیم مناسب نیست. ابتدا از برنامه جدید بکاپ کامل بگیرید و دوباره اجرا کنید.",
        },
        "men": branch,
    }


def _write_json(data: dict[str, Any], output: Path, *, pretty: bool = False) -> int:
    try:
        text = json.dumps(
            data,
            ensure_ascii=False,
            indent=2 if pretty else None,
            separators=None if pretty else (",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as error:
        raise MigrationError("ساخت JSON خروجی ممکن نبود.") from error
    payload = (text + "\n").encode("utf-8")
    if len(payload) > MAX_JSON_BYTES:
        raise MigrationError(
            "حجم JSON از حد ۴,۰۰۰,۰۰۰ بایت بازیابی برنامه بیشتر است. "
            "بدون --embed-photos و بدون --pretty دوباره اجرا کنید؛ اگر همچنان بزرگ است، خروجی قابل بازیابی ساخته نشد."
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=output.parent, prefix=output.name + ".", suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
        temporary.replace(output)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return len(payload)


def _parse_zone(value: str | None) -> tzinfo | None:
    if not value or value.lower() == "local":
        return None
    if value.upper() in {"UTC", "Z"}:
        return timezone.utc
    match = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", value)
    if match:
        hours, minutes = int(match.group(2)), int(match.group(3))
        if hours > 23 or minutes > 59:
            raise MigrationError("افست منطقه زمانی معتبر نیست.")
        offset = timedelta(hours=hours, minutes=minutes)
        if match.group(1) == "-":
            offset = -offset
        return timezone(offset)
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(value)
    except Exception as error:
        raise MigrationError(
            f"منطقه زمانی {value!r} در دسترس نیست؛ از --timezone +03:30 یا منطقه زمانی ویندوز استفاده کنید."
        ) from error


def read_legacy_branch(
    database: Path,
    *,
    embed_photos: bool = False,
    zone: tzinfo | None = None,
) -> tuple[dict[str, Any], list[str], dict[str, int]]:
    """Read and normalize the men section without modifying the SQLite file."""
    database = Path(database).resolve()
    if not database.is_file():
        raise MigrationError("فایل دیتابیس قدیمی پیدا نشد.")
    try:
        conn = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            return _migrate_branch(
                conn, database, database.parent / "photos", embed_photos=embed_photos, zone=zone
            )
        finally:
            conn.close()
    except sqlite3.Error as error:
        raise MigrationError("خواندن پایگاه داده SQLite ممکن نبود.") from error


def migrate(
    database: Path,
    current_backup: Path | None,
    output: Path,
    *,
    embed_photos: bool = False,
    zone: tzinfo | None = None,
    pretty: bool = False,
) -> dict[str, Any]:
    database = database.resolve()
    current_backup = current_backup.resolve() if current_backup is not None else None
    output = output.resolve()
    if not database.is_file():
        raise MigrationError("فایل دیتابیس قدیمی پیدا نشد.")
    if output == database or (current_backup is not None and output == current_backup):
        raise MigrationError("فایل خروجی نمی‌تواند جایگزین gym.db یا بکاپ فعلی شود.")

    current = _load_current_backup(current_backup) if current_backup is not None else None
    branch, warnings, photo_stats = read_legacy_branch(
        database, embed_photos=embed_photos, zone=zone
    )

    if current is None:
        data = _fragment(branch, database)
        warnings.insert(0, "بدون بکاپ فعلی، فقط قطعه مردان ساخته شد؛ این فایل را به‌عنوان بکاپ کامل بازیابی نکنید.")
        full_backup = False
    else:
        data = _full_club(current, branch)
        full_backup = True
    size = _write_json(data, output, pretty=pretty)
    return {
        "output": str(output),
        "size": size,
        "full_backup": full_backup,
        "members": sum(not member["isGuest"] for member in branch["members"]),
        "guests": sum(member["isGuest"] for member in branch["members"]),
        "plans": len(branch["plans"]),
        "visits": len(branch["visits"]),
        "payments": len(branch["payments"]),
        "adjustments": len(branch["adjustments"]),
        "photos": photo_stats,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="انتقال gym.db قدیمی به بکاپ JSON برنامه Padra (فقط مردان)")
    parser.add_argument("database", type=Path, help="مسیر فایل gym.db قدیمی")
    parser.add_argument(
        "--current-backup",
        type=Path,
        help="بکاپ JSON کامل فعلی (برای حفظ بخش بانوان و اطلاعات باشگاه)",
    )
    parser.add_argument("--output", type=Path, help="نام فایل JSON خروجی")
    parser.add_argument("--embed-photos", action="store_true", help="جاسازی عکس‌های کوچک کنار gym.db، photos یا photos-men")
    parser.add_argument(
        "--timezone",
        help="منطقه زمانی زمان‌های قدیمی، مثل Asia/Tehran یا +03:30؛ پیش‌فرض منطقه زمانی ویندوز",
    )
    parser.add_argument("--pretty", action="store_true", help="JSON خواناتر با فاصله؛ حجم خروجی را افزایش می‌دهد")
    args = parser.parse_args(argv)
    if args.output:
        output = args.output
    elif args.current_backup:
        output = args.database.parent / "Padra-merged.json"
    else:
        output = args.database.parent / "Padra-men-fragment.json"
    try:
        result = migrate(
            args.database,
            args.current_backup,
            output,
            embed_photos=args.embed_photos,
            zone=_parse_zone(args.timezone),
            pretty=args.pretty,
        )
    except (MigrationError, OSError) as error:
        print(f"خطا: {error}", file=sys.stderr)
        return 1
    print(f"فایل JSON ساخته شد: {result['output']} ({result['size']:,} بایت)")
    print(
        "آمار: "
        f"اعضا={result['members']}، مهمان={result['guests']}، پلن={result['plans']}، "
        f"تردد={result['visits']}، پرداخت={result['payments']}، اصلاح={result['adjustments']}"
    )
    if not result["full_backup"]:
        print("هشدار مهم: این فایل فقط قطعه مردان است و برای بازیابی کامل قابل استفاده نیست.", file=sys.stderr)
    for warning in result["warnings"]:
        print(f"هشدار: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
