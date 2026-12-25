#!/usr/bin/env python3
"""إنشاء/ترقية جداول طبقة المعنى السياقي (idempotent) + نسخة احتياطية + بصمة root_ai_summary.

الاستخدام: python3 scripts/migrate_root_senses.py [--no-backup]
"""
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import BACKUPS, DB, root_fingerprint, rw_connect, save_fingerprint  # noqa: E402

DDL = """
CREATE TABLE IF NOT EXISTS root_senses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id          INTEGER NOT NULL REFERENCES roots(id),
    sense_no         INTEGER NOT NULL,
    label            TEXT NOT NULL,
    definition       TEXT NOT NULL,
    old_example      TEXT,
    development      TEXT NOT NULL,
    definition_refs  TEXT NOT NULL,
    example_refs     TEXT,
    development_refs TEXT NOT NULL,
    origin_count     INTEGER CHECK (origin_count IS NULL OR origin_count >= 0),
    origin_no        INTEGER,
    origin_label     TEXT,
    origin_basis     TEXT NOT NULL DEFAULT 'hissi_explicit'
                     CHECK (origin_basis IN ('hissi_explicit','hissi_other','audited_inference','non_analogical')),
    model            TEXT NOT NULL,
    generated_at     TEXT NOT NULL,
    UNIQUE(root_id, sense_no)
);
CREATE TABLE IF NOT EXISTS root_sense_ayat (
    sense_id     INTEGER NOT NULL REFERENCES root_senses(id) ON DELETE CASCADE,
    word_ayah_id INTEGER NOT NULL UNIQUE REFERENCES word_ayah(id) ON DELETE CASCADE,
    ayah_id      INTEGER NOT NULL REFERENCES ayat(id),
    PRIMARY KEY (sense_id, word_ayah_id)
);
CREATE INDEX IF NOT EXISTS idx_sense_ayat_ayah ON root_sense_ayat(ayah_id);
CREATE TABLE IF NOT EXISTS root_sense_exceptions (
    word_ayah_id INTEGER PRIMARY KEY REFERENCES word_ayah(id) ON DELETE CASCADE,
    root_id      INTEGER NOT NULL REFERENCES roots(id),
    reason       TEXT NOT NULL CHECK (reason IN ('proper_name','loanword','morphology_anomaly','other')),
    note         TEXT NOT NULL,
    model        TEXT NOT NULL,
    generated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sense_exc_root ON root_sense_exceptions(root_id);
"""


def backup_db():
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = BACKUPS / f"quran_words.pre-contextual-senses-{stamp}.db"
    shutil.copy2(DB, dst)
    print(f"BACKUP {dst} ({dst.stat().st_size} bytes)")
    return dst


def _needs_upgrade(con) -> bool:
    row = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='root_senses'"
    ).fetchone()
    if not row:
        return False
    sql = row[0] or ""
    if "non_analogical" not in sql:
        return True
    return re.search(r"origin_count\s+INTEGER\s+NOT\s+NULL", sql) is not None


