#!/usr/bin/env python3
"""استخراج نصوص المعاجم العربية لجذر إلى ملف نصي للقراءة: python3 scripts/dump_root_arabic.py <الجذر>"""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main():
    root = sys.argv[1]
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        p = list((BASE / "data" / "roots").rglob(root + ".json"))[0]
    d = json.load(open(p, encoding="utf-8-sig"))
    out = []
    for m in d["sources"]["root_meanings"]:
        bn = m["book_name"]
        if "الإنجليزي" in bn:
            continue
        out.append("=========== [%s]\n%s" % (bn, m.get("definition") or ""))
    import textwrap

    wrapped = []
    for block in out:
        head, _, body = block.partition("\n")
        wrapped.append("=========== %s" % head)
        wrapped.append(textwrap.fill(body, width=110))
    txt = "\n\n".join(wrapped)
    op = BASE / "build" / ("arabic_%s.txt" % root)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(txt, encoding="utf-8")
    print(op, len(txt))


if __name__ == "__main__":
    main()
