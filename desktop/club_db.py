"""SQLite persistence for the desktop club application.

The UI still works with the existing club dictionary.  This module is the
persistence boundary: it stores club metadata, branch settings and entity
rows in SQLite, while JSON remains available for backups and restores.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

try:  # Support standalone execution and package imports.
    from .desktop_migration import validate_desktop_club
    from .migrate_gym_db import MigrationError
except ImportError:  # pragma: no cover - standalone desktop application
    from desktop_migration import validate_desktop_club
    from migrate_gym_db import MigrationError

ENTITY_GROUPS = ("plans", "members", "visits", "entries", "payments", "adjustments", "manualEntries")
BRANCHES = ("men", "women")
AUTO_BACKUP_PREFIX = "Padra-auto-backup-"
AUTO_BACKUP_INTERVAL_MS = 86_400_000
AUTO_BACKUP_KEEP = 14
LEGACY_DATA_FOLDER_NAME = "PadraDesignPreview"
_DATA_FILES = (
    "club.db",
    "club.json",
    "club-recovery.db",
    "club-recovery.json",
    "access.ini",
    "demo-access.ini",
)


class ClubStoreError(ValueError):
    """A user-readable SQLite persistence error."""


def _json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ClubStoreError("یک رکورد برای ذخیره در SQLite معتبر نیست.") from error


def _empty_branch() -> dict[str, Any]:
    return {
        "allowGuests": True,
        "fee": 0,
        "guestHours": 2,
        "resetSeconds": 5,
        "debtLimit": 2_000_000,
        "autoBackup": True,
        "lastBackup": None,
        "lastReset": None,
        "plans": [
            {"id": 1, "name": "ماهانه", "days": 30, "sessions": 30, "price": 0, "active": True}
        ],
        "members": [],
        "visits": [],
        "entries": [],
        "payments": [],
        "adjustments": [],
        "manualEntries": [],
    }


def empty_club() -> dict[str, Any]:
    """Return a valid blank club for first-run production setup (no sample records)."""
    return {
        "manager": "",
        "name": "",
        "phone": "",
        "address": "",
        "men": _empty_branch(),
        "women": _empty_branch(),
    }


def auto_backup_due(data: dict[str, Any], now_ms: int, interval_ms: int = AUTO_BACKUP_INTERVAL_MS) -> bool:
    """Whether an automatic whole-club JSON backup is due at ``now_ms``."""
    active = []
    for branch_id in BRANCHES:
        branch = data.get(branch_id)
        if isinstance(branch, dict) and branch.get("autoBackup", True):
            active.append(branch)
    if not active:
        return False
    for branch in active:
        last_backup = branch.get("lastBackup")
        if type(last_backup) is not int or now_ms - last_backup >= interval_ms:
            return True
    return False


def touch_backup_timestamps(data: dict[str, Any], when_ms: int) -> None:
    for branch_id in BRANCHES:
        branch = data.get(branch_id)
        if isinstance(branch, dict):
            branch["lastBackup"] = when_ms


def prune_auto_backups(folder: Path, keep: int = AUTO_BACKUP_KEEP) -> int:
    """Delete older automatic backups, keeping the newest ``keep`` files."""
    folder = Path(folder)
    if not folder.is_dir():
        return 0
    stamped = []
    for path in folder.glob(f"{AUTO_BACKUP_PREFIX}*.json"):
        try:
            stamped.append((path.stat().st_mtime, path))
        except OSError:
            continue
    stamped.sort(reverse=True)
    removed = 0
    for _mtime, path in stamped[max(0, keep) :]:
        try:
            path.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def migrate_legacy_data_folder(folder: Path, legacy_folder: Path | None = None) -> bool:
    """Copy pre-release ``PadraDesignPreview`` data into the production folder.

    Existing files in the new folder are never overwritten. Returns True when
    at least one legacy data file (or the backups folder) was copied.
    """
    new_folder = Path(folder)
    legacy = Path(legacy_folder) if legacy_folder is not None else new_folder.parent / LEGACY_DATA_FOLDER_NAME
    if legacy == new_folder or not legacy.is_dir():
        return False
    if (new_folder / "club.db").is_file() or (new_folder / "club.json").is_file():
        return False

    new_folder.mkdir(parents=True, exist_ok=True)
    copied = False
    for filename in _DATA_FILES:
        source = legacy / filename
        destination = new_folder / filename
        if source.is_file() and not destination.exists():
            shutil.copyfile(source, destination)
            copied = True
    legacy_backups = legacy / "backups"
    new_backups = new_folder / "backups"
    if legacy_backups.is_dir() and not new_backups.exists():
        shutil.copytree(legacy_backups, new_backups)
        copied = True
    return copied


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS club_meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            data TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS branches (
            branch_id TEXT PRIMARY KEY,
            groups TEXT NOT NULL,
            data TEXT NOT NULL
        )
        """
    )
    for table in ENTITY_GROUPS:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {table} (
                branch_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                data TEXT NOT NULL,
                PRIMARY KEY (branch_id, position),
                FOREIGN KEY (branch_id) REFERENCES branches(branch_id) ON DELETE CASCADE
            )
            """
        )


def save_club_db(path: Path, data: dict[str, Any]) -> None:
    """Atomically replace the SQLite representation of a club."""
    path = Path(path)
    try:
        validate_desktop_club(data)
    except MigrationError as error:
        raise ClubStoreError(str(error)) from error

    metadata = {key: value for key, value in data.items() if key not in BRANCHES}
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        conn = sqlite3.connect(path)
    except sqlite3.Error as error:
        raise ClubStoreError("اتصال به پایگاه داده ممکن نبود.") from error
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        _create_schema(conn)
        with conn:
            # Delete explicitly as well as relying on cascades so this remains
            # safe if an older database was created without foreign keys.
            for table in reversed(ENTITY_GROUPS):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM branches")
            conn.execute(
                "INSERT OR REPLACE INTO club_meta (id, data) VALUES (1, ?)",
                (_json(metadata),),
            )
            for branch_id in BRANCHES:
                branch = data[branch_id]
                groups = [group for group in ENTITY_GROUPS if group in branch]
                settings = {key: value for key, value in branch.items() if key not in ENTITY_GROUPS}
                conn.execute(
                    "INSERT INTO branches (branch_id, groups, data) VALUES (?, ?, ?)",
                    (branch_id, _json(groups), _json(settings)),
                )
                for group in groups:
                    for position, row in enumerate(branch[group]):
                        conn.execute(
                            f"INSERT INTO {group} (branch_id, position, data) VALUES (?, ?, ?)",
                            (branch_id, position, _json(row)),
                        )
    except sqlite3.Error as error:
        raise ClubStoreError("ذخیرهٔ SQLite ممکن نبود.") from error
    finally:
        conn.close()


def read_club_db(path: Path) -> dict[str, Any]:
    """Read a club from SQLite without creating or modifying the database."""
    path = Path(path).resolve()
    if not path.is_file():
        raise OSError(f"فایل پایگاه داده پیدا نشد: {path}")
    try:
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error as error:
        raise ClubStoreError("اتصال فقط‌خواندنی به پایگاه داده ممکن نبود.") from error
    conn.row_factory = sqlite3.Row
    try:
        meta = conn.execute("SELECT data FROM club_meta WHERE id = 1").fetchone()
        if meta is None:
            raise ClubStoreError("اطلاعات باشگاه در SQLite پیدا نشد.")
        data = json.loads(meta["data"])
        for branch_id in BRANCHES:
            row = conn.execute(
                "SELECT groups, data FROM branches WHERE branch_id = ?", (branch_id,)
            ).fetchone()
            if row is None:
                raise ClubStoreError(f"بخش {branch_id} در SQLite پیدا نشد.")
            branch = json.loads(row["data"])
            groups = json.loads(row["groups"])
            if not isinstance(groups, list) or any(group not in ENTITY_GROUPS for group in groups):
                raise ClubStoreError(f"گروه‌های بخش {branch_id} معتبر نیستند.")
            for group in groups:
                rows = conn.execute(
                    f"SELECT data FROM {group} WHERE branch_id = ? ORDER BY position",
                    (branch_id,),
                ).fetchall()
                branch[group] = [json.loads(item["data"]) for item in rows]
            data[branch_id] = branch
        validate_desktop_club(data)
        return data
    except ClubStoreError:
        raise
    except MigrationError as error:
        raise ClubStoreError(str(error)) from error
    except (sqlite3.Error, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ClubStoreError("خواندن SQLite ممکن یا معتبر نبود.") from error
    finally:
        conn.close()
