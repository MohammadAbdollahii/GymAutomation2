"""Import a legacy gym.db into the desktop club data model.

The desktop app stores its current data in SQLite, while JSON remains available
for backups and restores. This adapter reads the old SQLite database read-only,
converts only its men section, and preserves current club metadata and women's
branch.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

try:  # Support both `python main.py` and package imports.
    from .migrate_gym_db import MigrationError, read_legacy_branch
except ImportError:  # pragma: no cover - used by the standalone desktop app
    from migrate_gym_db import MigrationError, read_legacy_branch

MAX_DESKTOP_JSON_BYTES = 4_000_000
MAX_SAFE_INTEGER = 2**53 - 1
_CARD_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _card_key(value: Any) -> str:
    return ("" if value is None else str(value)).strip().translate(_CARD_DIGITS).lower()


def _text(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= 500


def _number(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX_SAFE_INTEGER


def _validate_branch(branch: Any, label: str) -> None:
    if not isinstance(branch, dict):
        raise MigrationError(f"ساختار بخش {label} در JSON دسکتاپ معتبر نیست.")
    if type(branch.get("allowGuests")) is not bool or not _number(branch.get("fee")):
        raise MigrationError(f"تنظیمات بخش {label} معتبر نیست.")
    if "debtLimit" in branch and not _number(branch["debtLimit"]):
        raise MigrationError(f"سقف بدهی بخش {label} معتبر نیست.")
    if not isinstance(branch.get("plans"), list) or not branch["plans"]:
        raise MigrationError(f"پلن‌های بخش {label} معتبر نیستند.")
    for group in ("plans", "members", "visits", "entries"):
        if not isinstance(branch.get(group), list):
            raise MigrationError(f"فیلد {group} در بخش {label} معتبر نیست.")
    for group in ("payments", "adjustments", "manualEntries"):
        if group in branch and not isinstance(branch[group], list):
            raise MigrationError(f"فیلد {group} در بخش {label} معتبر نیست.")
    plan_ids: set[int] = set()
    for plan in branch["plans"]:
        if not isinstance(plan, dict) or not _text(plan.get("name")):
            raise MigrationError(f"پلن بخش {label} معتبر نیست.")
        if not all(_number(plan.get(field)) for field in ("id", "days", "price")):
            raise MigrationError(f"اطلاعات عددی پلن بخش {label} معتبر نیست.")
        if plan["id"] in plan_ids:
            raise MigrationError(f"شناسه پلن تکراری در بخش {label}.")
        plan_ids.add(plan["id"])
    card_ids: set[str] = set()
    for member in branch["members"]:
        if not isinstance(member, dict) or not _text(member.get("name")) or not _text(member.get("phone")):
            raise MigrationError(f"عضو بخش {label} معتبر نیست.")
        if type(member.get("isGuest", False)) is not bool:
            raise MigrationError(f"وضعیت مهمان عضو بخش {label} معتبر نیست.")
        if not member.get("isGuest", False):
            card = member.get("cardId", "")
            if card is None:
                card = ""
            if not _text(card) or len(card) > 100:
                raise MigrationError(f"کد کارت عضو بخش {label} معتبر نیست.")
            key = _card_key(card)
            # Older records may predate card codes; the editor requires one for
            # new/edited members, while persistence still rejects duplicates.
            if key:
                if key in card_ids:
                    raise MigrationError(f"کد کارت تکراری در بخش {label}.")
                card_ids.add(key)
        if not _number(member.get("id")) or not _number(member.get("plan")):
            raise MigrationError(f"شناسه یا پلن عضو بخش {label} معتبر نیست.")
        if type(member.get("active")) is not bool:
            raise MigrationError(f"وضعیت عضو بخش {label} معتبر نیست.")
        if not member.get("isGuest", False) and member["plan"] not in plan_ids:
            raise MigrationError(f"پلن عضو بخش {label} معتبر نیست.")
    for visit in branch["visits"]:
        if not isinstance(visit, dict) or not _text(visit.get("name")) or not _number(visit.get("enter")):
            raise MigrationError(f"تردد بخش {label} معتبر نیست.")
        if "exit" not in visit or "member" not in visit:
            raise MigrationError(f"تردد بخش {label} کامل نیست.")
        for field in ("exit", "member"):
            if visit[field] is not None and not _number(visit[field]):
                raise MigrationError(f"مقدار {field} در تردد بخش {label} معتبر نیست.")
    for group in ("entries", "manualEntries"):
        for entry in branch.get(group, []):
            if not isinstance(entry, dict) or not _text(entry.get("label")) or not _number(entry.get("time")):
                raise MigrationError(f"تراکنش بخش {label} معتبر نیست.")
            amount = entry.get("amount")
            if type(amount) is not int or abs(amount) > MAX_SAFE_INTEGER:
                raise MigrationError(f"مبلغ تراکنش بخش {label} معتبر نیست.")


def validate_desktop_club(data: Any) -> None:
    """Mirror the desktop reader's required JSON shape without importing Qt."""
    if not isinstance(data, dict):
        raise MigrationError("فایل باشگاه باید یک شیء JSON باشد.")
    for field in ("name", "phone", "manager", "address"):
        if not _text(data.get(field)):
            raise MigrationError(f"فیلد {field} در اطلاعات باشگاه معتبر نیست.")
    if "managerPhoto" in data and (
        not isinstance(data["managerPhoto"], str) or len(data["managerPhoto"]) > 2_000_000
    ):
        raise MigrationError("عکس مدیر در اطلاعات باشگاه معتبر نیست.")
    for key in ("men", "women"):
        if key not in data:
            raise MigrationError(f"کلید {key} در اطلاعات باشگاه وجود ندارد.")
        _validate_branch(data[key], key)


