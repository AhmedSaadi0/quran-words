#!/usr/bin/env python3
"""
Stage L: تصحيح كتابة اللمّات العربية (lemma_ar) في جدول `lemmas`.

نفس علة الجذور: اللمّات مبنيّة من Buckwalter بخريطة خاطئة (`"A": "ى` في
build_morphology.py)، فصارت:

    أَمَنَ   →  ءَىمَنَ        مَا → مَى
    آمَنَ    →  آىمَنَ        لا → لَى
    أَخِرٌ   →  ىخِرٌ        أَكَلَ → ءَكَلَ

هنا نصلح الإملاء فقط (همزة/ألف/ياء) بمطابقة اللمّة على الكلمات القرآنية
الحاملة لها (صفوف الحروف لا حروفها)، فنقرأ الهمزة من السياق:

    أوتوا  →  أَتَى   (همزة قطع)      إنى  →  أَنَى   (ألف مقصورة)

ملاحظة: تبقى صيغة QAC للأفعال المعتلّة اللّينة فيها الألفُ السابعة
(«ضَالَلَ» بدل «ضَلَلَ») — مسألة منفصلة خارج نطاق هذا التصحيح.

الاستعمال:
  python3 scripts/fix_lemmas.py --dry-run --limit 15
  python3 scripts/fix_lemmas.py
"""

import argparse
import collections
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "quran_words.db"

_spec = importlib.util.spec_from_file_location(
    "resolve_roots", Path(__file__).resolve().parent / "resolve_roots.py")
_rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rr)

BW_CONSONANT = _rr.BW_CONSONANT
AMBIGUOUS = _rr.AMBIGUOUS_VARIANTS
char_class = _rr.char_class
strip_tashkeel = _rr.strip_tashkeel
word_letters = _rr.word_letters


BW_VOWEL = {"a": "\u064E", "u": "\u064F", "i": "\u0650", "~": "\u0651",
            "^": "\u0652", "o": "\u064B", "F": "\u064B", "N": "\u064C",
            "K": "\u064D", "`": "\u0670"}


ALEF_FAMILY = set(_rr.ALEF_LIKE)


def lemma_tokens(lemma_bw):
    """[(حرف BW, مقابله العربي, حرفٌ ملتبس؟)] لكل محرف في اللمّة.

    همزةٌ مفردة تسبق ألفاً تُدمج فيه: 'aAmana (ءَ + أ) = أَمَنَ.
    """
    raw = []
    for ch in lemma_bw:
        if ch in BW_VOWEL:
            raw.append((ch, BW_VOWEL[ch], False))
        else:
            raw.append((ch, BW_CONSONANT.get(ch, ch), ch in AMBIGUOUS))
    out, skip_vowels = [], False
    for i, (ch, ar, amb) in enumerate(raw):
        if skip_vowels and ch in BW_VOWEL:
            continue                              # حركة الهمزة المحذوفة
        skip_vowels = False
        if ar == "\u0621":                       # همزة مفردة
            nxt = next((a for c2, a, _ in raw[i + 1:] if c2 not in BW_VOWEL), "")
            prv = next((a for c2, a, _ in reversed(out[:i]) if c2 not in BW_VOWEL), "")
            if nxt in ALEF_FAMILY and prv not in ALEF_FAMILY:
                skip_vowels = True               # همزة الألف المقلوبة + حركاتها
                continue
        out.append((ch, ar, amb))
    return out


def lemma_pattern(lemma_bw):
    """(النمط بصفوف الحروف، مواضع الحروف، خريطة لِّمّة)."""
    tokens = lemma_tokens(lemma_bw)
    return ("".join(char_class(ar) for _ch, ar, amb in tokens if amb or _ch not in BW_VOWEL),
            [i for i, (_c, _a, amb) in enumerate(tokens) if amb or _c not in BW_VOWEL],
            tokens)


def resolve_lemma(lemma_bw, word_forms):
    """الكتابة العربية لللمّة بأصوات الشواهد القرآنية (مع حفظ التشكيل)."""
    pattern, letter_idx, tokens = lemma_pattern(lemma_bw)
    n = len(letter_idx)
    votes = {i: collections.Counter() for i in range(n)}
    for w in word_forms:
        letters = word_letters(w)
        if len(letters) < n:
            continue
        wclass = "".join(char_class(c) for c in letters)
        for j in range(len(wclass)):
            if wclass[j] != pattern[0]:
                continue
            matched = -1
            for i in range(n):
                if j + i >= len(wclass):
                    break
                wc = wclass[j + i]
                if tokens[letter_idx[i]][2]:              # حرف ملتبس
                    if wc != pattern[i] and wc != "ء":
                        break
                elif wc != pattern[i]:
                    break
                if i in (0, n - 1) or wc != pattern[i]:    # مواضع ملتبسة ومطابقة
                    seen = letters[j + i]
                    if seen == "\u0627" and j + i > 0 and letters[j + i - 1] == "\u0621":
                        seen = "\u0623"                  # ءا = أ  (ءَاخِر)
                    votes[i][seen] += 1
                matched = i
            if matched + 1 >= min(2, n):
                break                                       # أول مطابقة كافية
    out = []
    for k, (ch, ar, amb) in enumerate(tokens):
        if amb:
            i = letter_idx.index(k)
            counter = votes.get(i)
            if counter:
                top, count = counter.most_common(1)[0]
                if count >= 2 or sum(counter.values()) <= 1:
                    ar = top
        out.append(ar)
    return "".join(out)


def load_lemma_words(conn):
    """{lemma_id: Counter of word forms}"""
    out = collections.defaultdict(collections.Counter)
    for lid, text in conn.execute(
        "SELECT wm.lemma_id, w.text FROM word_morphology wm "
        "JOIN word_ayah wa ON wa.id = wm.word_ayah_id "
        "JOIN words w ON w.id = wa.word_id WHERE wm.lemma_id IS NOT NULL"
    ):
        out[lid][text] += 1        # يُجرَّد داخل word_letters (يحفظ الهمزة)
    return out


def build_report(conn, limit=None):
    words = load_lemma_words(conn)
    rows = []
    for lid, lemma_bw, lemma_ar in conn.execute(
            "SELECT id, lemma_bw, lemma_ar FROM lemmas ORDER BY id"):
        forms = [w for w, _ in words.get(lid, collections.Counter()).most_common(40)]
        fixed = resolve_lemma(lemma_bw, forms)
        rows.append((lid, lemma_bw, lemma_ar, fixed, len(forms)))
        if limit and len(rows) >= limit:
            break
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, help="فحص عدد محدود فقط")
    ns = ap.parse_args()

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) if ns.dry_run else sqlite3.connect(DB_PATH)
    rows = build_report(conn, ns.limit)
    conn.close()

    esc = lambda s: s.encode("unicode_escape").decode()
    changed = [r for r in rows if r[2] != r[3]]
    print(f"لمّات: {len(rows)} · ستتغيّر: {len(changed)}")
    for lid, bw, old, new, nf in changed[:40]:
        print(f"  {esc(bw):16s} {esc(old):20s} → {esc(new):20s}  (كلمات: {nf})")
    if len(changed) > 40:
        print(f"  … و{len(changed) - 40} أخرى")

    if ns.dry_run:
        return
    conn = sqlite3.connect(DB_PATH)
    conn.executemany("UPDATE lemmas SET lemma_ar=? WHERE id=?",
                     [(new, lid) for lid, _bw, _old, new, _n in changed])
    conn.commit()
    conn.close()
    print(f"حُدِّثت {len(changed)} لمّة في جدول lemmas")


if __name__ == "__main__":
    main()
