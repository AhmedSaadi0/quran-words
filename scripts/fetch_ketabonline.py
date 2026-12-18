#!/usr/bin/env python3
"""Fetch ketabonline book via backend API -> raw pages + JSON.
Usage: python3 scripts/fetch_ketabonline.py <book_id> <slug> "<book>" "<author>"
"""

import json
import re
import sys
import time
import html as ihtml
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
API = "https://backend.ketabonline.com/api/v2"


def get(url, retries=6):
    delay = 3
    for _ in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (quran-words research)",
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            print(f"  err {url[-40:]}: {e}, wait {delay}s", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 90)
    return None


def parse_content(content):
    parts = re.findall(
        r'<div class="g-title[^"]*"[^>]*>(.*?)</div>|<p class="g-paragraph[^"]*"[^>]*>(.*?)</p>',
        content,
        re.S,
    )
    out = []
    for title, para in parts:
        t = re.sub(r"<[^>]+>", "", title or para)
        t = ihtml.unescape(t).strip()
        t = re.sub(r"\s+", " ", t)
        if t:
            out.append(("H" if title else "P", t))
    return out


if __name__ == "__main__":
    bid, slug, book, author = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    raw = BASE / "data" / "sources_raw" / slug
    raw.mkdir(parents=True, exist_ok=True)
    lst = get(f"{API}/books/{bid}/pages_list")
    ids = [p["id"] for p in lst["data"]]
    print(f"{slug}: {len(ids)} pages listed")
    entries, cur_t, cur_b, cur_pg = [], "فاتحة", [], "?"
    for pid in ids:
        fp = raw / f"{pid:05d}.txt"
        if fp.exists() and fp.stat().st_size > 50:
            blocks = json.loads(fp.read_text(encoding="utf-8"))["blocks"]
        else:
            pg = get(f"{API}/books/{bid}/pages/{pid}")
            if not pg:
                print(f"  skip {pid} (failed)")
                continue
            blocks = parse_content(pg.get("content", ""))
            fp.write_text(
                json.dumps(
                    {"id": pid, "page": pg.get("page"), "blocks": blocks},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            time.sleep(0.4)
        for kind, t in blocks:
            if kind == "H":
                if cur_b and len(" ".join(cur_b)) >= 30:
                    entries.append(
                        {"title": cur_t, "text": " ".join(cur_b), "pg": cur_pg}
                    )
                cur_t, cur_b = t, []
            else:
                if re.match(r"^باب \S+.{0,60}$", t) and len(t) < 80:
                    if cur_b and len(" ".join(cur_b)) >= 30:
                        entries.append(
                            {"title": cur_t, "text": " ".join(cur_b), "pg": cur_pg}
                        )
                    cur_t, cur_b = t, []
                else:
                    cur_b.append(t)
        cur_pg = str(pid)
    if cur_b:
        entries.append({"title": cur_t, "text": " ".join(cur_b), "pg": cur_pg})
    out = [
        {
            "id": f"{slug}-{i:05d}",
            "title": e["title"][:140],
            "print_page": e["pg"],
            "text": e["text"],
        }
        for i, e in enumerate(entries)
        if len(e["text"]) >= 30
    ]
    dest = BASE / "data" / "sources_json" / f"{slug}.json"
    dest.write_text(
        json.dumps(
            {
                "meta": {
                    "slug": slug,
                    "book": book,
                    "author": author,
                    "n_entries": len(out),
                },
                "entries": out,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{slug}: {len(out)} entries -> {dest}")