def _desktop_visits(branch: dict[str, Any], guest_ids: set[int]) -> tuple[list[dict[str, Any]], list[str]]:
    """Pair legacy in/out events into the desktop enter/exit representation."""
    events = sorted(branch["visits"], key=lambda row: (row["at"], row["id"]))
    open_events: dict[Any, dict[str, Any]] = {}
    result: list[dict[str, Any]] = []
    warnings: list[str] = []
    denied = False
    unmatched = False
    closed = False

    def member_value(event: dict[str, Any]) -> int | None:
        member = event["member"]
        return None if member is None or member in guest_ids else member

    def make_visit(start: dict[str, Any], end: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "member": member_value(start),
            "name": start["name"],
            "enter": start["at"],
            "exit": end["at"] if end is not None else None,
        }

    for event in events:
        kind = event["kind"]
        key = event["member"]
        if kind == "denied":
            denied = True
            name = event["name"]
            result.append({
                "member": member_value(event),
                "name": (f"رد شده: {name}")[:500],
                "enter": event["at"],
                "exit": event["at"],
                "legacyKind": "denied",
            })
            continue
        if kind == "in":
            previous = open_events.get(key)
            if previous is not None:
                closed = True
                result.append(make_visit(previous, event))
            open_events[key] = event
            continue
        # The normalizer has already mapped all supported kinds to in/out/denied.
        start = open_events.pop(key, None)
        if start is None:
            unmatched = True
            result.append({
                "member": member_value(event),
                "name": event["name"],
                "enter": event["at"],
                "exit": event["at"],
                "legacyKind": "unmatched-out",
            })
        else:
            result.append(make_visit(start, event))

    for event in open_events.values():
        result.append(make_visit(event))
    if denied:
        warnings.append("ترددهای ردشده به‌صورت رکورد تاریخی با زمان ورود و خروج یکسان نگه داشته شدند.")
    if unmatched:
        warnings.append("برخی خروج‌ها بدون ورود قبلی بودند و به‌صورت رکورد تاریخی نگه داشته شدند.")
    if closed:
        warnings.append("ورودهای پیاپی یک عضو، ورود قبلی را در زمان ورود جدید بسته‌اند.")
    result.sort(key=lambda row: (row["enter"], row["exit"] or 0), reverse=True)
    return result, warnings


