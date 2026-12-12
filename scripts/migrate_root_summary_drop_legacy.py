#!/usr/bin/env python3
"""حذف أعمدة الملخص القديمة من root_ai_summary مع نسخة احتياطية وVACUUM.

الاستعمال:
  python3 scripts/migrate_root_summary_drop_legacy.py --dry-run
  python3 scripts/migrate_root_summary_drop_legacy.py
"""

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "quran_words.db"
BACKUP_DIR = BASE_DIR / "data" / "backups"

ACTIVE_COLUMNS = [
    "root_id",
    "hissi",
    "tatawwur",
    "furuq",
    "hissi_refs",
    "tatawwur_refs",
    "furuq_refs",
    "model",
    "generated_at",
]
LEGACY_COLUMNS = [
    "summary_ar",
    "tashrih",
    "shabaka",
    "summary_refs",
    "tashrih_refs",
    "shabaka_refs",
]


def columns(con):
    return [row[1] for row in con.execute("PRAGMA table_info(root_ai_summary)")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="عرض الحالة دون كتابة")
    parser.add_argument("--no-vacuum", action="store_true", help="تخطي VACUUM")
    args = parser.parse_args()

    ro = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    cols = columns(ro)
    missing = [c for c in ACTIVE_COLUMNS if c not in cols]
    legacy = [c for c in LEGACY_COLUMNS if c in cols]
    rows = ro.execute("SELECT COUNT(*) FROM root_ai_summary").fetchone()[0]
    ro.close()

    print("COLUMNS", cols)
    print("ROWS", rows)
    print("LEGACY_TO_DROP", legacy)
    if missing:
        print("REFUSED missing active columns:", missing)
        return 1
    if not legacy:
        print("NOTHING_TO_DO")
        return 0

    if args.dry_run:
        print("DRY_RUN: no changes")
        return 0

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP_DIR / f"quran_words.pre-root-summary-drop-{stamp}.db"
    src = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    dst = sqlite3.connect(backup_path)
    src.backup(dst)
    src.close()
    dst.close()
    print("BACKUP", backup_path)

    con = sqlite3.connect(DB_PATH, timeout=60)
    con.execute("PRAGMA busy_timeout=60000")
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DROP TABLE IF EXISTS root_ai_summary_new")
        con.execute(
            """CREATE TABLE root_ai_summary_new (
                root_id      INTEGER PRIMARY KEY NOT NULL REFERENCES roots(id),
                hissi        TEXT,
                tatawwur     TEXT,
                furuq        TEXT,
                hissi_refs   TEXT,
                tatawwur_refs TEXT,
                furuq_refs   TEXT,
                model        TEXT,
                generated_at TEXT
            )"""
        )
        con.execute(
            """INSERT INTO root_ai_summary_new
               (root_id, hissi, tatawwur, furuq,
                hissi_refs, tatawwur_refs, furuq_refs, model, generated_at)
               SELECT root_id, hissi, tatawwur, furuq,
                      hissi_refs, tatawwur_refs, furuq_refs, model, generated_at
               FROM root_ai_summary"""
        )
        con.execute("DROP TABLE root_ai_summary")
        con.execute("ALTER TABLE root_ai_summary_new RENAME TO root_ai_summary")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    con = sqlite3.connect(DB_PATH, timeout=60)
    try:
        cols = columns(con)
        rows = con.execute("SELECT COUNT(*) FROM root_ai_summary").fetchone()[0]
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
        print("AFTER_COLUMNS", cols)
        print("AFTER_ROWS", rows)
        print("FOREIGN_KEY_CHECK", fk[:5])
        print("INTEGRITY_CHECK", ok)
        if set(cols) != set(ACTIVE_COLUMNS) or rows != 1642 or fk or ok != "ok":
            print("REFUSED post-check failed")
            return 1
        if not args.no_vacuum:
            con.execute("VACUUM")
        print("DB_BYTES", DB_PATH.stat().st_size)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
