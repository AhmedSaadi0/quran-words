#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""موجز مضغوط لأرشيف جذر (لبناء بطاقة 3.0):
    python3 scripts/digest_root.py <الجذر> [حجم-المعجم] [حجم-التفسير]

يطبع: المقاييس كاملة، مداخل المعاجم (بلا Lane الإنجليزي) بمقطع محدود،
مداخل الفروق بعناوينها، الآيات وتفاسير ابن عاشور بمقطع محدود، ورموز ليدز.
"""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main():
    root = sys.argv[1]
    mlen = int(sys.argv[2]) if len(sys.argv) > 2 else 900
    tlen = int(sys.argv[3]) if len(sys.argv) > 3 else 1400
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0] if cands else None
    d = json.load(open(p, encoding="utf-8-sig"))
    s = d["sources"]
    print(f"### {d['root']} id={d['root_id']} occ={d.get('occurrences_count')} "
          f"maqayis_note={d.get('maqayis_note')}")
    for e in (s.get("maqayis") or {}).get("entries", []):
        print(f"[مقاييس {e.get('id')}] {e.get('text')}")
    if not (s.get("maqayis") or {}).get("entries"):
        print("[مقاييس] لا مدخل")
    for m in s.get("root_meanings", []):
        bn = m.get("book_name", "")
        if "انجليزي" in bn:
            print(f"[{bn}] (Lane — متروك للموجز)")
            continue
        t = (m.get("definition") or "").replace("\n", " ")
        print(f"[{bn}] {t[:mlen]}" + ("…" if len(t) > mlen else ""))
    for f in s.get("furuq", []):
        print(f"[فروق {f.get('id')}] {f.get('title')} :: {(f.get('text') or '')[:400]}")
    if not s.get("furuq"):
        print("[فروق] لا مدخل")
    for a in s.get("ayat", []):
        print(f"[آية] {a.get('surah')}:{a.get('ayah')} {a.get('text')}")
    if not s.get("ayat"):
        print("[آية] لا آية")
    for t in s.get("ibn_ashur", []):
        txt = (t.get("text") or "").replace("\n", " ")
        print(f"[تفسير {t.get('surah')}:{t.get('ayah')}] {txt[:tlen]}" +
              ("…" if len(txt) > tlen else ""))
    print(f"[ليدز] {s.get('leeds')}")


if __name__ == "__main__":
    main()