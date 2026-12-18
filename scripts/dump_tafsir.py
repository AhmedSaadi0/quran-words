#!/usr/bin/env python3
"""عرض تفسير ابن عاشور لمواضع جذر: python3 scripts/dump_tafsir.py <الجذر> [surah:ayah ...]"""
import json
import re
import sys
import textwrap
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main():
    root = sys.argv[1]
    want = set(sys.argv[2:])
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        p = list((BASE / "data" / "roots").rglob(root + ".json"))[0]
    d = json.load(open(p, encoding="utf-8-sig"))
    for t in d["sources"].get("ibn_ashur", []):
        key = "%d:%d" % (t["surah"], t["ayah"])
        if want and key not in want:
            continue
        print("=" * 20, key)
        print(textwrap.fill(re.sub(r"\s+", " ", t["text"]), width=110))


if __name__ == "__main__":
    main()
