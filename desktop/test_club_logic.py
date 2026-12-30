import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import club_logic as logic


def ms(year, month, day, hour=12):
    return int(datetime(year, month, day, hour).timestamp() * 1000)


NOW = ms(2026, 3, 15, 12)


def make_branch():
    return {
        "plans": [{"id": 1, "name": "ماهانه", "days": 30, "sessions": 16, "price": 1000, "active": True}],
        "allowGuests": True, "debtLimit": 1000,
        "members": [{
            "id": 1, "name": "علی", "phone": "09120000000", "cardId": "1001", "plan": 1,
            "active": True, "expires": NOW + 10 * logic.DAY_MS, "sessionsLeft": 5, "debt": 100, "isGuest": False,
        }],
        "visits": [], "entries": [], "payments": [], "adjustments": [],
    }


class ClubLogicTests(unittest.TestCase):
    def test_new_member_without_phone_can_register(self):
        branch = make_branch()
        created = {
            "id": 2, "name": "بدون تلفن", "phone": "", "cardId": "1003", "plan": 1,
            "active": True, "expires": NOW + 30 * logic.DAY_MS, "sessionsLeft": 16, "isGuest": False,
        }
        _updated, member, _payment = logic.create_member(branch, created, 1000, NOW)
        self.assertEqual(member["phone"], "")

    def test_new_member_payment_calculates_debt_and_records_payment(self):
        branch = make_branch()
        created = {
            "id": 2, "name": "رضا", "phone": "09121111111", "cardId": "۱۰۰۲", "plan": 1,
            "active": True, "expires": NOW + 30 * logic.DAY_MS, "sessionsLeft": 16, "isGuest": False,
        }
        updated, member, payment = logic.create_member(branch, created, 400, NOW)
        self.assertEqual(member["debt"], 600)
        self.assertEqual(member["cardId"], "1002")
        self.assertEqual(payment["member"], 2)
        self.assertEqual(payment["amount"], 400)
        self.assertEqual(payment["discount"], 0)
        self.assertEqual(updated["payments"], [payment])
        self.assertEqual(len(branch["members"]), 1)
        self.assertEqual(branch["payments"], [])

        fully_paid, member, payment = logic.create_member(branch, created, 1200, NOW)
        self.assertEqual(member["debt"], 0)
        self.assertEqual(payment["amount"], 1200)
        self.assertEqual(fully_paid["members"][0]["debt"], 0)

    def test_new_member_partial_payment_uses_the_selected_plan_price(self):
        branch = make_branch()
        branch["plans"].append(
            {"id": 2, "name": "سه ماهه", "days": 90, "sessions": 48, "price": 2500, "active": True}
        )
        created = {
            "id": 2, "name": "رضا", "phone": "09121111111", "cardId": "1002", "plan": 2,
            "active": True, "expires": NOW + 90 * logic.DAY_MS, "sessionsLeft": 48, "isGuest": False,
        }
        updated, member, payment = logic.create_member(branch, created, 1000, NOW)
        self.assertEqual(member["plan"], 2)
        self.assertEqual(member["debt"], 1500)
        self.assertEqual(payment["amount"], 1000)
        self.assertEqual(updated["members"][0]["debt"], 1500)

    def test_new_member_uses_plan_validity_and_sessions(self):
        branch = make_branch()
        created = {
            "id": 0, "name": "رضا", "phone": "09121111111", "cardId": "1002", "plan": 1,
            "active": True, "expires": NOW + logic.DAY_MS, "sessionsLeft": 1, "isGuest": False,
        }
        _, member, _ = logic.create_member(branch, created, 0, NOW)
        self.assertEqual(member["id"], 2)
        self.assertEqual(member["expires"], logic.start_of_day(NOW) + 30 * logic.DAY_MS)
        self.assertEqual(member["sessionsLeft"], 16)

    def test_new_member_discount_reduces_debt_and_is_recorded(self):
        branch = make_branch()
        created = {
            "id": 2, "name": "رضا", "phone": "09121111111", "cardId": "1002", "plan": 1,
            "active": True, "expires": NOW + 30 * logic.DAY_MS, "sessionsLeft": 16, "isGuest": False,
        }
        updated, member, payment = logic.create_member(branch, created, 800, NOW, discount=100)
        self.assertEqual(member["debt"], 100)
        self.assertEqual(payment["amount"], 800)
        self.assertEqual(payment["discount"], 100)
        self.assertEqual(updated["members"][0]["debt"], 100)

        fully_discounted, member, payment = logic.create_member(
            branch, created, 0, NOW, discount=1000
        )
        self.assertEqual(member["debt"], 0)
        self.assertEqual(payment["amount"], 0)
        self.assertEqual(payment["discount"], 1000)
        self.assertEqual(fully_discounted["members"][0]["debt"], 0)

    def test_discount_amount_supports_percent_and_caps_at_price(self):
        self.assertEqual(logic.calculate_discount_amount(2000, 10, "percent"), 200)
        self.assertEqual(logic.calculate_discount_amount(2000, 3000, "amount"), 2000)

    def test_zero_payment_creates_member_without_ledger_row(self):
        branch = make_branch()
        created = {
            "id": 2, "name": "رضا", "phone": "09121111111", "cardId": "1002", "plan": 1,
            "active": True, "expires": NOW + 30 * logic.DAY_MS, "sessionsLeft": 16, "isGuest": False,
        }
        updated, member, payment = logic.create_member(branch, created, 0, NOW)
        self.assertEqual(member["debt"], 1000)
        self.assertIsNone(payment)
        self.assertEqual(updated["payments"], [])

    def test_renewal_updates_membership_and_payment_without_mutating_input(self):
        branch = make_branch()
        before = copy.deepcopy(branch)
        updated, payment = logic.renew_member(branch, 1, 1, 900, 100, NOW)
        self.assertEqual(branch, before)
        member = updated["members"][0]
        self.assertEqual(member["debt"], 100)
        self.assertEqual(member["sessionsLeft"], 21)
        self.assertEqual(member["expires"], NOW + 40 * logic.DAY_MS)
        self.assertEqual(payment["amount"], 900)
        self.assertEqual(payment["discount"], 100)

    def test_plan_change_uses_renewal_payment_debt_and_remaining_membership(self):
        branch = make_branch()
        branch["plans"].append(
            {"id": 2, "name": "سه ماهه", "days": 90, "sessions": 48, "price": 2500, "active": True}
        )
        original_expires = branch["members"][0]["expires"]
        updated, payment = logic.renew_member(branch, 1, 2, 1000, 250, NOW)
        member = updated["members"][0]
        self.assertEqual(member["plan"], 2)
        self.assertEqual(member["debt"], 1350)
        self.assertEqual(member["sessionsLeft"], 53)
        self.assertEqual(member["expires"], original_expires + 90 * logic.DAY_MS)
        self.assertEqual(payment["amount"], 1000)
        self.assertEqual(payment["discount"], 250)

    def test_debt_only_payment_does_not_create_a_plan(self):
        branch = make_branch()
        updated, payment = logic.renew_member(branch, 1, None, 50, 100, NOW)
        self.assertEqual(updated["members"][0]["debt"], 50)
        self.assertEqual(updated["members"][0]["plan"], 1)
        self.assertEqual(payment["plan"], "پرداخت بدهی")
        self.assertEqual(payment["discount"], 0)

    def test_manual_adjustments_are_logged(self):
        branch = make_branch()
        updated, logged = logic.adjust_member(
            branch, 1, {"sessions": 8, "days": 20, "debt": 0}, NOW
        )
        self.assertEqual(updated["members"][0]["sessionsLeft"], 8)
        self.assertEqual(updated["members"][0]["debt"], 0)
        self.assertEqual({row["field"] for row in logged}, {"sessions", "days", "debt"})
        self.assertEqual(len(updated["adjustments"]), 3)

    def test_visit_range_includes_the_whole_end_day(self):
        branch = make_branch()
        start = logic.start_of_day(NOW)
        branch["visits"] = [
            {"id": 1, "member": 1, "name": "علی", "enter": start, "exit": None},
            {"id": 2, "member": 1, "name": "علی", "enter": start + logic.DAY_MS - 1, "exit": None},
            {"id": 3, "member": 1, "name": "علی", "enter": start + logic.DAY_MS, "exit": None},
        ]
        self.assertEqual([row["id"] for row in logic.visits_between(branch, start, start + logic.DAY_MS)], [1, 2])

    def test_visit_stats_count_members_and_guests_and_average_stay(self):
        branch = make_branch()
        branch["visits"] = [
            {"id": 1, "member": 1, "name": "علی", "enter": NOW - 3 * 3_600_000, "exit": NOW - 2 * 3_600_000},
            {"id": 2, "member": 1, "name": "علی", "enter": NOW - 2 * 3_600_000, "exit": NOW - 3_600_000},
            {"id": 3, "member": None, "name": "مهمان", "enter": NOW - 3_600_000, "exit": NOW},
        ]
        stats = logic.visit_stats(branch, logic.start_of_day(NOW), logic.start_of_day(NOW) + logic.DAY_MS, 1)
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["unique"], 1)
        self.assertEqual(stats["guests"], 1)
        # Like the web report, multiple records for one member/day form one stay.
        self.assertEqual(stats["stayAll"][1], 2)
        self.assertEqual(stats["stayAll"][0], 90)
        self.assertEqual(stats["perMember"][1]["count"], 1)

    def test_card_scan_normalizes_code_and_checks_member_in_and_out(self):
        branch = make_branch()
        updated, result = logic.scan_card(branch, "۱۰۰۱", NOW)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(updated["members"][0]["sessionsLeft"], 4)
        self.assertEqual(updated["visits"][0]["cardId"], "1001")
        checked_out, result = logic.scan_card(updated, "1001", NOW + 1000)
        self.assertEqual(result["state"], "out")
        self.assertIsNotNone(checked_out["visits"][0]["exit"])
        self.assertEqual(checked_out["members"][0]["sessionsLeft"], 4)

    def test_each_entry_consumes_a_session_and_zero_blocks_reentry(self):
        branch = make_branch()
        branch["members"][0]["sessionsLeft"] = 2
        first, result = logic.enter_member(branch, 1, NOW)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(first["members"][0]["sessionsLeft"], 1)
        checked_out, result = logic.enter_member(first, 1, NOW + 1000)
        self.assertEqual(result["state"], "out")
        self.assertEqual(checked_out["members"][0]["sessionsLeft"], 1)
        second, result = logic.enter_member(checked_out, 1, NOW + 2000)
        self.assertEqual(result["state"], "ok")
        self.assertEqual(second["members"][0]["sessionsLeft"], 0)
        checked_out, result = logic.enter_member(second, 1, NOW + 3000)
        self.assertEqual(result["state"], "out")
        denied, result = logic.enter_member(checked_out, 1, NOW + 4000)
        self.assertEqual(result["state"], "denied")
        self.assertEqual(denied["members"][0]["sessionsLeft"], 0)

    def test_days_left_decreases_with_the_calendar_day(self):
        member = make_branch()["members"][0]
        self.assertEqual(logic.days_left(member, NOW), 10)
        self.assertEqual(logic.days_left(member, NOW + logic.DAY_MS), 9)

    def test_zero_sessions_cannot_reenter_after_a_visit_today(self):
        branch = make_branch()
        branch["members"][0]["sessionsLeft"] = 0
        branch["visits"] = [{
            "id": 1, "member": 1, "name": "علی", "enter": NOW - 1000,
            "exit": NOW - 500, "kind": "in",
        }]
        updated, result = logic.enter_member(branch, 1, NOW)
        self.assertEqual(result["state"], "denied")
        self.assertEqual(result["message"], "جلسه‌های پلن تمام شده است")
        self.assertEqual(updated["visits"][0]["kind"], "denied")
        self.assertEqual(updated["members"][0]["sessionsLeft"], 0)

    def test_zero_sessions_member_can_check_out_an_open_visit(self):
        branch = make_branch()
        branch["members"][0]["sessionsLeft"] = 0
        branch["visits"] = [{
            "id": 1, "member": 1, "name": "علی", "enter": NOW - 1000,
            "exit": None, "kind": "in",
        }]
        updated, result = logic.enter_member(branch, 1, NOW)
        self.assertEqual(result["state"], "out")
        self.assertIsNotNone(updated["visits"][0]["exit"])

    def test_debt_limit_allows_equal_and_denies_entry_above_it(self):
        branch = make_branch()
        branch["members"][0]["debt"] = 1000
        self.assertIsNone(logic.entry_denial_reason(branch["members"][0], branch, NOW))
        _, result = logic.enter_member(branch, 1, NOW)
        self.assertEqual(result["state"], "ok")

        over_limit = make_branch()
        over_limit["members"][0]["debt"] = 1001
        updated, result = logic.enter_member(over_limit, 1, NOW)
        self.assertEqual(result["state"], "denied")
        self.assertEqual(result["message"], "بدهی بیشتر از سقف مجاز است")
        self.assertEqual(updated["visits"][0]["kind"], "denied")
        self.assertEqual(updated["members"][0]["sessionsLeft"], 5)

    def test_missing_debt_limit_defaults_to_two_million(self):
        branch = make_branch()
        branch.pop("debtLimit")
        member = branch["members"][0]
        member["debt"] = 2_000_000
        self.assertIsNone(logic.entry_denial_reason(member, branch, NOW))
        member["debt"] = 2_000_001
        self.assertEqual(
            logic.entry_denial_reason(member, branch, NOW),
            "بدهی بیشتر از سقف مجاز است",
        )

    def test_guest_registration_has_no_name_or_card_code(self):
        branch = make_branch()
        updated, visit = logic.register_guest(branch, 500, NOW)
        self.assertEqual(visit["name"], "مهمان")
        self.assertIsNone(visit["member"])
        self.assertEqual(visit["cardId"], "")
        self.assertEqual(len(updated["members"]), 1)
        self.assertEqual(updated["entries"][0]["amount"], 500)

    def test_migrated_finance_does_not_double_count_ledger_mirrors(self):
        branch = make_branch()
        payment = {"id": 1, "member": 1, "plan": "ماهانه", "amount": 1000, "discount": 100, "time": NOW}
        manual = {"id": 1, "label": "هزینه", "amount": -200, "time": NOW}
        branch["payments"] = [payment]
        branch["legacyPayments"] = copy.deepcopy(branch["payments"])
        branch["entries"] = [{"label": "payment mirror", "amount": 1000, "time": NOW}, manual]
        branch["manualEntries"] = [manual]
        self.assertEqual(len(logic.financial_records(branch)), 2)
        stats = logic.revenue_stats(branch, NOW)
        self.assertEqual(stats["incomeAll"], 1000)
        self.assertEqual(stats["expensesAll"], 200)
        self.assertEqual(stats["balance"], 800)

    def test_finance_stats_exclude_manual_expenses(self):
        branch = make_branch()
        branch["payments"] = [{"id": 1, "member": 1, "plan": "ماهانه", "amount": 1000, "discount": 100, "time": NOW}]
        branch["entries"] = [
            {"id": 1, "label": "درآمد", "amount": 500, "time": NOW},
            {"id": 2, "label": "هزینه", "amount": -200, "time": NOW},
        ]
        stats = logic.revenue_stats(branch, NOW)
        self.assertEqual(stats["today"], 1500)
        self.assertEqual(stats["month"], 1500)
        self.assertEqual(stats["discountsMonth"], 100)
        self.assertEqual(stats["expensesMonth"], 200)
        self.assertEqual(stats["expensesAll"], 200)
        self.assertEqual(stats["incomeAll"], 1500)
        self.assertEqual(stats["balance"], 1300)
        self.assertEqual(stats["debt"], 100)
        self.assertEqual(len(stats["months"]), 6)


if __name__ == "__main__":
    unittest.main()