def upgrade_schema(con) -> None:
    """ترقية الجداول الثلاثة من مخطط التجربة الأولى مع حفظ الصفوف الحالية."""
    con.commit()
    con.execute("PRAGMA foreign_keys=OFF")
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute(
            """CREATE TABLE root_senses_new (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                root_id          INTEGER NOT NULL REFERENCES roots(id),
                sense_no         INTEGER NOT NULL,
                label            TEXT NOT NULL,
                definition       TEXT NOT NULL,
                old_example      TEXT,
                development      TEXT NOT NULL,
                definition_refs  TEXT NOT NULL,
                example_refs     TEXT,
                development_refs TEXT NOT NULL,
                origin_count     INTEGER CHECK (origin_count IS NULL OR origin_count >= 0),
                origin_no        INTEGER,
                origin_label     TEXT,
                origin_basis     TEXT NOT NULL DEFAULT 'hissi_explicit'
                                 CHECK (origin_basis IN ('hissi_explicit','hissi_other','audited_inference','non_analogical')),
                model            TEXT NOT NULL,
                generated_at     TEXT NOT NULL,
                UNIQUE(root_id, sense_no)
            )"""
        )
        con.execute(
            """INSERT INTO root_senses_new
               (id, root_id, sense_no, label, definition, old_example, development,
                definition_refs, example_refs, development_refs, origin_count,
                origin_no, origin_label, origin_basis, model, generated_at)
               SELECT id, root_id, sense_no, label, definition, old_example, development,
                      definition_refs, example_refs, development_refs, origin_count,
                      origin_no, origin_label, origin_basis, model, generated_at
               FROM root_senses"""
        )
        con.execute("CREATE TABLE _ayat_bak AS SELECT * FROM root_sense_ayat")
        con.execute("CREATE TABLE _exc_bak AS SELECT * FROM root_sense_exceptions")
        con.execute("DROP TABLE root_sense_ayat")
        con.execute("DROP TABLE root_sense_exceptions")
        con.execute("DROP TABLE root_senses")
        con.execute("ALTER TABLE root_senses_new RENAME TO root_senses")
        con.execute(
            """CREATE TABLE root_sense_ayat (
                sense_id     INTEGER NOT NULL REFERENCES root_senses(id) ON DELETE CASCADE,
                word_ayah_id INTEGER NOT NULL UNIQUE REFERENCES word_ayah(id) ON DELETE CASCADE,
                ayah_id      INTEGER NOT NULL REFERENCES ayat(id),
                PRIMARY KEY (sense_id, word_ayah_id)
            )"""
        )
        con.execute("CREATE INDEX idx_sense_ayat_ayah ON root_sense_ayat(ayah_id)")
        con.execute(
            """INSERT INTO root_sense_ayat (sense_id, word_ayah_id, ayah_id)
               SELECT sense_id, word_ayah_id, ayah_id FROM _ayat_bak"""
        )
        con.execute(
            """CREATE TABLE root_sense_exceptions (
                word_ayah_id INTEGER PRIMARY KEY REFERENCES word_ayah(id) ON DELETE CASCADE,
                root_id      INTEGER NOT NULL REFERENCES roots(id),
                reason       TEXT NOT NULL CHECK (reason IN ('proper_name','loanword','morphology_anomaly','other')),
                note         TEXT NOT NULL,
                model        TEXT NOT NULL,
                generated_at TEXT NOT NULL
            )"""
        )
        con.execute("CREATE INDEX idx_sense_exc_root ON root_sense_exceptions(root_id)")
        con.execute(
            """INSERT INTO root_sense_exceptions
               (word_ayah_id, root_id, reason, note, model, generated_at)
               SELECT word_ayah_id, root_id, reason, note, model, generated_at FROM _exc_bak"""
        )
        con.execute("DROP TABLE _ayat_bak")
        con.execute("DROP TABLE _exc_bak")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.execute("PRAGMA foreign_keys=ON")


def main():
    no_backup = "--no-backup" in sys.argv
    con = rw_connect()
    before = root_fingerprint(con)
    if not no_backup:
        con.close()
        backup_db()
        con = rw_connect()
    upgraded = False
    if _needs_upgrade(con):
        upgrade_schema(con)
        upgraded = True
    con.executescript(DDL)
    con.commit()
    save_fingerprint(con, note=f"migrate_root_senses {date.today().isoformat()}")
    after = root_fingerprint(con)
    tables = [
        r[0]
        for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
            "('root_senses','root_sense_ayat','root_sense_exceptions') ORDER BY name"
        )
    ]
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    counts = {
        "root_senses": con.execute("SELECT COUNT(*) FROM root_senses").fetchone()[0],
        "root_sense_ayat": con.execute("SELECT COUNT(*) FROM root_sense_ayat").fetchone()[0],
        "root_sense_exceptions": con.execute(
            "SELECT COUNT(*) FROM root_sense_exceptions"
        ).fetchone()[0],
    }
    print("UPGRADED_SCHEMA", upgraded)
    print("TABLES", tables)
    print("COUNTS", counts)
    print("FK_CHECK", "ok" if not fk else fk[:5])
    print("ROOT_AI_SUMMARY_SHA256", before)
    print("ROOT_AI_SUMMARY_UNCHANGED", before == after)
    print("DB_BYTES", DB.stat().st_size)
    con.close()
    if before != after:
        print("FAIL fingerprint changed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
