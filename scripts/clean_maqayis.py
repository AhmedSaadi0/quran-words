#!/usr/bin/env python3
"""Maqayis: split by root-material headings (short bare lines like أطّ / باب ...).
Usage: python3 scripts/clean_maqayis.py
"""

import re, json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
d = BASE / "data" / "sources_raw" / "maqayis_21710"
files = sorted(d.glob("*.txt"))
full = []
for f in files:
    lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
    pg = ""
    if lines and lines[0].startswith("[PAGE-ID"):
        m = re.search(r"PRINT (\d+)", lines[0])
        pg = m.group(1) if m else "?"
        lines = lines[1:]
    for ln in lines:
        ln = ln.strip()
        if ln:
            full.append((ln, pg))

BAB = re.compile(r"^(باب|كتاب)")


def is_root(ln):
    s = ln.strip("()[] ")
    if BAB.match(s):
        return True
    if len(s) > 14:
        return False
    if re.fullmatch(r"[()\u0600-\u06FF]{1,14}", s) and " " not in s.strip():
        return True
    return False


entries, cur_t, cur_b, cur_pg = [], "فاتحة", [], "?"
for ln, pg in full:
    if is_root(ln):
        if cur_b and len(" ".join(cur_b)) >= 30:
            entries.append({"title": cur_t, "text": " ".join(cur_b), "pg": cur_pg})
        t = ln.strip("()[] ")
        if len(t) < 2 and not BAB.match(t):
            cur_t, cur_b, cur_pg = cur_t, [], pg
        else:
            cur_t, cur_b, cur_pg = t, [], pg
    else:
        cur_b.append(ln)
if cur_b:
    entries.append({"title": cur_t, "text": " ".join(cur_b), "pg": cur_pg})
out = [
    {
        "id": f"maqayis_21710-{i:05d}",
        "title": e["title"][:120],
        "print_page": e["pg"],
        "text": e["text"],
    }
    for i, e in enumerate(entries)
    if len(e["text"]) >= 30
]
dest = BASE / "data" / "sources_json" / "maqayis_21710.json"
dest.write_text(
    json.dumps(
        {
            "meta": {
                "slug": "maqayis_21710",
                "book": "معجم مقاييس اللغة",
                "author": "ابن فارس / تحقيق هارون",
                "n_entries": len(out),
            },
            "entries": out,
        },
        ensure_ascii=False,
        indent=1,
    ),
    encoding="utf-8",
)
print(f"maqayis_21710: {len(out)} entries")
