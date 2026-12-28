import copy
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from club_db import (
    AUTO_BACKUP_INTERVAL_MS,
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


def make_branch(name, fee=1000):
    return {
        "allowGuests": True,
        "fee": fee,
        "guestHours": 2,
        "resetSeconds": 5,
        "debtLimit": 2_000_000,
        "autoBackup": True,
        "lastBackup": None,
        "lastReset": None,
        "plans": [
            {"id": 1, "name": "ماهانه", "days": 30, "sessions": 16, "price": fee, "active": True}
        ],
        "members": [
            {
                "id": 1,
                "name": name,
                "phone": "09120000000",
                "cardId": "1001",
                "plan": 1,
                "active": True,
                "expires": 1_900_000_000_000,
                "sessionsLeft": 12,
                "debt": 0,
                "isGuest": False,
            }
        ],
        "visits": [
            {"member": 1, "name": name, "enter": 1_700_000_000_000, "exit": None}
        ],
        "entries": [{"label": "خرید لوازم", "amount": -500, "time": 1_700_000_000_000}],
        "payments": [
            {"id": 1, "member": 1, "plan": "ماهانه", "amount": 1000, "discount": 100, "time": 1_700_000_000_000}
        ],
        "adjustments": [
            {"id": 1, "member": 1, "field": "debt", "oldValue": 0, "newValue": 500, "time": 1_700_000_000_000}
        ],
        "legacyPayments": [{"id": 1, "note": "حفظ شود"}],
    }


def make_club():
    return {
        "manager": "مدیر تستی",
        "name": "باشگاه تستی",
        "phone": "02100000000",
        "address": "نشانی تستی",
        "logo": "data:image/png;base64,AA==",
        "men": make_branch("علی تستی"),
        "women": make_branch("زهرا تستی", fee=2000),
    }


class ClubDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "club.db"
        self.data = make_club()

    def tearDown(self):
        self.temp.cleanup()

    def test_round_trip_preserves_sections_fields_and_unicode(self):
        save_club_db(self.path, self.data)
        before = self.path.read_bytes()
        loaded = read_club_db(self.path)
        self.assertEqual(loaded, self.data)
        self.assertEqual(self.path.read_bytes(), before)
        conn = sqlite3.connect(self.path)
        try:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
        self.assertTrue({"club_meta", "branches", "plans", "members", "visits", "entries", "payments", "adjustments"} <= tables)

    def test_updating_men_does_not_change_women(self):
        save_club_db(self.path, self.data)
        updated = copy.deepcopy(self.data)
        updated["men"]["fee"] = 9999
        updated["men"]["members"][0]["name"] = "نام جدید"
        save_club_db(self.path, updated)
        loaded = read_club_db(self.path)
        self.assertEqual(loaded["women"], self.data["women"])
        self.assertEqual(loaded["men"]["fee"], 9999)
        self.assertEqual(loaded["men"]["members"][0]["name"], "نام جدید")

    def test_empty_club_is_valid_and_has_no_sample_records(self):
        data = empty_club()
        self.assertEqual((data["name"], data["manager"], data["phone"], data["address"]), ("", "", "", ""))
        for branch in (data["men"], data["women"]):
            self.assertEqual(branch["members"], [])
            self.assertEqual(branch["visits"], [])
            self.assertEqual(branch["entries"], [])
            self.assertEqual(branch["payments"], [])
            self.assertEqual(len(branch["plans"]), 1)
            self.assertEqual(branch["plans"][0]["price"], 0)
            self.assertTrue(branch["autoBackup"])
        save_club_db(self.path, data)
        self.assertEqual(read_club_db(self.path), data)

    def test_auto_backup_due_and_pruning(self):
        data = empty_club()
        now_ms = 1_900_000_000_000
        self.assertTrue(auto_backup_due(data, now_ms))
        touch_backup_timestamps(data, now_ms)
        self.assertFalse(auto_backup_due(data, now_ms + 1_000))
        self.assertTrue(auto_backup_due(data, now_ms + AUTO_BACKUP_INTERVAL_MS))
        data["men"]["autoBackup"] = False
        data["women"]["autoBackup"] = False
        self.assertFalse(auto_backup_due(data, now_ms + AUTO_BACKUP_INTERVAL_MS * 2))

        backups = self.root / "backups"
        backups.mkdir()
        for index in range(4):
            path = backups / f"{AUTO_BACKUP_PREFIX}2026010{index}.json"
            path.write_text("{}", encoding="utf-8")
            # Keep deterministic ordering by mtime.
            import os

            os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
        removed = prune_auto_backups(backups, keep=2)
        self.assertEqual(removed, 2)
        self.assertEqual(len(list(backups.glob(f"{AUTO_BACKUP_PREFIX}*.json"))), 2)

    def test_legacy_folder_migration_copies_without_overwriting(self):
        legacy = self.root / "PadraDesignPreview"
        new_folder = self.root / "PadraGym"
        legacy.mkdir()
        (legacy / "club.db").write_bytes(b"old-db")
        (legacy / "demo-access.ini").write_bytes(b"old-access")
        (legacy / "backups").mkdir()
        (legacy / "backups" / "keep.json").write_text("{}", encoding="utf-8")

        self.assertTrue(migrate_legacy_data_folder(new_folder, legacy))
        self.assertEqual((new_folder / "club.db").read_bytes(), b"old-db")
        self.assertEqual((new_folder / "demo-access.ini").read_bytes(), b"old-access")
        self.assertTrue((new_folder / "backups" / "keep.json").is_file())

        (new_folder / "club.db").write_bytes(b"new-db")
        (legacy / "club.db").write_bytes(b"changed-old-db")
        self.assertFalse(migrate_legacy_data_folder(new_folder, legacy))
        self.assertEqual((new_folder / "club.db").read_bytes(), b"new-db")

    def test_guest_needs_no_card_code(self):
        data = copy.deepcopy(self.data)
        data["men"]["members"].append({
            "id": 2, "name": "مهمان", "phone": "", "cardId": "", "plan": 0,
            "active": True, "isGuest": True,
        })
        save_club_db(self.path, data)
        loaded = read_club_db(self.path)
        self.assertEqual(loaded["men"]["members"][-1]["cardId"], "")

    def test_duplicate_normalized_card_is_not_written(self):
        invalid = copy.deepcopy(self.data)
        duplicate = copy.deepcopy(invalid["men"]["members"][0])
        duplicate.update(id=2, phone="09120000001", cardId="۱۰۰۱")
        invalid["men"]["members"].append(duplicate)
        target = self.root / "duplicate-card.db"
        with self.assertRaises(ClubStoreError):
            save_club_db(target, invalid)
        self.assertFalse(target.exists())

    def test_invalid_club_is_not_written(self):
        invalid = copy.deepcopy(self.data)
        invalid["men"]["members"][0]["plan"] = 999
        target = self.root / "invalid.db"
        with self.assertRaises(ClubStoreError):
            save_club_db(target, invalid)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
