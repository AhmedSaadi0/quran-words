#!/usr/bin/env python3
"""المسح الفروقي الموسع: python3 scripts/scan_furuq.py <root> [<root> ...]
يخرج JSON: {root: {titles, xrefs, pattern}} — ثلاث طبقات:
1) لفظ حرفي في أي طرف من العنوان. 2) توسع اشتقاقي (مشتقات جدولية + ضبابية).
3) إحالات تبادلية. الضبابية تسمح بإبدال الهمزة وتوسّط العلل وانهيار المضعّف.
"""

import json
import re
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
con = sqlite3.connect(BASE / "data" / "quran_words.db")
DIAC = set("ًٌٍَُِّْٰـ")


def norm(t):
    t = "".join(c for c in t if c not in DIAC)
    return re.sub(r"[أإآ]", "ا", t)


def load_titles(use_new=True):
    jp = BASE / "data" / "sources_json" / "furuq_salim_10414.json"
    if use_new and jp.exists():
        d = json.load(open(jp, encoding="utf-8-sig"))
        out = []
        for e in d["entries"]:
            nt = norm(e["title"])
            if "الفرق بين" in nt:
                out.append(nt[nt.index("الفرق بين") :][:70])
        return out
    old = (
        BASE / "data/sources/0395AbuHilalCaskari.FuruqLughawiyya.JK006960-ara1.txt"
    ).read_text(encoding="utf-8-sig")
    return re.findall(r"#\s*\|\s*الفرق بين[^\n]{0,80}", old)


USE_NEW = "--old" not in sys.argv
if "--old" in sys.argv:
    sys.argv.remove("--old")
FR = open(
    BASE / "data/sources/0395AbuHilalCaskari.FuruqLughawiyya.JK006960-ara1.txt",
    encoding="utf-8",
).read()
TITLES = load_titles(USE_NEW)
XREF_LINES = re.findall(r"[^\n]{0,50}انظر[^\n]{0,70}", FR)

HAMZA = "[أإآؤئ]"
WEAK = "[اوي]?"


def fuzzy(root):
    """نمط ضبابي: مقاعد الهمز + علل زائدة + انهيار المضعّف (ر بّ ← رب)."""
    parts = []
    prev = None
    for ch in root:
        if ch in "أإآؤئ":
            atom = HAMZA
        elif ch in "اوي":
            atom = "[" + ch + "اوي]"
        else:
            atom = re.escape(ch)
        if ch == prev and ch not in "اويأإآؤئ":
            atom = "(?:" + atom + ")?"  # المضعّف قد يظهر مرة واحدة (الربّ)
        parts.append(atom)
        prev = ch
    return WEAK.join(parts)


def scan(root):
    forms = {root}
    forms.update(
        x[0]
        for x in con.execute(
            "SELECT d.form_ar FROM derivatives d JOIN roots rt ON rt.id=d.root_id WHERE rt.root=?",
            (root,),
        )
    )
    forms.update(
        x[0]
        for x in con.execute(
            "SELECT m.masdar_ar FROM masadir m JOIN roots rt ON rt.id=m.root_id WHERE rt.root=?",
            (root,),
        )
    )
    lits = sorted({f for f in forms if f}, key=len, reverse=True)
    pat = fuzzy(root)
    titles, review, xrefs = [], [], []
    for t_ in TITLES:
        short = t_.strip("# |~")[:70]
        # المطابقة على متن العنوان بعد "الفرق بين" (لا على كلمة الفرق نفسها)
        body = t_.split("الفرق بين", 1)[-1]
        if any(f and f in body for f in lits):
            titles.append(short)  # مؤكد: لفظ الجذر أو مشتقاته في العنوان
        elif re.search(pat, norm(body)):
            review.append(short)  # مراجعة: مطابقة ضبابية فقط — تحقق دلالي إلزامي
    for x in XREF_LINES:
        if re.search(pat, x):
            xrefs.append(x.strip("# |~")[:100])
    return {
        "titles": sorted(set(titles)),
        "review": sorted(set(review)),
        "xrefs": sorted(set(xrefs))[:6],
        "pattern": pat,
        "n_forms": len(lits),
    }


if __name__ == "__main__":
    print(json.dumps({r: scan(r) for r in sys.argv[1:]}, ensure_ascii=False, indent=1))
