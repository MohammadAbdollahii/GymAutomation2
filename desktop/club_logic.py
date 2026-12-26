"""Pure club operations shared by the desktop UI and its tests.

The desktop preview stores visits as enter/exit pairs rather than the web
app's separate in/out events.  These helpers adapt that representation while
keeping the same member, renewal, report and finance rules.
"""

from __future__ import annotations

import copy
import math
import time
from datetime import date, datetime
from typing import Any

try:  # Support standalone execution and package imports.
    from .jalali import JALALI_MONTHS, month_length, shift_month, to_jalali
except ImportError:  # pragma: no cover - standalone desktop application
    from jalali import JALALI_MONTHS, month_length, shift_month, to_jalali

DAY_MS = 86_400_000
MAX_SAFE_INTEGER = 2**53 - 1
DEFAULT_DEBT_LIMIT = 2_000_000


def start_of_day(timestamp: int) -> int:
    value = datetime.fromtimestamp(timestamp / 1000)
    return int(datetime.combine(value.date(), datetime.min.time()).timestamp() * 1000)


def local_date(timestamp: int) -> date:
    return datetime.fromtimestamp(timestamp / 1000).date()


def next_id(rows: list[dict[str, Any]]) -> int:
    ids = [row.get("id", 0) for row in rows if isinstance(row.get("id", 0), int)]
    return max(ids, default=0) + 1


def normalize_card_id(value: Any) -> str:
    """Normalize Latin/Persian digits and letter case for member card codes."""
    text = ("" if value is None else str(value)).strip()
    return text.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).lower()


def normalize_member(member: dict[str, Any], branch: dict[str, Any], now: int) -> dict[str, Any]:
    """Return a member with defaults for older JSON/desktop records."""
    result = copy.deepcopy(member)
    plan = next((row for row in branch.get("plans", []) if row.get("id") == result.get("plan")), {})
    result.setdefault("phone", "")
    result.setdefault("cardId", "")
    result.setdefault("active", True)
    result.setdefault("isGuest", False)
    result.setdefault("debt", 0)
    result.setdefault("sessionsLeft", 0 if result["isGuest"] else plan.get("sessions", 0))
    if result.get("expires") in (None, ""):
        days = 0 if result["isGuest"] else plan.get("days", 30)
        result["expires"] = start_of_day(now) + int(days) * DAY_MS
    return result


def status_of(member: dict[str, Any], now: int) -> str:
    if not member.get("active", True):
        return "inactive"
    expires = member.get("expires")
    if expires is not None and start_of_day(expires) < start_of_day(now):
        return "expired"
    if member.get("sessionsLeft", 0) <= 0:
        return "nosessions"
    if member.get("debt", 0) > 0:
        return "debt"
    return "active"


def days_left(member: dict[str, Any], now: int) -> int:
    expires = member.get("expires")
    if expires is None:
        return 0
    # JavaScript Math.round semantics, including negative half days.
    return math.floor((start_of_day(expires) - start_of_day(now)) / DAY_MS + 0.5)


def entered_today(branch: dict[str, Any], member_id: int, now: int) -> bool:
    today = start_of_day(now)
    return any(
        row.get("member") == member_id
        and row.get("kind", "in") == "in"
        and start_of_day(row.get("enter", 0)) == today
        for row in branch.get("visits", [])
    )


def entry_denial_reason(member: dict[str, Any], branch: dict[str, Any], now: int) -> str | None:
    if not member.get("active", True):
        return "کارت غیرفعال شده است"
    if start_of_day(member.get("expires", 0)) < start_of_day(now):
        return "عضویت منقضی شده است"
    if member.get("sessionsLeft", 0) <= 0:
        return "جلسه‌های پلن تمام شده است"
    if member.get("debt", 0) > branch.get("debtLimit", DEFAULT_DEBT_LIMIT):
        return "بدهی بیشتر از سقف مجاز است"
    return None


def _scan_result(state: str, message: str, member=None, visit=None) -> dict[str, Any]:
    return {"state": state, "message": message, "member": member, "visit": visit}


