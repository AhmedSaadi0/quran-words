#!/usr/bin/env python3
"""Page-level JSON: one entry per fetched page (keeps PRINT anchor).
Usage: python3 scripts/clean_pages.py <raw_dir> <slug> "<book>" "<author>"
"""

import re, sys, json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    rawdir, slug, book, author = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    d = BASE / "data" / "sources_raw" / rawdir
    files = sorted(d.glob("*.txt"))
    out = []
    for f in files:
        lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
        head = lines[0] if lines and lines[0].startswith("[PAGE-ID") else ""
        m = re.search(r"PRINT (\d+)", head)
        body = (
            [l.strip() for l in lines[1:] if l.strip()]
            if head
            else [l.strip() for l in lines if l.strip()]
        )
        text = " ".join(body)
        if len(text) < 30:
            continue
        title = body[0][:120] if body else head
        out.append(
            {
                "id": f"{slug}-p{f.stem}",
                "title": title,
                "print_page": m.group(1) if m else "?",
                "text": text,
            }
        )
    dest = BASE / "data" / "sources_json" / f"{slug}.json"
    dest.write_text(
        json.dumps(
            {
                "meta": {
                    "slug": slug,
                    "book": book,
                    "author": author,
                    "n_pages": len(out),
                },
                "entries": out,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{slug}: {len(out)} page-entries")
