#!/usr/bin/env python3
"""جلب مستهدف من الشاملة (كتاب واحد) لجذور محددة: بحث داخل الكتاب ثم نص الصفحات.

الاستعمال:
  python3 scripts/fetch_shamela_roots.py --book 9776 --terms terms.json [--max-pages 3] [--delay 1.0]
يخزن: data/sources_raw/shamela_<book>/<root>.json + manifest.json (استئناف تلقائي).
"""

import argparse, json, re, time, urllib.parse, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "sources_raw"

HDRS = {
    "User-Agent": "quran-words-research/1.0 (contact: research; polite 1req/s)",
    "X-Requested-With": "XMLHttpRequest",
}


def post_search(term, book):
    data = urllib.parse.urlencode({"term": term, "books[]": str(book)}).encode()
    req = urllib.request.Request(
        "https://shamela.ws/ajax/search", data=data, headers=HDRS
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def get_page(url):
    req = urllib.request.Request(url, headers={"User-Agent": HDRS["User-Agent"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def extract_nass(html):
    m = re.search(r'<div class="nass[^"]*"[^>]*>(.*?)</div>\s*<div', html, re.S)
    if not m:
        return ""
    txt = re.sub(r"<[^>]+>", " ", m.group(1))
    return re.sub(r"\s+", " ", txt).strip()


def page_links(search_html, limit):
    return re.findall(r'href="(https://shamela\.ws/book/\d+/\d+)"', search_html)[:limit]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", type=int, required=True)
    ap.add_argument(
        "--terms", type=Path, required=True, help="JSON: {root: [terms...]}"
    )
    ap.add_argument("--max-pages", type=int, default=3)
    ap.add_argument("--delay", type=float, default=1.0)
    ns = ap.parse_args()
    out = RAW / f"shamela_{ns.book}"
    out.mkdir(parents=True, exist_ok=True)
    terms = json.loads(ns.terms.read_text(encoding="utf-8"))
    manifest_p = out / "manifest.json"
    manifest = (
        json.loads(manifest_p.read_text(encoding="utf-8"))
        if manifest_p.exists()
        else {}
    )
    for root, qs in terms.items():
        if root in manifest and (
            manifest[root].get("pages") or manifest[root].get("n_pages")
        ):
            print(f"skip {root} (done)")
            continue
        rec = {"root": root, "book": ns.book, "queries": {}, "pages": []}
        seen = set()
        for q in qs:
            try:
                html = post_search(q, ns.book)
            except Exception as e:
                print(f"  ! search {root}/{q}: {e}")
                continue
            links = [u for u in page_links(html, ns.max_pages) if u not in seen]
            rec["queries"][q] = links
            for u in links:
                seen.add(u)
                if len(rec["pages"]) >= ns.max_pages:
                    break
                try:
                    time.sleep(ns.delay)
                    nass = extract_nass(get_page(u))
                except Exception as e:
                    print(f"  ! page {u}: {e}")
                    continue
                rec["pages"].append({"url": u, "chars": len(nass), "text": nass[:6000]})
                print(f"  {root} {u} ({len(nass)}ch)")
            time.sleep(ns.delay)
            if len(rec["pages"]) >= ns.max_pages:
                break
        (out / f"{root}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        manifest[root] = {
            "queries": list(rec["queries"]),
            "n_pages": len(rec["pages"]),
            "urls": [p["url"] for p in rec["pages"]],
        }
        manifest_p.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(f"= {root}: {len(rec['pages'])} pages")


if __name__ == "__main__":
    main()
