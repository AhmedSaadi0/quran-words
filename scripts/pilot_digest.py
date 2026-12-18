#!/usr/bin/env python3
"""مدخل موجز للأرشيف: pilot_digest.py <root>
يطبع خلاصة الصياغة: المعاجم، المقاييس، الأدوات، الإحصاء، وعيّنة آيات (10) — دون إغراق السياق.
"""
import json
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: pilot_digest.py <root>", flush=True)
        return 2
    root = sys.argv[1]
    cands = list((BASE / "data" / "roots").rglob(root + ".json"))
    if not cands:
        print(f"MISSING archive for {root}", flush=True)
        return 1
    d = json.load(open(cands[0], encoding="utf-8-sig"))
    s = d.get("sources", {})
    print(f"ROOT {root} id={d.get('root_id')} occ={d.get('occurrences_count')} archive={cands[0]}")
    print(f"LOG: {d.get('queries_log')}")
    print("\n== root_meanings ==")
    for m in s.get("root_meanings", []):
        df = m.get("definition_cleaned") or m.get("definition") or ""
        print(f"[{m.get('book_name')}] {df[:900]}")
    print("\n== maqayis ==")
    _mq = s.get("maqayis", {}) or {}
    _entries = _mq.get("entries", []) if isinstance(_mq, dict) else (_mq if isinstance(_mq, list) else [])
    for e in _entries:
        print(f"[{e.get('title')}] {str(e.get('text', ''))[:2500]}")
    # allowed sources per gate
    try:
        from gate_root import _archive_sources, _archive_has_source  # noqa
    except Exception:
        _archive_sources = None  # type: ignore
    if _archive_sources is not None:
        ars = _archive_sources(d)
        tests = ["المقاييس", "عمدة الحفاظ", "البصائر", "النزهة", "الدامغاني", "الفروق", "التحرير والتنوير", "مدونة ليدز", "معجم لين", "المحكم", "الصحاح", "اللسان", "التاج", "المفردات", "أساس البلاغة", "كتاب العين"]
        ok = [t for t in tests if _archive_has_source(t, ars)]
        print("\n== ALLOWED citations (gate-verified vs this archive) ==")
        print(ok)
    print("\n== umda/basair ==")
    um = s.get("umda", {}) or {}
    print("umda index:", str(um.get("index_entry"))[:600])
    for p in um.get("pages", [])[:4]:
        print(f"[umda {p.get('id')} {p.get('title')}] {p.get('text', '')[:1500]}")
    for b in s.get("basair", [])[:4]:
        print(f"[basair {b.get('id')} {b.get('title')}] {b.get('text', '')[:1500]}")
    print("\n== nuzha/damghani/furuq ==")
    for k in ("nuzha", "damghani", "furuq"):
        for e in s.get(k, [])[:5]:
            print(f"[{k} {e.get('id')} {e.get('title')}] {e.get('text', '')[:1200]}")
    print("\n== masadir ==")
    for m in s.get("masadir", [])[:15]:
        print(m)
    print("\n== derivatives ==")
    for m in s.get("derivatives", [])[:20]:
        print(m)
    print("\n== stats ==")
    print("forms:", s.get("stats", {}).get("forms"))
    print("surahs:", s.get("stats", {}).get("surahs"))
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    con.row_factory = sqlite3.Row
    smap = {r[0]: r[1] for r in con.execute("SELECT id, name_ar FROM surahs")}
    print("\n== sample ayat (10) ==")
    for a in s.get("ayat", [])[:10]:
        print(f"[{smap.get(a['surah'], a['surah'])}: {a['ayah']}] {str(a['text'])[:220]}")
    print(f"TOTAL ayat distinct: {len(s.get('ayat', []))}")
    ib = s.get("ibn_ashur", [])
    print(f"\n== ibn_ashur cited: {len(ib)} ==")
    for t in ib[:4]:
        print(f"[{t.get('surah')}:{t.get('ayah')}] {str(t.get('text', ''))[:1000]}")
        # surah name for citation
        print(f"  -> [{smap.get(t.get('surah'), t.get('surah'))}: {t.get('ayah')}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
