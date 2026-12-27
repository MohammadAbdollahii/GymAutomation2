import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import migrate_gym_db as migration
import desktop_migration as desktop_migration
import club_db


def branch(fee=0):
    return {
        "allowGuests": True,
        "fee": fee,
        "guestHours": 2,
        "resetSeconds": 5,
        "debtLimit": 2_000_000,
        "autoBackup": True,
        "lastBackup": None,
        "lastReset": None,
        "members": [],
        "plans": [{"id": 1, "name": "پلن فعلی", "days": 30, "sessions": 16, "price": 0, "active": True}],
        "visits": [],
        "entries": [],
        "payments": [],
        "adjustments": [],
    }


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / "gym.db"
        self.current = self.root / "current.json"
        self.output = self.root / "merged.json"
        conn = sqlite3.connect(self.db)
        conn.executescript(
            """
            CREATE TABLE members (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT, photo TEXT,
                card_id TEXT UNIQUE, plan TEXT NOT NULL, expires TEXT, debt INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1, sessions_left INTEGER DEFAULT 0, is_guest INTEGER DEFAULT 0
            );
            CREATE TABLE plans (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, days INTEGER NOT NULL,
                sessions INTEGER NOT NULL, price INTEGER DEFAULT 0, active INTEGER DEFAULT 1
            );
            CREATE TABLE visits (
                id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL
            );
            CREATE TABLE payments (
                id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL, plan TEXT,
                amount INTEGER NOT NULL, at TEXT NOT NULL, discount INTEGER DEFAULT 0
            );
            CREATE TABLE adjustments (
                id INTEGER PRIMARY KEY, member_id INTEGER NOT NULL, field TEXT NOT NULL,
                old INTEGER NOT NULL, new INTEGER NOT NULL, at TEXT NOT NULL
            );
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        conn.executemany(
            "INSERT INTO plans VALUES (?,?,?,?,?,?)",
            [(1, "ماهانه", 30, 16, 1000, 1), (2, "سه ماهه", 90, 48, 3000, 1)],
        )
        conn.executemany(
            "INSERT INTO members VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [
                (1, "علی تستی", "09120000000", None, "1001", "ماهانه", "2030-01-01", 5000, 1, 12, 0),
                (2, "مهمان تستی", None, None, None, "مهمان", "2026-01-01", 0, 1, 0, 1),
            ],
        )
        conn.executemany(
            "INSERT INTO visits VALUES (?,?,?,?)",
            [
                (1, 1, "in", "2026-01-01 08:00:00"),
                (2, 1, "out", "2026-01-01 10:00:00"),
                (3, 2, "in", "2026-01-01 09:00:00"),
            ],
        )
        conn.execute("INSERT INTO payments VALUES (1,1,'ماهانه',1000,'2026-01-01 08:00:00',100)")
        conn.execute("INSERT INTO adjustments VALUES (1,1,'debt',1000,5000,'2026-01-01 09:00:00')")
        conn.executemany(
            "INSERT INTO settings VALUES (?,?)",
            [("guest_hours", "3"), ("debt_limit", "2000000"), ("login_hash", "secret"), ("pin_salt", "secret")],
        )
        conn.commit()
        conn.close()
        self.current_data = {
            "manager": "مدیر تستی",
            "name": "باشگاه تستی",
            "phone": "02100000000",
            "address": "نشانی تستی",
            "men": branch(),
            "women": branch(fee=777),
        }
        self.current.write_text(json.dumps(self.current_data, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_men_are_migrated_and_women_and_credentials_are_untouched(self):
        before = hashlib.sha256(self.db.read_bytes()).digest()
        result = migration.migrate(self.db, self.current, self.output)
        self.assertEqual(before, hashlib.sha256(self.db.read_bytes()).digest())
        data = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(data["women"], self.current_data["women"])
        self.assertEqual(data["men"]["guestHours"], 3)
        self.assertEqual(data["men"]["debtLimit"], 2_000_000)
        self.assertEqual(len(data["men"]["members"]), 2)
        self.assertEqual(data["men"]["members"][0]["plan"], 1)
        self.assertEqual(data["men"]["members"][0]["cardId"], "1001")
        self.assertEqual(
            data["men"]["members"][0]["expires"], int(datetime(2030, 1, 1).timestamp() * 1000)
        )
        self.assertEqual(len(data["men"]["visits"]), 3)
        self.assertIsInstance(data["men"]["visits"][0]["at"], int)
        self.assertEqual(len(data["men"]["payments"]), 1)
        self.assertIsInstance(data["men"]["payments"][0]["time"], int)
        self.assertEqual(len(data["men"]["adjustments"]), 1)
        self.assertIsInstance(data["men"]["adjustments"][0]["time"], int)
        self.assertNotIn("login_hash", self.output.read_text(encoding="utf-8"))
        self.assertNotIn("pin_salt", self.output.read_text(encoding="utf-8"))
        self.assertEqual(result["members"], 1)
        self.assertEqual(result["guests"], 1)

    def test_schema_settings_keep_camel_case_backup_timestamps(self):
        conn = sqlite3.connect(self.db)
        conn.executemany(
            "INSERT OR REPLACE INTO settings VALUES (?,?)",
            [
                ("section", "men"),
                ("last_backup", "2026-01-02 03:04:05"),
                ("last_reset", "2026-01-03 04:05:06"),
            ],
        )
        conn.commit()
        conn.close()
        migrated, _, _ = migration.read_legacy_branch(self.db, zone=timezone.utc)
        self.assertEqual(
            migrated["lastBackup"],
            int(datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc).timestamp() * 1000),
        )
        self.assertEqual(
            migrated["lastReset"],
            int(datetime(2026, 1, 3, 4, 5, 6, tzinfo=timezone.utc).timestamp() * 1000),
        )
        self.assertNotIn("lastbackup", migrated)
        self.assertNotIn("lastreset", migrated)

    def test_women_section_database_is_rejected(self):
        conn = sqlite3.connect(self.db)
        conn.execute("INSERT OR REPLACE INTO settings VALUES ('section','women')")
        conn.commit()
        conn.close()
        with self.assertRaises(migration.MigrationError):
            migration.read_legacy_branch(self.db)

    def test_oversize_output_is_not_written(self):
        original_limit = migration.MAX_JSON_BYTES
        migration.MAX_JSON_BYTES = 1
        try:
            with self.assertRaises(migration.MigrationError):
                migration.migrate(self.db, self.current, self.output)
            self.assertFalse(self.output.exists())
        finally:
            migration.MAX_JSON_BYTES = original_limit

    def test_without_current_backup_writes_a_clearly_marked_fragment(self):
        result = migration.migrate(self.db, None, self.output)
        data = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertFalse(result["full_backup"])
        self.assertEqual(data["padraMigration"]["format"], "men-only-fragment")
        self.assertNotIn("women", data)
        self.assertEqual(len(data["men"]["members"]), 2)

    def test_desktop_import_preserves_women_and_converts_schema(self):
        before = hashlib.sha256(self.db.read_bytes()).digest()
        result = desktop_migration.migrate_desktop(self.db, self.current_data)
        data = result["club"]
        desktop_migration.validate_desktop_club(data)
        self.assertEqual(data["women"], self.current_data["women"])
        men = data["men"]
        self.assertEqual(len(men["members"]), 1)
        self.assertEqual(men["members"][0]["name"], "علی تستی")
        self.assertEqual(men["members"][0]["cardId"], "1001")
        self.assertEqual(men["members"][0]["plan"], 1)
        self.assertEqual(len(men["visits"]), 2)
        member_visit = next(visit for visit in men["visits"] if visit["member"] == 1)
        self.assertEqual(member_visit["exit"] - member_visit["enter"], 2 * 60 * 60 * 1000)
        guest_visit = next(visit for visit in men["visits"] if visit["member"] is None)
        self.assertIsNone(guest_visit["exit"])
        self.assertEqual(len(men["entries"]), 1)
        self.assertEqual(men["entries"][0]["amount"], 1000)
        self.assertIn("تخفیف", men["entries"][0]["label"])
        self.assertEqual(len(men["legacyPayments"]), 1)
        self.assertEqual(len(men["legacyAdjustments"]), 1)
        database_copy = self.root / "imported-club.db"
        club_db.save_club_db(database_copy, data)
        self.assertEqual(club_db.read_club_db(database_copy), data)
        self.assertEqual(before, hashlib.sha256(self.db.read_bytes()).digest())

    def test_desktop_import_accepts_club_larger_than_four_mb(self):
        # The desktop app stores data in SQLite, so a large men/women history
        # (or embedded photos) must not be rejected by the old web-sized
        # 4,000,000-byte JSON restore limit.
        women = branch(fee=777)
        women["members"] = [
            {
                "id": i + 1,
                "name": f"عضو {i}",
                "phone": "09120000000",
                "cardId": str(100000 + i),
                "plan": 1,
                "active": True,
                "isGuest": False,
            }
            for i in range(30_000)
        ]
        large_current = {**self.current_data, "women": women}

        result = desktop_migration.migrate_desktop(self.db, large_current)

        payload = json.dumps(result["club"], ensure_ascii=False, indent=2).encode("utf-8")
        self.assertGreater(len(payload), 4_000_000)
        self.assertEqual(len(result["club"]["women"]["members"]), 30_000)
        self.assertEqual(result["club"]["women"], women)

    def test_photos_are_optional_and_embedded_when_requested(self):
        # The supplied legacy schema stores section photos in photos-<section>/.
        photo_dir = self.root / "photos-men"
        photo_dir.mkdir()
        # A tiny valid PNG is enough to exercise the data-URL path.
        png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f00000050001ff89993d1d0000000049454e44ae426082"
        )
        (photo_dir / "pic.png").write_bytes(png)
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE members SET photo='pic.png' WHERE id=1")
        conn.commit()
        conn.close()
        migration.migrate(self.db, self.current, self.output)
        data = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertNotIn("photo", data["men"]["members"][0])
        migration.migrate(self.db, self.current, self.output, embed_photos=True)
        data = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertTrue(data["men"]["members"][0]["photo"].startswith("data:image/png;base64,"))


if __name__ == "__main__":
    unittest.main()
