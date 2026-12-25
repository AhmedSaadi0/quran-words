#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تنظيفُ المتن النشط من الشوائب اللاتينية والفنية (§10 في 3.0).

المشكلة: نصوصُ النسخ 2.3 الآلية أودعت في المتن العربي أسماءَ جداولِ القاعدة
وشيفراتِ مدونةِ ليدز وكلماتٍ إنجليزيةً دخيلةً، مثل:
  (DB:masadir) · جدول word_morphology · جدول derivatives · ملف data/sources
  حزمة الأدلة: verses · وتثبت المدونة الشفرة **qsm** · pace · seams · beyond

وهذه شوائبُ نصّيةٌ تُخرِج المتنَ عن شرطِ «لا نصَّ غيرَ عربيٍّ في المتن».

الوظيفة: `clean(text)` ⇒ (النصُّ المنقَّى، عددُ المواضعِ المُنقَّاة).
الاستعمال من داخل مولّدات الحمولة: `from clean_non_arabic import clean`.
"""

import re

# ── قواعدٌ آليةٌ آمنة (حذفُ مُعرِّفاتٍ فنيةّ أو تبديلُها بعبارةٍ عربية) ──
RULES = [
    # 1) مساراتُ الملفات (قبل قواعدِ الكلماتِ المُفرَدة)
    (re.compile(r"data/sources"), "ملفُّ المصادرِ"),
    (re.compile(r"data/roots"), "ملفُّ أرشيفِ الجذورِ"),
    (re.compile(r"\bsources\b"), "المصادر"),
    # 2) أقواسُ DB واسماءُ الجداولِ فيها
    (re.compile(r"\s*\(\s*DB\s*:[^()]*\)"), ""),
    (re.compile(r"\(\s*DB\s*:[^()]*\)"), ""),
    (
        re.compile(
            r"\s*\(\s*(?:masadir|derivatives|verses|word_morphology|meanings|occurrences)\s*\)"
        ),
        "",
    ),
    # 3) بادئةُ DB بلا قوسين
    (re.compile(r"DB\s*:\s*word_morphology"), "جدولُ مواضعِ الجذرِ في القرآنِ"),
    (re.compile(r"DB\s*:\s*[A-Za-z_]+"), "جدولُ المصادرِ"),
    # 4) «جدول X» و«جدولا X» ⇒ عربيّ
    (
        re.compile(r"جدول(?:ا|اً|ي|ين)?\s+المصادر\s+و\s*المشتقات"),
        "جدولَا المصادرِ والمشتقاتِ",
    ),
    (
        re.compile(r"جدول(?:ا|اً|ي|ين)?\s+masadir\s+و\s*derivatives"),
        "جدولَا المصادرِ والمشتقاتِ",
    ),
    (
        re.compile(r"جدول(?:ا|اً|ي|ين)?\s+المصادر\s+و\s*derivatives"),
        "جدولَا المصادرِ والمشتقاتِ",
    ),
    (re.compile(r"جدول\s+المشتقات\s+derivatives"), "جدولُ المشتقاتِ"),
    (re.compile(r"جدول\s+word_morphology"), "جدولُ مواضعِ الجذرِ في القرآنِ"),
    (re.compile(r"جدول\s+derivatives"), "جدولُ المشتقاتِ"),
    (re.compile(r"جدول\s+masadir"), "جدولُ المصادرِ المعجميةِ"),
    (re.compile(r"جدول\s+verses"), "جدولُ المواضعِ القرآنيةِ"),
    (re.compile(r"جدول\s+meanings"), "جدولُ المعاني"),
    (re.compile(r"جدول\s+occurrences"), "جدولُ المواضعِ"),
    # 5) أسماءُ الجداولِ مجرَّدةً (مع أو без «و»/«ال» السابقة)
    (re.compile(r"(?<![A-Za-z])(?:ال)?masadir\b"), "المصادر"),
    (re.compile(r"(?<![A-Za-z])(?:ال)?derivatives\b"), "المشتقات"),
    (re.compile(r"(?<![A-Za-z])(?:ال)?verses\b"), "المواضع"),
    (re.compile(r"(?<![A-Za-z])(?:ال)?meanings\b"), "المعاني"),
    (re.compile(r"(?<![A-Za-z])(?:ال)?occurrences\b"), "المواضع"),
    (
        re.compile(r"(?<![A-Za-z])(?:ال)?word_morphology\b"),
        "جدولُ مواضعِ الجذرِ في القرآنِ",
    ),
    # 6) شيفراتُ مدونةِ ليدز
    (re.compile(r"بِ?شَ?فَرَة\s*الجَذرِ?\s*[A-Za-z0-9$]+"), "بشفرةِ الجذرِ"),
    (re.compile(r"الشفرة\s+[A-Za-z0-9$]+"), "الشفرةَ الجذريةَ"),
    (re.compile(r"الشفرةِ\s+[A-Za-z0-9$]+"), "الشفرةِ الجذريةِ"),
    (re.compile(r"الرمز\s+[A-Za-z0-9$]+"), "الرمزَ الجذريَّ"),
    (
        re.compile(r"وتثبت المدونة الشفرة\s*\*\*[A-Za-z0-9$*]+\*\*\s*في"),
        "وتثبت مدونةُ ليدزَ في",
    ),
    (re.compile(r"الشفرة\s*\*\*[A-Za-z0-9$*]+\*\*"), "الشفرةَ الجذريةَ"),
    (re.compile(r"الشفرة\s+الجذرية\s*\*\*[A-Za-z0-9$*]+\*\*"), "الشفرةَ الجذريةَ"),
    # 7) أوامرُ البحث
    (re.compile(r"\(?\s*grep\s+-c\s+[^)]*\)?"), ""),
    # 8) شيفراتُ ليدز الجذريةُ (صورُها الأخيرة)
    (re.compile(r"ROOT\s*:[A-Za-z0-9$]+"), ""),
    (re.compile(r"(?:بِ)?شفرة(?:ة)?\s+الجَذرِ?\s+[A-Za-z0-9$]+"), "شفرةِ الجذرِ"),
    (
        re.compile(r"الشفرة\s+الصرفية\s+للجذر\s+في\s+المدونة\s+[A-Za-z0-9$]+"),
        "الشفرةُ الصرفيةُ للجذرِ في المدونةِ",
    ),
    (
        re.compile(r"الشفرة\s+الصرفيةِ?\s+للجذرِ?\s*(?:في\s+المدونة\s*)?[A-Za-z0-9$]+"),
        "الشفرةُ الصرفيةُ للجذرِ",
    ),
    (
        re.compile(r"الشفرةُ?\s+الجذرية\s+في\s+المدونة\s+[A-Za-z0-9$]+"),
        "الشفرةُ الجذريةُ في المدونةِ",
    ),
    (re.compile(r"شفرتها\s+في\s+المدونة\s+[A-Za-z0-9$]+"), "شفرتُها في المدونةِ"),
    (re.compile(r"\bOccurrences\b"), "المواضع"),
    # 9) شيفراتُ ليدز (بلا تشكيلٍ في النمط)
    (
        re.compile(
            r"(?:بِ)?شفرة(?:ة)?\s+(?:الجذرِ?|الصرفيةِ?|الجذريةِ?)\s+(?:في\s+المدونة\s+)?[A-Za-z0-9$]+"
        ),
        "شفرةِ الجذرِ",
    ),
    (
        re.compile(
            r"الشفرة\s+(?:الصرفيةِ?|الجذريةِ?)\s+(?:للجذرِ?\s*)?(?:في\s+المدونة\s*)?[A-Za-z0-9$]+"
        ),
        "الشفرةُ الصرفيةُ للجذرِ",
    ),
    (re.compile(r"شفرتها\s+في\s+المدونة\s+[A-Za-z0-9$]+"), "شفرتُها في المدونةِ"),
    (re.compile(r"بشفرةِ?\s+الجذرِ?\s+[A-Za-z0-9$]+"), "بشفرةِ الجذرِ"),
    # 10) مفرداتٌ إنجليزيةٌ دخيلة
    (re.compile(r"\bpace\b"), "مَشى"),
    (re.compile(r"\bseams\b"), "لا تُفصَلُ"),
    (re.compile(r"\bbeyond\b"), "بمعنًى"),
    (re.compile(r"\bword\b"), "لفظ"),
]


_BACKTICK_CODE_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_:."
)


def _strip_backtick_latin(text):
    out = []
    i = 0
    n = len(text)
    changed = False
    while i < n:
        if text[i].isspace() or text[i] == "`":
            j = i
            if text[i].isspace():
                while j < n and text[j].isspace():
                    j += 1
            if j < n and text[j] == "`":
                k = j + 1
                while k < n and text[k] in _BACKTICK_CODE_CHARS:
                    k += 1
                if k > j + 1 and k < n and text[k] == "`":
                    m = k + 1
                    while m < n and text[m].isspace():
                        m += 1
                    out.append(" ")
                    changed = True
                    i = m
                    continue
        out.append(text[i])
        i += 1
    return "".join(out), changed


def clean(text):
    """يعيد (نصًّا منقَّى، عددَ المواضع التي استُبدلت)."""
    if not text:
        return text, 0
    out = text
    hits = 0
    for rx, rep in RULES:
        out, n = rx.subn(rep, out)
        hits += n
    # 7) بقايا Latin مفردة بين قوسينٍ لاتينيّين أو مفرداتٍ لاتينية
    out2, changed = _strip_backtick_latin(out)
    if changed:
        hits += 1
        out = out2
    return out, hits


def latin_left(text):
    """المحارفُ اللاتينيةُ الباقية بعد التنظيف (لفحصِها يدويًّا)."""
    found = {}
    for ch in text or "":
        if ch.isascii() and ch.isalpha():
            found[ch] = found.get(ch, 0) + 1
    return found


if __name__ == "__main__":
    import sqlite3
    import sys
    from pathlib import Path

    BASE = Path(__file__).resolve().parent.parent
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT r.root, s.* FROM root_ai_summary s JOIN roots r ON r.id=s.root_id"
    ).fetchall()
    total_hits = 0
    left = []
    for r in rows:
        blob = " ".join((r[k] or "") for k in ("hissi", "tatawwur", "furuq"))
        c, h = clean(blob)
        total_hits += h
        rem = latin_left(c)
        if rem:
            left.append((r["root"], rem))
    print("ROOTS scanned: %d" % len(rows))
    print("mechanical replacements: %d" % total_hits)
    print("roots with Latin left after cleaning: %d" % len(left))
    for root, rem in left[:40]:
        print("   %-8s %s" % (root, "".join(sorted(rem))))
