#!/usr/bin/env python3
"""
Stage A1: تطبيق تصحيحات الجذور على قاعدة البيانات.

يقرأ `data/root_corrections.csv` (ناتج `resolve_roots.py`) ويطبّقها على
`data/quran_words.db`:

  1. `roots.root`            — كتابة الجذر الصحيحة (أمن، أخر، أخذ، …)
  2. `masadir.root`          — عمود الجذر في جدول المصادر
  3. `derivatives.root`      — عمود الجذر في جدول المشتقات
  4. `derivatives` (source='pattern') — توليد المشتقات المولّدة للأجذور
     المتأثّرة من الجذر الجديد (المشتقات المنصوص عليها من القرآن لا تُمَس)
  5. `root_meanings`         — إعادة بنائها من المعجم على الجذور المصحّحة
     (المعاني السابقة كانت مربوطة بجذور أخرى: «أمن» كان يأخذ معاني «يمن»)
  6. `root_glosses`          — تُحذف لتُعاد بناؤها من المعاني الجديدة

كل عملية داخل معاملة واحدة، مع نسخة احتياطية قبل التنفيذ.

الاستعمال:
  python3 scripts/apply_root_corrections.py --dry-run    # معاينة
  python3 scripts/apply_root_corrections.py             # تنفيذ
"""

import argparse
import collections
import csv
import json
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "quran_words.db"
CSV_PATH = BASE_DIR / "data" / "root_corrections.csv"
LEXICON_PATH = BASE_DIR / "data" / "arabic_roots.json"
BACKUP_DIR = BASE_DIR / "data" / "backups"

# ترتيب المعاجم (نفس أولوية resolve_roots.py)
BOOK_RANK = {
    "المفردات في غريب القرآن للراغب الأصفهاني": 8,
    "لسان العرب لابن منظور": 7,
    "تاج اللغة وصِحاح العربية للجوهري": 7,
    "المحكم والمحيط الأعظم لابن سيده الأندلسي": 6,
    "كتاب العين للخليل بن أحمد الفراهيدي": 6,
    "القاموس المحيط للفيروزآبادي": 5,
    "تاج العروس لمرتضى الزبيدي": 5,
    "أساس البلاغة للزمخشري": 4,
    "المعجم العربي الإنجليزي": 1,
}
TASHKEEL = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
HAS_TASHKEEL = re.compile("[\u064B-\u0652\u0653-\u0655\u0670\u06D6-\u06ED]")
_ALEF_TR = str.maketrans({c: "ا" for c in "اأإآٱٰ"})


def signature(text):
    s = TASHKEEL.sub("", text or "").replace("ـ", "").translate(_ALEF_TR)
    return s.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه")


def normalize_root(text):
    """يوحّد صور الهمزة/الألف كما يفعل سكربت بناء المشتقات."""
    return _norm_root(text)


# ---------------------------------------------------------------------------
# 1) قراءة خريطة التصحيح وربطها بـ root_id
# ---------------------------------------------------------------------------
def load_corrections():
    if not CSV_PATH.exists():
        sys.exit(f"لا يوجد {CSV_PATH} — شغّل resolve_roots.py أولاً")
    with open(CSV_PATH, encoding="utf-8") as f:
        return {r["raw_root"]: r["corrected_root"] for r in csv.DictReader(f)}


def load_root_ids(conn):
    """{raw_root_qac: root_id} من segments (مرجع التوزيع الحقيقي)."""
    out = {}
    for rid, seg in conn.execute(
        "SELECT root_id, segments FROM word_morphology "
        "WHERE segments IS NOT NULL AND root_id IS NOT NULL"
    ):
        for part in json.loads(seg):
            feats = part.get("features") or {}
            if "root" in feats:
                out.setdefault(feats["root"], rid)
                break
    return out


# ---------------------------------------------------------------------------
# 2) معاني الجذور من المعجم
# ---------------------------------------------------------------------------
def build_meanings(corrected):
    """{root_text: [(definition, book, url), …]} بأولوية المعاجم."""
    lexicon = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    exact, by_sig = {}, collections.defaultdict(list)
    for head, entries in lexicon.items():
        if not head or HAS_TASHKEEL.search(head):
            continue
        rank = max((BOOK_RANK.get(e.get("book_name", ""), 0) for e in entries), default=0)
        exact.setdefault(head, []).extend(entries)
        by_sig[signature(head)].append((rank, head, entries))

    def best(sig):
        cands = by_sig.get(sig)
        if not cands:
            return []
        cands.sort(key=lambda t: (-t[0], len(t[1]), t[1]))
        return cands[0][2]

    out = {}
    for root, entries in exact.items():
        out.setdefault(root, []).extend(entries)
    for root in corrected:
        if root in out:
            continue
        picked = best(signature(root))
        if picked:
            out[root] = list(picked)
    return out