def _desktop_branch(branch: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    members: list[dict[str, Any]] = []
    guest_ids: set[int] = set()
    member_names: dict[int, str] = {}
    for member in branch["members"]:
        if member["isGuest"]:
            guest_ids.add(member["id"])
            continue
        # The desktop reader ignores extra fields, so expiry/session/card data
        # remains available in backups without affecting the older UI.
        members.append(copy.deepcopy(member))
        member_names[member["id"]] = member["name"]

    visits, warnings = _desktop_visits(branch, guest_ids)
    entries: list[dict[str, Any]] = []
    for payment in branch["payments"]:
        member_id = payment["member"]
        member_name = member_names.get(member_id)
        if member_name is None and member_id in guest_ids:
            member_name = "مهمان"
        label = f"{member_name} — {payment['plan']}" if member_name else payment["plan"]
        if payment["discount"]:
            label += f" (تخفیف: {payment['discount']})"
        if len(label) > 500:
            label = label[:497] + "..."
        entries.append({"label": label, "amount": payment["amount"], "time": payment["time"]})
    for entry in branch["entries"]:
        entries.append({"label": entry["label"], "amount": entry["amount"], "time": entry["time"]})
    entries.sort(key=lambda row: row["time"], reverse=True)
    manual = copy.deepcopy(branch["entries"])

    # Keep the combined legacy ledger for older backups, plus separate raw
    # payment/manual groups so the new finance screen does not double-count.
    result = {
        "allowGuests": branch["allowGuests"],
        "fee": branch["fee"],
        "guestHours": branch["guestHours"],
        "resetSeconds": branch["resetSeconds"],
        "debtLimit": branch["debtLimit"],
        "autoBackup": branch["autoBackup"],
        "lastBackup": branch["lastBackup"],
        "lastReset": branch["lastReset"],
        "plans": copy.deepcopy(branch["plans"]),
        "members": members,
        "visits": visits,
        "entries": entries,
        "manualEntries": manual,
        "payments": copy.deepcopy(branch["payments"]),
        "adjustments": copy.deepcopy(branch["adjustments"]),
        "legacyPayments": copy.deepcopy(branch["payments"]),
        "legacyAdjustments": copy.deepcopy(branch["adjustments"]),
    }
    return result, warnings


def migrate_desktop(
    database: Path,
    current_club: dict[str, Any],
    *,
    embed_photos: bool = False,
    zone: Any = None,
) -> dict[str, Any]:
    """Return a desktop-compatible club with only its men branch replaced."""
    if not isinstance(current_club, dict):
        raise MigrationError("اطلاعات فعلی باشگاه معتبر نیست.")
    for key in ("manager", "name", "phone", "address", "men", "women"):
        if key not in current_club:
            raise MigrationError(f"اطلاعات فعلی باشگاه کلید {key} را ندارد.")

    branch, warnings, photo_stats = read_legacy_branch(
        Path(database), embed_photos=embed_photos, zone=zone
    )
    men, conversion_warnings = _desktop_branch(branch)
    warnings.extend(conversion_warnings)
    club = copy.deepcopy(current_club)
    club["men"] = men
    validate_desktop_club(club)
    payload = (json.dumps(club, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(payload) > MAX_DESKTOP_JSON_BYTES:
        raise MigrationError("حجم JSON دسکتاپ از ۴ مگابایت بیشتر است؛ خروجی ساخته نشد.")
    return {
        "club": club,
        "members": sum(not member["isGuest"] for member in branch["members"]),
        "guests": sum(member["isGuest"] for member in branch["members"]),
        "visits": len(branch["visits"]),
        "desktopVisits": len(men["visits"]),
        "payments": len(branch["payments"]),
        "adjustments": len(branch["adjustments"]),
        "photos": photo_stats,
        "warnings": warnings,
    }
