#!/usr/bin/env python3
"""Combine fetched shamela pages -> sources_json.
Headings: باب/الباب/كتاب/فصل/الفرق بين... lines (<150 chars).
Usage: python3 scripts/clean_shamela.py <raw_dir> <slug> "<book>" "<author>"
"""

import re, sys, json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def _strip(s):
    import re as _re

    s = "".join(c for c in s if c not in "ًٌٍَُِّْٰـ")
    return _re.sub(r"[أإآ]", "ا", s)


HEAD = re.compile(
    r"^(الباب|كتاب|فصل|الفرق|مقدمة|خاتمة|فهرس|القول في|البحث|\(.*(باب|كتاب|ابواب|فصل))"
)

if __name__ == "__main__":
    rawdir, slug, book, author = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    d = BASE / "data" / "sources_raw" / rawdir
    files = sorted(d.glob("*.txt"))
    full = []
    for f in files:
        lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        if lines and lines[0].startswith("[PAGE-ID"):
            lines = lines[1:]
        full.extend([l.strip() for l in lines if l.strip()])
    entries, cur_title, cur_buf = [], "فاتحة", []
    for ln in full:
        if HEAD.match(_strip(ln)) and len(ln) < 150:
            if cur_buf and len(" ".join(cur_buf)) >= 30:
                entries.append({"title": cur_title, "text": " ".join(cur_buf)})
            cur_title, cur_buf = ln, []
        else:
            cur_buf.append(ln)
    if cur_buf and len(" ".join(cur_buf)) >= 30:
        entries.append({"title": cur_title, "text": " ".join(cur_buf)})
    out = []
    for i, e in enumerate(entries):
        out.append(
            {"id": f"{slug}-{i:05d}", "title": e["title"][:140], "text": e["text"]}
        )
    dest = BASE / "data" / "sources_json" / f"{slug}.json"
    dest.write_text(
        json.dumps(
            {
                "meta": {
                    "slug": slug,
                    "book": book,
                    "author": author,
                    "n_pages": len(files),
                    "n_entries": len(out),
                },
                "entries": out,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{slug}: {len(files)} pages -> {len(out)} entries")
