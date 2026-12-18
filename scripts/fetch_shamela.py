#!/usr/bin/env python3
"""Crawler shamela.ws/book/<bid>/<pid> -> raw txt per page + combined.
Usage: python3 scripts/fetch_shamela.py <bid> <slug> [start end]
Resumes: skips existing pages.
Only HTTP 404 / empty-parse count toward end-of-book; transient
network errors retry with backoff and never count as end.
"""

import re
import sys
import time
import html as ihtml
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "sources_raw"

NOTFOUND = object()


def fetch(bid, pid):
    url = f"https://shamela.ws/book/{bid}/{pid}"
    delay = 3
    for _ in range(8):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (quran-words research)"}
            )
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return NOTFOUND
            print(f"  http {e.code} p{pid}, wait {delay}s", flush=True)
        except Exception as e:
            print(f"  err p{pid}: {e}, wait {delay}s", flush=True)
        time.sleep(delay)
        delay = min(delay * 2, 120)
    print(f"  p{pid}: persistent failure, skip WITHOUT counting as end", flush=True)
    return None


def parse(html):
    m = re.search(r'<div class="nass.*?</div>\s*<div id="appended_pages">', html, re.S)
    if not m:
        m = re.search(r'<div class="nass.*?</div>', html, re.S)
        if not m:
            return None
    seg = m.group(0)
    pid = re.search(r'data-page-id="(\d+)"', seg)
    pnum = re.search(r'data-page-num="(\d+)"', seg)
    paras = re.findall(r"<p[^>]*>(.*?)</p>", seg, re.S)
    out = []
    for p in paras:
        t = re.sub(r"<[^>]+>", "", p)
        t = ihtml.unescape(t).strip()
        t = re.sub(r"\s+", " ", t)
        if t:
            out.append(t)
    if not out:
        return None
    return (
        pid.group(1) if pid else "?",
        pnum.group(1) if pnum else "?",
        "\n".join(out),
    )


if __name__ == "__main__":
    bid, slug = sys.argv[1], sys.argv[2]
    start = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    end = int(sys.argv[4]) if len(sys.argv) > 4 else None
    d = OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    pid = start
    empty = 0
    got = 0
    while True:
        if end and pid > end:
            break
        fp = d / f"{pid:05d}.txt"
        if fp.exists() and fp.stat().st_size > 50:
            pid += 1
            continue
        html = fetch(bid, pid)
        if html is None:
            pid += 1  # transient failure already waited; do NOT count
            continue
        if html is NOTFOUND:
            empty += 1
            if empty >= 3:
                print(f"stop at {pid} (3x404)")
                break
            pid += 1
            continue
        r = parse(html)
        if not r:
            empty += 1
            print(f"  p{pid}: empty parse")
            if empty >= 5:
                print("stop: too many empty parses")
                break
            pid += 1
            continue
        empty = 0
        _pid, _pnum, text = r
        fp.write_text(
            f"[PAGE-ID {_pid} PRINT {_pnum}]\n" + text + "\n", encoding="utf-8"
        )
        got += 1
        if got % 50 == 0:
            print(f"{slug}: {got} new, at pid {pid}", flush=True)
        pid += 1
        time.sleep(0.6)
    print(f"DONE {slug}: fetched-new={got}")
