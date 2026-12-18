#!/usr/bin/env python3
"""بحث في مصادر JSON عن مداخل جذر: python3 scripts/find_source_entries.py <كلمة> [مصدر...]"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIAC = set("ًٌٍَُِّْٰـ")


def strip_d(t):
    return "".join(c for c in (t or "") if c not in DIAC)


def norm(t):
    return strip_d(t).replace("ة", "ه").replace("ى", "ي").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


FILES = {
    "maqayis": "data/sources_json/maqayis_21710.json",
    "umda": "data/sources_json/umda_17829.json",
    "basair": "data/sources_json/basair_9856.json",
    "nuzha": "data/sources_json/nuzha_6334.json",
    "damghani": "data/sources_json/damghani_0034085.json",
    "furuq": "data/sources_json/furuq_salim_10414.json",
}


def main():
    term = sys.argv[1]
    names = sys.argv[2:] or list(FILES)
    nt = norm(term)
    for name in names:
        p = BASE / FILES[name]
        if not p.exists():
            print("MISSING", p)
            continue
        d = json.load(open(p, encoding="utf-8-sig"))
        for e in d.get("entries", []):
            title = e.get("title", "")
            if nt in norm(title):
                txt = re.sub(r"\s+", " ", e.get("text", ""))
                print("[%s] id=%s :: %s" % (name, e.get("id"), title))
                print("   ", txt[:600])


if __name__ == "__main__":
    main()
