#!/usr/bin/env python3
"""عرض أرشيف جذر في صورة مقروءة للمدقق اللغوي: python3 scripts/dump_root_archive.py <الجذر> [--full]"""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def load(root):
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0]
    return json.load(open(p, encoding="utf-8-sig"))


def main():
    root = sys.argv[1]
    full = "--full" in sys.argv
    d = load(root)
    s = d["sources"]
    print("=" * 30, "ARCHIVE", d["root"], "root_id=%s" % d["root_id"], "occ=%s" % d["occurrences_count"], "=" * 30)
    print("### root_meanings")
    for m in s["root_meanings"]:
        print("--- [%s]" % m["book_name"])
        print(m.get("definition") or "")
        if m.get("definition_cleaned"):
            print("  (Lane cleaned):")
            print(m["definition_cleaned"])
    print("### maqayis")
    for e in s["maqayis"]["entries"]:
        print("--- %s" % e["title"])
        print(e["text"])
    if s["maqayis"].get("index"):
        print("index:", json.dumps(s["maqayis"]["index"], ensure_ascii=False)[:400])
    print("### umda index")
    print(json.dumps(s["umda"].get("index_entry"), ensure_ascii=False, indent=1)[:1500])
    for p in s["umda"].get("pages", []):
        print("--- umda page %s :: %s" % (p["id"], p["title"]))
        print(p["text"])
    for key, label in (("basair", "basair"), ("nuzha", "nuzha"), ("damghani", "damghani"), ("furuq", "furuq")):
        print("### %s" % label)
        for e in s.get(key, []):
            print("--- [%s] %s (match=%s)" % (e.get("id"), e.get("title"), e.get("match")))
            print(e.get("text", ""))
    print("### masadir")
    for m in s["masadir"]:
        print(" -", m.get("masdar_ar"), "|", m.get("pattern"), "|", m.get("source"))
    print("### derivatives")
    for m in s["derivatives"]:
        print(" -", m.get("form_ar"), "|", m.get("pattern"), "|", m.get("derivative_type"), "|", m.get("pos"), "| quranic=", m.get("is_quranic"))
    print("### ayat")
    for a in s["ayat"]:
        print(" - [%s:%s] %s" % (a["surah"], a["ayah"], a["text"]))
    print("### ibn_ashur")
    for t in s.get("ibn_ashur", []):
        print(" - [%s:%s] %s" % (t["surah"], t["ayah"], t["text"]))
    print("### leeds")
    for l in s.get("leeds", []):
        print(" ", l)
    print("### stats")
    print(json.dumps(s["stats"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
