#!/usr/bin/env python3
"""دمج التحرير والتنوير في قاعدة البيانات: data/sources_raw/ibn_ashur_tanwir/*.json
-> جدول ibn_ashur_tafsir(surah, ayah, text, chars, source).

الاستعمال:
  python3 scripts/build_ibn_ashur_db.py [--db data/quran_words.db] [--drop]
"""

import argparse
import json
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SRC = BASE / "data" / "sources_raw" / "ibn_ashur_tanwir"
DB = (BASE / "data" / "quran_words.db").resolve()
SOURCE_TAG = "tafsir_api:ar-tafseer-tahrir-al-tanwir"

DDL = """
CREATE TABLE IF NOT EXISTS ibn_ashur_tafsir (
    surah  INTEGER NOT NULL,
    ayah   INTEGER NOT NULL,
    text   TEXT NOT NULL,
    chars  INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'tafsir_api:ar-tafseer-tahrir-al-tanwir',
    PRIMARY KEY (surah, ayah)
);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--drop", action="store_true")
    ns = ap.parse_args()
    if Path(ns.db).resolve() != DB:
        print(f"REFUSED unsupported --db path: {ns.db}", flush=True)
        return 2

    files = sorted(SRC.glob("surah_*.json"))
    assert len(files) == 114, f"expected 114 surah files, found {len(files)}"
    rows, empty = [], []
    for fp in files:
        for e in json.loads(fp.read_text(encoding="utf-8")):
            t = (e.get("text") or "").strip()
            if not t:
                empty.append((e.get("surah"), e.get("ayah")))
                continue
            rows.append((e["surah"], e["ayah"], t, len(t), SOURCE_TAG))

    con = sqlite3.connect(DB)
    cur = con.cursor()
    if ns.drop:
        cur.execute("DROP TABLE IF EXISTS ibn_ashur_tafsir")
    cur.executescript(DDL)
    cur.executemany(
        "INSERT OR REPLACE INTO ibn_ashur_tafsir(surah, ayah, text, chars, source)"
        " VALUES (?,?,?,?,?)",
        rows,
    )
    con.commit()

    n = cur.execute("SELECT COUNT(*) FROM ibn_ashur_tafsir").fetchone()[0]
    n_ayat = cur.execute("SELECT COUNT(*) FROM ayat").fetchone()[0]
    missing = cur.execute(
        """SELECT a.surah, a.ayah FROM ayat a
           LEFT JOIN ibn_ashur_tafsir t ON t.surah=a.surah AND t.ayah=a.ayah
           WHERE t.surah IS NULL"""
    ).fetchall()
    total_chars = cur.execute("SELECT SUM(chars) FROM ibn_ashur_tafsir").fetchone()[0]
    print(
        f"rows={n} ayat={n_ayat} empty={len(empty)} missing={len(missing)} total_chars={total_chars}"
    )
    if empty[:10]:
        print("  empty sample:", empty[:10])
    if missing[:10]:
        print("  missing sample:", missing[:10])
    # عينة رحم: البسملة
    r = cur.execute(
        "SELECT surah, ayah, SUBSTR(text,1,120) FROM ibn_ashur_tafsir WHERE surah=1 AND ayah=1"
    ).fetchone()
    print("  sample 1:1:", r)
    con.close()


if __name__ == "__main__":
    main()
