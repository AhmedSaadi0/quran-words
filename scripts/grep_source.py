#!/usr/bin/env python3
"""بحث نصي في مداخل مصدر JSON: python3 scripts/grep_source.py <مصدر> <كلمة...>"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIAC = set("ًٌٍَُِّْٰـ")
FILES = {
    "maqayis": "data/sources_json/maqayis_21710.json",
    "umda": "data/sources_json/umda_17829.json",
    "basair": "data/sources_json/basair_9856.json",
    "nuzha": "data/sources_json/nuzha_6334.json",
    "damghani": "data/sources_json/damghani_0034085.json",
    "furuq": "data/sources_json/furuq_salim_10414.json",
}


def norm(t):
    t = "".join(c for c in (t or "") if c not in DIAC)
    return re.sub(r"[أإآ]", "ا", t).replace("ى", "ي").replace("ة", "ه")


def main():
    name = sys.argv[1]
    terms = [norm(t) for t in sys.argv[2:]]
    d = json.load(open(BASE / FILES[name], encoding="utf-8-sig"))
    for e in d.get("entries", []):
        txt = e.get("text", "")
        nt = norm(txt)
        if any(t in nt for t in terms):
            print("[%s] id=%s :: %s" % (name, e.get("id"), e.get("title")))
            for t in terms:
                i = nt.find(t)
                if i != -1:
                    print("   ...", re.sub(r"\s+", " ", txt[max(0, i - 150): i + 400]))
                    break


if __name__ == "__main__":
    main()
