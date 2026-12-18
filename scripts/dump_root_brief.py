#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""".dump_root_brief — ملخّصٌ مُجمَع لكلّ ما يلزم لكتابةِ إصلاحٍ موجّه (3.0).

    python3 scripts/dump_root_brief.py <root> [<root> ...]

يطبع: نصَّ «المقاييس»، وأهمَّ المعاجم، والأقسامَ النشطة الثلاثة، والمراجع —
كلُّها مختصرةٌ بما يكفي للكتابة. لا يطبع summary_ar ولا الأقسام المعطَّلة.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
TXT = ["hissi", "tatawwur", "furuq"]
REF = ["hissi_refs", "tatawwur_refs", "furuq_refs"]


def brief(root, con):
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0] if cands else None
    if not p:
        print("=" * 100)
        print("### %s   !! لا أرشيف" % root)
        return
    d = json.load(open(p, encoding="utf-8-sig"))
    s = d.get("sources", {})
    row = con.execute(
        "SELECT r.root AS root_id, r.occurrences_count, s.* FROM roots r "
        "JOIN root_ai_summary s ON s.root_id=r.id WHERE r.root=?",
        (root,)).fetchone()
    print("=" * 100)
    print("### %s   (root_id=%s, occurrences=%s)  archive=%s" % (
        root, row["root_id"], row["occurrences_count"], p))
    mq = s.get("maqayis") or {}
    ents = mq if isinstance(mq, list) else (mq.get("entries") or [])
    for e in ents:
        print("MAQAYIS[%s]: %s" % (e.get("title"), re.sub(r"\s+", " ", e.get("text", ""))[:820]))
    if not ents:
        note = d.get("maqayis_note") or (mq.get("note") if isinstance(mq, dict) else "")
        print("MAQAYIS: !! لا مدخل%s" % (" — " + note if note else " — يلزم --maqayis-titles"))
    for m in s.get("root_meanings", [])[:8]:
        t = re.sub(r"\s+", " ", m.get("definition_cleaned") or m.get("definition") or "")
        print("  [%s] %s" % ((m.get("book_name") or "")[:28], t[:380]))
    print("  SOURCES: furuq=%s tafsir=%s ayat=%s raghib=%s" % (
        len(s.get("furuq", [])), len(s.get("ibn_ashur", [])), len(s.get("ayat", [])),
        sum(1 for m in s.get("root_meanings", [])
            if "مفردات" in (m.get("book_name") or ""))))
    lines = [x for x in (row["hissi"] or "").split("\n") if x.strip()]
    print("HISSI L0: %s" % (lines[0][:330] if lines else "!! فارغ"))
    for i, l in enumerate(lines[1:7], 1):
        print("   L%d: %s" % (i, l[:210]))
    for k in TXT[1:]:
        body = re.sub(r"\s+", " ", row[k] or "")
        print("%s (%d): %s" % (k.upper(), len(row[k] or ""), body[:420]))
    print("REFS: hissi=%s tatawwur=%s furuq=%s" % (
        row["hissi_refs"], row["tatawwur_refs"], row["furuq_refs"]))


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    for root in sys.argv[1:]:
        brief(root, con)


if __name__ == "__main__":
    main()
