#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحصُ شوائب المتن النشط (3.0): حروفٌ لاتينية أو غيرُ عربية، وعلاماتُ القوالب.

    python3 scripts/scan_artifacts.py [root ...]
بلا معطيات: يفحص كلَّ الجذورِ التي في `build/payloads/`.

الأقسام المفحوصة هي الثلاثة النشطة وحدها: hissi, tatawwur, furuq.
لا يكتب شيئًا؛ يطبع قائمةَ المخالفات ويخرج 1 إن وُجدت.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# محارفُ عربية مقبولة (حروف + تشكيل + علامات + أرقام + ترقيم)
ARABIC_LETTERS = set("ءآأؤإئابةتثجحخدذرزسشصضطظعغفقكلمنهوي")
DIACRITICS = set("ًٌٍَُِّْٰٕٓٔ")
PUNCT = set(" \t\n\r،؛؟!«»()[]{}:;.,-–—_=+*&%$#@/\\|\"'`~^<>…()﴿﴾")
DIGITS = set("0123456789٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")

LATIN_RE = re.compile(r"[A-Za-z]{2,}")
TEMPLATE_PHRASES = [
    "كلمة تدل على",
    "حركة فيزيائية مشاهدة ملموسة",
    "وقوعه العيني في موضعه",
    "أثر حسي مشاهد",
    "التصور بلا وقوع",
    "في جنسه المقصود",
    "كل ما ثبت في موضعه",
    "أذكر نص المقاييس على تعددهما",
    "موضعه المشاهد المذكور",
    "كل ما جرى على هذا الوقوع العيني",
]
# استثناءات: ما ليس حرفًا عربيًّا بل ترقيمًا أو علاماتٍ مقبولة
ALLOWED = ARABIC_LETTERS | DIACRITICS | PUNCT | DIGITS

# §7: ألفاظٌ يُحظر أن تتصدَّر بها الفقرةُ الافتتاحيةُ من الحسيّ
SEC7_OPENING_BAN = ["ابتلاء", "محنه", "حصه", "نصيب", "ترتيل", "اعراض", "جور"]


def _norm(t):
    return "".join(c for c in (t or "") if c not in DIACRITICS).replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")


def opening_ban(hissi):
    """اللفظُ الممنوعُ في الجملةِ الافتتاحيةِ من السطر الأول."""
    lines = [l.strip() for l in (hissi or "").splitlines() if l.strip()]
    if not lines:
        return []
    n = _norm(lines[0])
    cut = len(n)
    for m in ("الناتج عن", "الناتجه عن", "بخلاف"):
        i = n.find(_norm(m))
        if i != -1:
            cut = min(cut, i)
    opening = n[:cut]
    return [w for w in SEC7_OPENING_BAN if _norm(w) in opening]


def scan_text(text):
    """يُعيد (شوائبُ لاتينية، محارفُ خارجَ العربية)."""
    latin = sorted(set(LATIN_RE.findall(text or "")))
    outside = {}
    for ch in text or "":
        if ch in ALLOWED:
            continue
        if "\u0600" <= ch <= "\u06FF" or "\u0750" <= ch <= "\u077F":
            continue
        if "\uFB50" <= ch <= "\uFDFF" or "\uFE70" <= ch <= "\uFEFF":
            continue
        outside[ch] = outside.get(ch, 0) + 1
    return latin, outside


def main():
    args = sys.argv[1:]
    if args:
        paths = []
        for r in args:
            p = BASE / "build" / "payloads" / (r + ".json")
            if p.exists():
                paths.append((r, p))
            else:
                print("NO PAYLOAD %s" % r, flush=True)
    else:
        paths = [(p.stem, p) for p in sorted((BASE / "build" / "payloads").glob("*.json"))]
    bad = 0
    for root, p in paths:
        d = json.load(open(p, encoding="utf-8"))
        blob = " ".join(d.get(k, "") for k in ("hissi", "tatawwur", "furuq"))
        latin, outside = scan_text(blob)
        tmpl = [t for t in TEMPLATE_PHRASES if t in blob]
        first = (d.get("hissi") or "").split("\n")[0]
        ftmpl = [t for t in TEMPLATE_PHRASES if t in first]
        ban = opening_ban(d.get("hissi"))
        if ban:
            bad += 1
            print("### %s" % root)
            print("   sec7-opening-ban: %s" % ban)
        if latin or outside or tmpl or ftmpl:
            bad += 1
            print("### %s" % root)
            if latin:
                print("   latin: %s" % latin)
            if outside:
                print("   outside-arabic: %s" % {
                    k: (v, unicodedata.name(k, "?")) for k, v in outside.items()})
            if tmpl:
                print("   template: %s" % tmpl)
            for ch in outside:
                i = blob.find(ch)
                print("      ...%s..." % blob[max(0, i - 70):i + 70].replace("\n", " "))
    print("SCANNED %d payloads, %d with findings" % (len(paths), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