def enter_member(
    branch: dict[str, Any], member_id: int, now: int | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Check in/out a regular member using the desktop enter/exit visit pairs."""
    now = int(time.time() * 1000) if now is None else now
    updated = copy.deepcopy(branch)
    member = next(
        (row for row in updated.get("members", []) if row.get("id") == member_id and not row.get("isGuest", False)),
        None,
    )
    if member is None:
        return updated, _scan_result("denied", "کارت ثبت نشده است")
    open_visit = next(
        (
            row for row in updated.get("visits", [])
            if row.get("member") == member_id and row.get("exit") is None and row.get("kind", "in") == "in"
        ),
        None,
    )
    if open_visit is not None:
        open_visit["exit"] = now
        return updated, _scan_result("out", "خروج ثبت شد", member, open_visit)
    member = normalize_member(member, updated, now)
    reason = entry_denial_reason(member, updated, now)
    if reason:
        visit = {
            "id": next_id(updated["visits"]), "member": member_id, "name": member.get("name", ""),
            "enter": now, "exit": now, "kind": "denied", "cardId": member.get("cardId", ""),
        }
        updated.setdefault("visits", []).insert(0, visit)
        return updated, _scan_result("denied", reason, member, visit)
    # Every accepted entry consumes one session; checkout never consumes another.
    member["sessionsLeft"] = max(0, int(member.get("sessionsLeft", 0)) - 1)
    visit = {
        "id": next_id(updated["visits"]), "member": member_id, "name": member.get("name", ""),
        "enter": now, "exit": None, "cardId": member.get("cardId", ""),
    }
    updated["members"] = [member if row.get("id") == member_id else row for row in updated["members"]]
    updated.setdefault("visits", []).insert(0, visit)
    return updated, _scan_result("ok", "ورود مجاز است", member, visit)


def scan_card(
    branch: dict[str, Any], code: str, now: int | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve a normalized card code and apply the member entry rules."""
    now = int(time.time() * 1000) if now is None else now
    normalized = normalize_card_id(code)
    member = None
    if normalized:
        member = next(
            (
                row for row in branch.get("members", [])
                if not row.get("isGuest", False)
                and normalize_card_id(row.get("cardId", "")) == normalized
            ),
            None,
        )
    if member is None:
        updated = copy.deepcopy(branch)
        visit = {
            "id": next_id(updated["visits"]), "member": None, "name": "کارت ناشناس",
            "enter": now, "exit": now, "kind": "denied", "cardId": normalized,
        }
        updated.setdefault("visits", []).insert(0, visit)
        return updated, _scan_result("denied", "کارت ثبت نشده است", None, visit)
    return enter_member(branch, member["id"], now)


def register_guest(
    branch: dict[str, Any], amount: int, now: int | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Register a nameless guest visit; guests never receive a card code."""
    now = int(time.time() * 1000) if now is None else now
    if not branch.get("allowGuests", False):
        raise ValueError("پذیرش مهمان غیرفعال است")
    if type(amount) is not int or not 0 <= amount <= MAX_SAFE_INTEGER:
        raise ValueError("مبلغ مهمان باید عدد صحیح و غیر منفی باشد")
    updated = copy.deepcopy(branch)
    visit = {
        "id": next_id(updated["visits"]), "member": None, "name": "مهمان",
        "enter": now, "exit": None, "cardId": "",
    }
    updated.setdefault("visits", []).insert(0, visit)
    if amount:
        target = updated.setdefault("manualEntries", []) if "manualEntries" in updated else updated.setdefault("entries", [])
        target.insert(0, {
            "id": next_id(target), "label": "پذیرش مهمان: مهمان", "amount": amount, "time": now,
        })
    return updated, visit


def _ensure_financial_arrays(branch: dict[str, Any]) -> None:
    if not isinstance(branch.get("payments"), list):
        branch["payments"] = copy.deepcopy(branch.get("legacyPayments", []))
    if not isinstance(branch.get("adjustments"), list):
        branch["adjustments"] = copy.deepcopy(branch.get("legacyAdjustments", []))


def calculate_discount_amount(price: int, value: int, unit: str = "amount") -> int:
    """Return a non-negative discount capped at the plan price."""
    price = int(price)
    value = int(value)
    if unit == "percent":
        value = int(price * value / 100 + 0.5)
    return max(0, min(price, value))


def calculate_remaining_debt(
    price: int,
    paid: int,
    *,
    prior_debt: int = 0,
    discount: int = 0,
) -> int:
    """Calculate debt after a payment, including any prior debt and discount."""
    return max(0, int(prior_debt) + int(price) - int(discount) - int(paid))


def create_member(
    branch: dict[str, Any],
    member: dict[str, Any],
    paid: int,
    now: int | None = None,
    discount: int = 0,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    """Create a regular member, calculate plan debt, and record the payment."""
    now = int(time.time() * 1000) if now is None else now
    if type(paid) is not int or not 0 <= paid <= MAX_SAFE_INTEGER:
        raise ValueError("مبلغ پرداختی باید عدد صحیح و غیر منفی باشد")
    if type(discount) is not int or not 0 <= discount <= MAX_SAFE_INTEGER:
        raise ValueError("تخفیف باید عدد صحیح و غیر منفی باشد")
    plan = next((row for row in branch.get("plans", []) if row.get("id") == member.get("plan")), None)
    if plan is None:
        raise ValueError("پلن معتبر نیست.")
    if member.get("isGuest", False):
        raise ValueError("برای مهمان نباید عضویت عادی ثبت شود.")
    code = normalize_card_id(member.get("cardId", ""))
    if not code:
        raise ValueError("کد عضویت یا شماره کارت را وارد کنید.")
    if any(
        not row.get("isGuest", False) and normalize_card_id(row.get("cardId", "")) == code
        for row in branch.get("members", [])
    ):
        raise ValueError("این کد برای عضو دیگری ثبت شده است.")

    updated = copy.deepcopy(branch)
    _ensure_financial_arrays(updated)
    created = copy.deepcopy(member)
    created["id"] = next_id(updated["members"])
    created["cardId"] = code
    created["isGuest"] = False
    created["expires"] = start_of_day(now) + int(plan.get("days", 0)) * DAY_MS
    created["sessionsLeft"] = int(plan.get("sessions", 0))
    price = int(plan.get("price", 0))
    actual_discount = calculate_discount_amount(price, discount)
    created["debt"] = calculate_remaining_debt(price, paid, discount=actual_discount)
    updated["members"].insert(0, created)
    payment = None
    if paid or actual_discount:
        payment = {
            "id": next_id(updated["payments"]),
            "member": created["id"],
            "plan": plan.get("name", ""),
            "amount": paid,
            "discount": actual_discount,
            "time": now,
        }
        updated["payments"].append(payment)
    return updated, created, payment


def renew_member(
    branch: dict[str, Any],
    member_id: int,
    plan_id: int | None,
    paid: int,
    discount: int = 0,
    now: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Renew a member or pay only debt, returning a new branch and payment."""
    now = int(time.time() * 1000) if now is None else now
    if not all(type(value) is int and 0 <= value <= MAX_SAFE_INTEGER for value in (paid, discount)):
        raise ValueError("مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند.")
    member = next((row for row in branch.get("members", []) if row.get("id") == member_id), None)
    if member is None:
        raise ValueError("عضو پیدا نشد.")
    plan = None
    if plan_id is not None:
        plan = next(
            (row for row in branch.get("plans", []) if row.get("id") == plan_id and row.get("active", True)),
            None,
        )
        if plan is None:
            raise ValueError("پلن معتبر نیست.")

    updated = copy.deepcopy(branch)
    _ensure_financial_arrays(updated)
    current = normalize_member(member, updated, now)
    price = int(plan.get("price", 0)) if plan else 0
    actual_discount = calculate_discount_amount(price, discount)
    current["debt"] = calculate_remaining_debt(
        price, paid, prior_debt=int(current.get("debt", 0)), discount=actual_discount
    )
    if plan:
        valid = start_of_day(current["expires"]) >= start_of_day(now)
        base = current["expires"] if valid else start_of_day(now)
        current["plan"] = plan["id"]
        current["expires"] = base + int(plan.get("days", 0)) * DAY_MS
        current["sessionsLeft"] = int(plan.get("sessions", 0)) + (int(current.get("sessionsLeft", 0)) if valid else 0)

    updated["members"] = [
        current if row.get("id") == member_id else row for row in updated.get("members", [])
    ]
    payment = None
    if plan or paid > 0:
        payment = {
            "id": next_id(updated["payments"]),
            "member": member_id,
            "plan": plan.get("name", "پرداخت بدهی") if plan else "پرداخت بدهی",
            "amount": paid,
            "discount": actual_discount,
            "time": now,
        }
        updated["payments"].append(payment)
    return updated, payment


def adjust_member(
    branch: dict[str, Any],
    member_id: int,
    changes: dict[str, int],
    now: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Apply manual session/day/debt corrections and retain an audit trail."""
    now = int(time.time() * 1000) if now is None else now
    if any(type(value) is not int or not 0 <= value <= MAX_SAFE_INTEGER for value in changes.values()):
        raise ValueError("مقدار باید عدد صحیح و غیر منفی باشد.")
    member = next((row for row in branch.get("members", []) if row.get("id") == member_id), None)
    if member is None:
        raise ValueError("عضو پیدا نشد.")
    updated = copy.deepcopy(branch)
    _ensure_financial_arrays(updated)
    current = normalize_member(member, updated, now)
    logged: list[dict[str, Any]] = []
    if "sessions" in changes and changes["sessions"] != current.get("sessionsLeft", 0):
        logged.append({"member": member_id, "field": "sessions", "oldValue": current.get("sessionsLeft", 0), "newValue": changes["sessions"]})
        current["sessionsLeft"] = changes["sessions"]
    if "days" in changes:
        old_days = days_left(current, now)
        if changes["days"] != old_days:
            logged.append({"member": member_id, "field": "days", "oldValue": old_days, "newValue": changes["days"]})
            current["expires"] = start_of_day(now) + changes["days"] * DAY_MS
    if "debt" in changes and changes["debt"] != current.get("debt", 0):
        logged.append({"member": member_id, "field": "debt", "oldValue": current.get("debt", 0), "newValue": changes["debt"]})
        current["debt"] = changes["debt"]
    for row in logged:
        row["id"] = next_id(updated["adjustments"])
        row["time"] = now
        updated["adjustments"].append(row)
    updated["members"] = [
        current if row.get("id") == member_id else row for row in updated.get("members", [])
    ]
    return updated, logged


def visits_between(branch: dict[str, Any], start: int, end: int) -> list[dict[str, Any]]:
    return sorted(
        (row for row in branch.get("visits", []) if start <= row.get("enter", 0) < end),
        key=lambda row: row.get("enter", 0),
    )


def last_visits(branch: dict[str, Any]) -> dict[int, int]:
    result: dict[int, int] = {}
    for row in branch.get("visits", []):
        if row.get("kind", "in") == "denied":
            continue
        member = row.get("member")
        if member is not None:
            result[member] = max(result.get(member, 0), row.get("enter", 0))
    return result


def _is_guest(branch: dict[str, Any], visit: dict[str, Any]) -> bool:
    member_id = visit.get("member")
    if member_id is None:
        return True
    member = next((row for row in branch.get("members", []) if row.get("id") == member_id), None)
    return bool(member and member.get("isGuest", False))


def visit_stats(branch: dict[str, Any], start: int, end: int, days: int) -> dict[str, Any]:
    rows = [row for row in visits_between(branch, start, end) if row.get("kind", "in") != "denied"]
    hours = [0] * 24
    weekdays = [0] * 7
    per_member: dict[int, dict[str, Any]] = {}
    seen: set[str] = set()
    first_in: dict[str, tuple[int, bool]] = {}
    last_out: dict[str, int] = {}
    guests = 0
    for index, visit in enumerate(rows):
        entered = visit.get("enter", 0)
        member_id = visit.get("member")
        guest = _is_guest(branch, visit)
        day = start_of_day(entered)
        identity = member_id if member_id is not None else f"guest-{visit.get('id', index)}"
        key = f"{identity}:{day}"
        if key not in seen:
            seen.add(key)
            first_in[key] = (entered, guest)
            moment = datetime.fromtimestamp(entered / 1000)
            hours[moment.hour] += 1
            weekdays[(moment.weekday() + 2) % 7] += 1
            if guest:
                guests += 1
            elif member_id is not None:
                member = next((row for row in branch.get("members", []) if row.get("id") == member_id), None)
                if member:
                    old = per_member.get(member_id, {"name": member.get("name", ""), "count": 0, "last": 0})
                    old["count"] += 1
                    old["last"] = max(old["last"], entered)
                    per_member[member_id] = old
        if visit.get("exit") is not None and key in first_in:
            last_out[key] = visit["exit"]

    stays: list[float] = []
    for key, exited in last_out.items():
        if key not in first_in:
            continue
        entered, _ = first_in[key]
        if exited > entered:
            stays.append((exited - entered) / 60_000)
    total = len(seen)
    peak_hour = max(range(24), key=lambda hour: hours[hour]) if total else None
    peak_day = max(range(7), key=lambda day: weekdays[day]) if total else None
    average = sum(stays) / len(stays) if stays else None
    return {
        "total": total,
        "unique": len(per_member),
        "guests": guests,
        "perDay": total / max(days, 1),
        "hours": hours,
        "weekdays": weekdays,
        "perMember": per_member,
        "stayAll": (average, len(stays)),
        "peakHour": peak_hour,
        "peakDay": peak_day,
    }


def absent_members(branch: dict[str, Any], now: int, threshold: int = 14) -> list[dict[str, Any]]:
    last = last_visits(branch)
    result = []
    for row in branch.get("members", []):
        member = normalize_member(row, branch, now)
        if member.get("isGuest") or status_of(member, now) not in ("active", "debt"):
            continue
        entered = last.get(member["id"])
        if entered is not None and (start_of_day(now) - start_of_day(entered)) // DAY_MS > threshold:
            result.append(member)
    return sorted(result, key=lambda row: last.get(row["id"], 0))


def manual_entries(branch: dict[str, Any]) -> list[dict[str, Any]]:
    """Return manual income/expense rows, excluding migrated payment mirrors."""
    if isinstance(branch.get("manualEntries"), list):
        return branch["manualEntries"]
    return branch.get("entries", [])


def financial_records(branch: dict[str, Any]) -> list[dict[str, Any]]:
    members = {row.get("id"): row.get("name", "") for row in branch.get("members", [])}
    records = []
    payments = branch.get("payments")
    if not isinstance(payments, list):
        payments = branch.get("legacyPayments", [])
    for payment in payments:
        member_name = members.get(payment.get("member"))
        records.append({
            "id": f"p-{payment.get('id')}",
            "label": f"{member_name} — {payment.get('plan', '')}" if member_name else payment.get("plan", ""),
            "amount": payment.get("amount", 0),
            "time": payment.get("time", 0),
            "plan": payment.get("plan", ""),
            "member": payment.get("member"),
            "discount": payment.get("discount", 0),
            "source": "payment",
        })
    for entry in manual_entries(branch):
        records.append({
            "id": f"e-{entry.get('id')}",
            "label": entry.get("label", ""),
            "amount": entry.get("amount", 0),
            "time": entry.get("time", 0),
            "plan": entry.get("label", ""),
            "member": None,
            "discount": 0,
            "source": "entry",
        })
    return sorted(records, key=lambda row: row["time"], reverse=True)


def revenue_stats(branch: dict[str, Any], now: int) -> dict[str, Any]:
    year, month, day = to_jalali(local_date(now))
    previous_year, previous_month = shift_month(year, month, -1)
    records = [
        row for row in financial_records(branch)
        if row["source"] == "payment" or row["amount"] > 0
    ]
    by_month: dict[tuple[int, int], int] = {}
    current_days = [0] * 33
    previous_days = [0] * 33
    plans: dict[str, int] = {}
    today_total = 0
    discounts_month = 0
    for record in records:
        y, m, d = to_jalali(local_date(record["time"]))
        by_month[(y, m)] = by_month.get((y, m), 0) + record["amount"]
        if local_date(record["time"]) == local_date(now):
            today_total += record["amount"]
        if (y, m) == (year, month):
            if 1 <= d < len(current_days):
                current_days[d] += record["amount"]
            plans[record["plan"]] = plans.get(record["plan"], 0) + record["amount"]
            discounts_month += record["discount"]
        elif (y, m) == (previous_year, previous_month) and 1 <= d < len(previous_days):
            previous_days[d] += record["amount"]

    def cumulative(values: list[int], upto: int) -> list[int]:
        output = []
        total = 0
        for index in range(1, max(0, upto) + 1):
            total += values[index]
            output.append(total)
        return output

    current = cumulative(current_days, day)
    previous = cumulative(previous_days, month_length(previous_year, previous_month))
    month_total = current[-1] if current else 0
    base = previous[min(day, len(previous)) - 1] if previous else 0
    months = []
    for index in range(6):
        y, m = shift_month(year, month, index - 5)
        months.append({"label": JALALI_MONTHS[m - 1], "value": by_month.get((y, m), 0)})
    current_length = month_length(year, month)
    entries = manual_entries(branch)
    expenses_month = 0
    for entry in entries:
        amount = entry.get("amount", 0)
        if amount >= 0:
            continue
        record_date = local_date(entry.get("time", 0))
        if to_jalali(record_date)[:2] == (year, month):
            expenses_month += -amount
    income_all = sum(
        row["amount"] for row in financial_records(branch)
        if row["source"] == "payment" or row["amount"] > 0
    )
    expenses_all = sum(-entry.get("amount", 0) for entry in entries if entry.get("amount", 0) < 0)
    return {
        "today": today_total,
        "month": month_total,
        "discountsMonth": discounts_month,
        "expensesMonth": expenses_month,
        "expensesAll": expenses_all,
        "incomeAll": income_all,
        "balance": income_all - expenses_all,
        "debt": sum(max(0, normalize_member(row, branch, now).get("debt", 0)) for row in branch.get("members", []) if not row.get("isGuest", False)),
        "projection": month_total / day * current_length if day else 0,
        "change": (month_total - base) / base * 100 if base else None,
        "months": months,
        "plans": sorted(plans.items(), key=lambda item: item[1], reverse=True)[:5],
        "current": current,
        "previous": previous,
        "monthLength": current_length,
    }