# ---------------------------------------------------------------------------
# 3) توليد المشتقات المولّدة (بنفس منطق build_masadir_derivatives.py)
# ---------------------------------------------------------------------------
DERIVATIVE_PATTERNS = [
    ("فاعل", "اسم فاعل", "N"),
    ("فاعلة", "اسم فاعل مؤنث", "N"),
    ("مفعول", "اسم مفعول", "N"),
    ("مفعولة", "اسم مفعول مؤنث", "N"),
    ("فعّال", "صيغة مبالغة", "ADJ"),
    ("فعول", "صيغة مبالغة", "ADJ"),
    ("فعيل", "صفة مشبهة/مبالغة", "ADJ"),
    ("مِفعال", "صيغة مبالغة/آلة", "N"),
    ("مِفعلة", "اسم آلة", "N"),
    ("مَفْعَلة", "اسم مكان", "N"),
    ("مَفْعِل", "اسم مكان/زمان", "N"),
    ("أفعل", "اسم تفضيل", "ADJ"),
    ("فُعلى", "اسم تفضيل مؤنث", "ADJ"),
    ("فِعلة", "اسم مرة/هيئة", "N"),
    ("فُعّال", "جمع/مبالغة", "N"),
    ("أفعال", "جمع تكسير", "N"),
    ("فُعول", "جمع تكسير", "N"),
    ("فِعال", "جمع تكسير/مصدر", "N"),
    ("فَعَلة", "جمع تكسير", "N"),
]
KEEP_ALWAYS = {"فاعل", "مفعول", "فعّال", "فعيل"}
KEEP_WEAK = {"فاعل", "مفعول", "فعيل", "أفعل", "مِفعال"}


# نستورد مولّد الأوزان من سكربت البناء الأصلي (مصدر الحقيقة الوحيد)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_masadir_derivatives import (  # noqa: E402
    DERIVATIVE_PATTERNS as _FULL_PATTERNS,
    is_weak_root,
    normalize_root as _norm_root,
    render_plain_pattern,
    strip_diacritics,
)

DERIVATIVE_PATTERNS = [(p, d, pos) for p, d, pos, *_ in _FULL_PATTERNS]
KEEP_ALWAYS = {"فاعل", "مفعول", "فعّال", "فعيل"}
KEEP_WEAK = {"فاعل", "مفعول", "فعيل", "أفعل", "مِفعال"}


