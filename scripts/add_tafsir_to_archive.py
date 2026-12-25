#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""إضافةُ تفسيرِ ابنِ عاشور لآياتٍ مُشهَدةٍ إلى أرشيفِ جذرٍ قائمٍ (دون إعادة بناء الأرشيف).

    python3 scripts/add_tafsir_to_archive.py <root> <surah:ayah> [...]

الفائدة: استكمالُ الأرشيف (§8) حين يكون الأرشيفُ قائمًا فلا يصحّ إعادةُ جمعِه
بمُعرِّفاتٍ مُشهَدةٍ لا نعرفها، فيبقى ما جمعناه سليماً ويُضاف إليه الناقص.
"""
import json
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"


def main():
    if len(sys.argv) < 3:
        print("Usage: add_tafsir_to_archive.py <root> <surah:ayah> [...]", flush=True)
        return 2
    root = sys.argv[1]
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0] if cands else None
    if not p:
        print("NO ARCHIVE for %s" % root, flush=True)
        return 2
    d = json.load(open(p, encoding="utf-8-sig"))
    src = d.setdefault("sources", {})
    taf = src.setdefault("ibn_ashur", [])
    have = {(t["surah"], t["ayah"]) for t in taf if isinstance(t, dict)}
    con = sqlite3.connect(DB)
    added = 0
    for arg in sys.argv[2:]:
        s, a = (int(x) for x in arg.split(":"))
        if (s, a) in have:
            continue
        row = con.execute(
            "SELECT text FROM ibn_ashur_tafsir WHERE surah=? AND ayah=?", (s, a)
        ).fetchone()
        if not row:
            print("  no tafsir for %d:%d" % (s, a), flush=True)
            continue
        taf.append({"surah": s, "ayah": a, "text": row["text"]})
        added += 1
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ARCHIVE-UPDATED %s tafsir=%d (+%d)" % (p, len(taf), added), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
