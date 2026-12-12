#!/usr/bin/env python3
"""
Stage V: التحقق النهائي من تصحيح الجذور واللمّات والمعاني.

الفحوص المانعة:
  ١. سلامة جدول `roots`.
  ٢. عدم تصادم root_id بين صفوف QAC.
  ٣. أن يكون لكل جذر له معانٍ تعريفٌ يخصّه في `root_meanings`.
  ٤. اكتمال الحقول النشطة في `root_ai_summary`.
  ٥. عدم عودة أعمدة الملخص القديمة.

وتُطبع تحذيرات غير مانعة عن الجذور بلا مداخل معجمية،
وعدم تطابق root المنسوخ في `masadir`/`derivatives`، وتكرار المشتقات.

الاستعمال:
  python3 scripts/verify_roots_final.py
  python3 scripts/verify_roots_final.py --samples
"""

import argparse
import collections
import json
import re
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "quran_words.db"

TASHKEEL = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
ALEF_TR = str.maketrans({c: "ا" for c in "اأإآٱٰ"})
NON_ARABIC = re.compile(r"[^\u0621-\u064A]")
SUMMARY_COLUMNS = {
    "root_id",
    "hissi",
    "tatawwur",
    "furuq",
    "hissi_refs",
    "tatawwur_refs",
    "furuq_refs",
    "model",
    "generated_at",
}
LEGACY_SUMMARY_COLUMNS = {
    "summary_ar",
    "tashrih",
    "shabaka",
    "summary_refs",
    "tashrih_refs",
    "shabaka_refs",
}


def normalize(text):
    s = TASHKEEL.sub("", text or "").replace("ـ", "").translate(ALEF_TR)
    return s.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه")


def letters(text):
    return NON_ARABIC.sub("", normalize(text))


def contains_root(root, text):
    needle = letters(root)
    hay = letters(text)
    if not needle or not hay:
        return False
    if needle in hay:
        return True
    it = iter(hay)
    return all(ch in it for ch in needle)