# ---------------------------------------------------------------------------
# PUBLIC API: apply_corrections
# ---------------------------------------------------------------------------
def apply_corrections(dry_run=True, rebuild_derivatives=True, all_derivatives=False):
    corrections = load_corrections()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if not dry_run:
        BACKUP_DIR.mkdir(exist_ok=True)
        backup = BACKUP_DIR / f"quran_words-{stamp}.db"
        shutil.copy2(DB_PATH, backup)
        print(f"نسخة احتياطية: {backup}")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys=OFF")
    c = conn.cursor()

    root_ids = load_root_ids(c)
    current = dict(c.execute("SELECT id, root FROM roots"))
    target = {rid: corrections[raw] for raw, rid in root_ids.items() if raw in corrections}
    changed = {rid: root for rid, root in target.items() if current.get(rid) != root}
    print(f"جذور تتغيّر: {len(changed)} من {len(root_ids)}")
    collisions = [r for r in target.values() if
                  sum(1 for v in target.values() if v == r) > 1]
    if collisions:
        sys.exit(f"تصادم في الأسماء الجديدة: {collections.Counter(collisions)}")

    # --- 1) roots.root (على مرحلتين لتفادي تصادم UNIQUE أثناء التبديل) ---
    c.executemany("UPDATE roots SET root=? WHERE id=?",
                  [(f"\u00a7\u79f1{rid}", rid) for rid in changed])
    c.executemany("UPDATE roots SET root=? WHERE id=?",
                  [(root, rid) for rid, root in changed.items()])
    print(f"roots.root: {len(changed)} صفاً")

    # --- 2,3) أعمدة الجذر في المصادر والمشتقات ---
    for table in ("masadir", "derivatives"):
        m = 0
        for rid, new_root in changed.items():
            cur = c.execute(f"UPDATE {table} SET root=? WHERE root_id=?", (new_root, rid))
            m += cur.rowcount
        m = c.rowcount if m == 0 else m
        print(f"{table}.root: {m} صفاً")

    # --- 4) إعادة توليد المشتقات المولّدة للأجذور المتأثّرة ---
    if rebuild_derivatives:
        # كل الجذور (لا المتأثّرة فقط): بعض المشتقات المولّدة قديمة،
        # وُلِّدت في مرحلة سابقة حين كان الجذر المخزَّن محرَّفاً
        targets = (dict(current) if all_derivatives else changed)
        word_plain = collections.defaultdict(list)
        for wid, plain in c.execute("SELECT id, text_plain FROM words WHERE text_plain IS NOT NULL"):
            word_plain[normalize_root(plain)].append(wid)
        deleted = inserted = 0
        for rid, new_root in targets.items():
            cur = c.execute("DELETE FROM derivatives WHERE root_id=? AND source='pattern'", (rid,))
            deleted += cur.rowcount
            root_plain = normalize_root(new_root)
            if not (2 <= len(root_plain) <= 5):
                continue
            for pat, dtype, pos in DERIVATIVE_PATTERNS:
                form_plain = render_plain_pattern(root_plain, strip_diacritics(pat))
                if not form_plain or len(form_plain) < 2:
                    continue
                is_quranic = 1 if form_plain in word_plain else 0
                example = word_plain[form_plain][0] if is_quranic else None
                if pat not in KEEP_ALWAYS and not is_quranic:
                    if is_weak_root(root_plain):
                        continue
                    if pat not in KEEP_WEAK:
                        continue
                c.execute(
                    """INSERT INTO derivatives
                       (root_id, root, pattern, derivative_type, form_ar, form_plain,
                        pos, is_quranic, camel_valid, example_word_id, source)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (rid, new_root, pat, dtype, form_plain, form_plain, pos,
                     is_quranic, 0, example,
                     "quran+pattern" if is_quranic else "pattern"),
                )
                inserted += 1
        print(f"derivatives: حُذف {deleted} · أُعيد توليد {inserted}")

    # --- 4b) إعادة ربط word_morphology.root_id بالجذر الصحيح ---
    # الخريطة تُبنى من QAC مباشرةً: كل صفmorphology يحمل جذره الخام داخل
    # segments، وربطه القديم كان قد خلط جذرين في root_id واحد (بُني/أَمَّم).
    correct_ids = {}
    for raw, rid in root_ids.items():
        if raw in corrections:
            correct_ids[raw] = rid
    updated = 0
    for wid, seg, rid in c.execute(
        "SELECT id, segments, root_id FROM word_morphology WHERE segments IS NOT NULL"
    ).fetchall():
        raw = None
        for part in json.loads(seg):
            feats = part.get("features") or {}
            if "root" in feats:
                raw = feats["root"]
                break
        want = correct_ids.get(raw)
        if want is not None and want != rid:
            c.execute("UPDATE word_morphology SET root_id=? WHERE id=?", (want, wid))
            updated += 1
    print(f"word_morphology.root_id: أُعيد ربط {updated} صفاً")

    # --- 5) root_meanings من المعجم على الجذور المصحّحة ---
    all_roots = dict(c.execute("SELECT id, root FROM roots").fetchall())
    meanings = build_meanings(sorted(set(all_roots.values())))
    c.execute("DELETE FROM root_meanings")
    rows = []
    for rid, root in all_roots.items():
        for e in meanings.get(root, []):
            rows.append((rid, e.get("definition"), e.get("book_name"), e.get("url")))
    c.executemany(
        "INSERT INTO root_meanings (root_id, definition, book_name, source_url) "
        "VALUES (?,?,?,?)", rows)
    n_with = len({r[0] for r in rows})
    print(f"root_meanings: {len(rows)} معنى لـ {n_with} جذراً "
          f"من أصل {len(all_roots)}")

    # --- 6) glosses تُبنى من جديد ---
    c.execute("DELETE FROM root_glosses")
    print("root_glosses: أُفرغت (ستُعاد بناؤها بـ build_root_glosses.py)")

    if dry_run:
        conn.rollback()
        print("\n[dry-run] لم يُكتب شيء")
    else:
        conn.commit()
        print("\nتم الحفظ.")
    conn.close()
    return {"roots_changed": len(changed), "meanings": len(rows),
            "roots_with_meanings": n_with, "roots_total": len(all_roots)}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-derivatives", action="store_true",
                    help="تخطّي إعادة توليد المشتقات")
    ap.add_argument("--all-derivatives", action="store_true",
                    help="إعادة توليد مشتقات كل الجذور لا المتأثّرة فقط")
    ns = ap.parse_args()
    apply_corrections(ns.dry_run, not ns.no_derivatives, ns.all_derivatives)


if __name__ == "__main__":
    main()