def scalar(con, sql, params=()):
    row = con.execute(sql, params).fetchone()
    return row[0] if row else 0


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--samples", action="store_true", help="طباعة عينات")
    ns = ap.parse_args()

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    problems = collections.Counter()
    warnings = collections.Counter()
    details = []
    warn_details = []

    for root, n in con.execute(
        "SELECT root, COUNT(*) FROM roots GROUP BY root HAVING COUNT(*)>1"
    ):
        problems["duplicate_root"] += n
        details.append(f"جذر مكرّر: {root}")

    for (root,) in con.execute(
        "SELECT root FROM roots WHERE LENGTH(root) NOT IN (3,4)"
    ):
        problems["bad_length"] += 1
        details.append(f"طول غير متوقّع: {root}")

    for (root,) in con.execute("SELECT root FROM roots WHERE root GLOB '*[^ء-ي]*'"):
        problems["foreign_char"] += 1
        details.append(f"محرف غير عربي: {root}")

    skeleton = {}
    for rid, seg in con.execute(
        "SELECT root_id, segments FROM word_morphology "
        "WHERE segments IS NOT NULL AND root_id IS NOT NULL"
    ):
        try:
            parts = json.loads(seg)
        except (TypeError, ValueError):
            problems["bad_segments"] += 1
            details.append(f"segments غير صالح: root_id={rid}")
            continue
        for part in parts:
            f = part.get("features") or {}
            if "root" in f:
                skeleton.setdefault(f["root"], set()).add(rid)
                break

    by_id = dict(con.execute("SELECT id, root FROM roots"))
    for raw, ids in skeleton.items():
        if len(ids) != 1:
            problems["root_id_collision"] += 1
            details.append(f"جذر خام على عدّة root_id: {raw} → {sorted(ids)}")

    samples = []
    for raw, ids in sorted(skeleton.items(), key=lambda kv: kv[0]):
        rid = next(iter(ids))
        root = by_id.get(rid)
        if not root:
            continue
        row = con.execute(
            """
            SELECT w.text, COUNT(*) c FROM word_morphology wm
            JOIN word_ayah wa ON wa.id=wm.word_ayah_id
            JOIN words w ON w.id=wa.word_id
            WHERE wm.root_id=? GROUP BY w.text ORDER BY c DESC LIMIT 1""",
            (rid,),
        ).fetchone()
        if row:
            samples.append((root, row[0], row[1]))

    for rid, root in con.execute("SELECT id, root FROM roots"):
        defs = [
            d or ""
            for (d,) in con.execute(
                "SELECT definition FROM root_meanings WHERE root_id=?", (rid,)
            )
        ]
        if not defs:
            warnings["no_lexicon_entry"] += 1
            warn_details.append(f"بلا مدخل معجمي: {root}")
        elif not any(contains_root(root, d[:180]) for d in defs):
            problems["meaning_not_own"] += 1
            details.append(f"لا معنى يخصّ الجذر: {root}")

    summary_cols = {row[1] for row in con.execute("PRAGMA table_info(root_ai_summary)")}
    legacy = sorted(LEGACY_SUMMARY_COLUMNS & summary_cols)
    if legacy:
        problems["legacy_summary_columns"] = len(legacy)
        details.append("أعمدة ملخص قديمة: " + ", ".join(legacy))
    missing_active = sorted(SUMMARY_COLUMNS - summary_cols)
    if missing_active:
        problems["summary_columns_missing"] = len(missing_active)
        details.append("أعمدة ملخص ناقصة: " + ", ".join(missing_active))
    empty_active = (
        scalar(
            con,
            "SELECT COUNT(*) FROM root_ai_summary WHERE "
            "TRIM(COALESCE(hissi,''))='' OR TRIM(COALESCE(tatawwur,''))='' "
            "OR TRIM(COALESCE(furuq,''))=''",
        )
        if not missing_active
        else 0
    )
    if empty_active:
        problems["empty_active_summary"] += empty_active
        details.append(f"ملخصات نشطة فارغة: {empty_active}")

    masadir_mismatch = scalar(
        con,
        "SELECT COUNT(*) FROM masadir m JOIN roots r ON r.id=m.root_id "
        "WHERE m.root != r.root",
    )
    if masadir_mismatch:
        warnings["masadir_root_mismatch"] = masadir_mismatch
        warn_details.append(f"masadir.root لا يطابق roots.root: {masadir_mismatch}")

    deriv_mismatch = scalar(
        con,
        "SELECT COUNT(*) FROM derivatives d JOIN roots r ON r.id=d.root_id "
        "WHERE d.root != r.root",
    )
    if deriv_mismatch:
        warnings["derivatives_root_mismatch"] = deriv_mismatch
        warn_details.append(f"derivatives.root لا يطابق roots.root: {deriv_mismatch}")

    deriv_cols = [
        r[1] for r in con.execute("PRAGMA table_info(derivatives)") if r[1] != "id"
    ]
    if deriv_cols:
        group = ",".join('"' + c + '"' for c in deriv_cols)
        dup_groups = scalar(
            con,
            f"SELECT COUNT(*) FROM (SELECT {group}, COUNT(*) n "
            f"FROM derivatives GROUP BY {group} HAVING n>1)",
        )
        if dup_groups:
            warnings["derivative_duplicate_group"] = dup_groups
            warn_details.append(f"مجموعات مشتقات مكررة: {dup_groups}")

    total_roots = con.execute("SELECT COUNT(*) FROM roots").fetchone()[0]
    with_meanings = scalar(con, "SELECT COUNT(DISTINCT root_id) FROM root_meanings")
    with_gloss = scalar(con, "SELECT COUNT(*) FROM root_glosses")
    with_summary = scalar(con, "SELECT COUNT(*) FROM root_ai_summary")
    linked = scalar(
        con,
        "SELECT COUNT(DISTINCT root_id) FROM word_morphology WHERE root_id IS NOT NULL",
    )
    latin_lemmas = scalar(
        con, "SELECT COUNT(*) FROM lemmas WHERE lemma_ar GLOB '*[A-Za-z]*'"
    )

    print("=" * 68)
    print("التحقق النهائي من الجذور")
    print("=" * 68)
    print(f"الجذور                    : {total_roots}")
    print(f"جذور مرتبطة بالآيات        : {linked}")
    print(f"لها معانٍ (root_meanings)  : {with_meanings}")
    print(f"لها معنًى مختصر (glosses)  : {with_gloss}")
    print(f"لها ملخّص ذكي             : {with_summary}")
    print(f"لمّات بها حروف لاتينية     : {latin_lemmas}")
    print("-" * 68)

    if warnings:
        print("تحذيرات غير مانعة:")
        for k, v in warnings.most_common():
            print(f"  ! {k}: {v}")
        for d in warn_details[:25]:
            print("   ·", d)

    if problems:
        print("أخطاء مانعة:")
        for k, v in problems.most_common():
            print(f"  ✗ {k}: {v}")
        for d in details[:40]:
            print("   ·", d)
        print("FAILED")
        con.close()
        return 1

    print("PASSED WITH WARNINGS" if warnings else "PASSED ✓")
    con.close()

    if ns.samples:
        print("\n=== عيّنات: الجذر · أكثر كلمة · المعنى ===")
        for root, word, count in sorted(samples, key=lambda t: -t[2])[:40]:
            print(f"  {root:8s} · {word:16s} ({count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
