#!/usr/bin/env python3
"""بناء حزم الأدلة لموجة جذور: python3 scripts/build_evidence_bundle.py roots.txt data/evidence_batchN
roots.txt: جذر واحد في كل سطر.
"""

import sqlite3, json, re, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
con = sqlite3.connect(BASE / "data" / "quran_words.db")
_DIAC = set("ًٌٍَُِّْٰـ")


def norm(t):
    t = "".join(c for c in (t or "") if c not in _DIAC)
    return re.sub(r"[أإآ]", "ا", t)


midx = json.load(open(BASE / "data" / "maqayis_index.json", encoding="utf-8-sig"))
_MAQ = json.load(
    open(BASE / "data/sources_json/maqayis_21710.json", encoding="utf-8-sig")
)["entries"]
_MAQ_IX = {}
for _e in _MAQ:
    _k = re.sub(r"\s+", "", norm(_e.get("title", "")))
    if _k and _k not in _MAQ_IX:
        _MAQ_IX[_k] = _e


_UMDA_IX = None


def umda_lookup(root):
    """مدخل العمدة الدقيق من umda_index.json (ترويسة مادة + رقم المطبوع)."""
    global _UMDA_IX
    if _UMDA_IX is None:
        _UMDA_IX = json.load(open(BASE / "data" / "umda_index.json", encoding="utf-8"))[
            "index"
        ]
    return _UMDA_IX.get(root)


def _pages_index(slug):
    d = json.load(
        open(BASE / "data" / "sources_json" / f"{slug}.json", encoding="utf-8-sig")
    )
    return d.get("entries", [])


_BASAIR = None
_MUTARAK = None


def _lazy_pages(which):
    global _BASAIR, _MUTARAK
    if which == "basair_9856" and _BASAIR is None:
        _BASAIR = _pages_index("basair_9856")
    if which == "mutarak_1417" and _MUTARAK is None:
        _MUTARAK = _pages_index("mutarak_1417")
    return _BASAIR if which == "basair_9856" else _MUTARAK


def search_source_pages(slug, root, limit=4):
    """بحث مطبَّع في النسخة الصفحية النظيفة — يعيد [{title,print_page,text}]."""
    out = []
    nroot = re.sub(r"\s+", "", norm(root))
    for e in _lazy_pages(slug):
        hay = norm(e.get("title", "") + " " + e.get("text", "")[:4000])
        if nroot and nroot in re.sub(r"\s+", "", hay):
            out.append(
                {
                    "title": e.get("title", "")[:120],
                    "print_page": e.get("print_page"),
                    "text": e.get("text", "")[:1500],
                }
            )
            if len(out) >= limit:
                break
    return out


def maq_entry(key):
    # النسخة الصفحية النظيفة أولًا (مطابقة عنوان مطبَّعة)
    nk = re.sub(r"\s+", "", norm(key))
    e = _MAQ_IX.get(nk)
    if e:
        return (e.get("text", "") + f" [مقاييس ص{e.get('print_page')}]").strip()[:4500]
    return None


def ashur_excerpt(surah, ayah, word, width=1200):
    """مقتطف ابن عاشور من جدول ibn_ashur_tafsir متمركز على الكلمة (ربط مباشر بالآية)."""
    full = None
    try:
        row = con.execute(
            "SELECT text FROM ibn_ashur_tafsir WHERE surah=? AND ayah=?", (surah, ayah)
        ).fetchone()
        full = row[0] if row else None
    except sqlite3.OperationalError:
        return None  # الجدول لم يُبنَ بعد — تُبنى الحزمة بدونه
    if not full:
        return None
    nw = re.sub(r"\s+", "", norm(word))
    hay = re.sub(r"\s+", "", norm(full))
    i = hay.find(nw)
    if i < 0:
        cut = full[:width]
    else:
        ratio = i / max(len(hay), 1)
        c = int(ratio * len(full))
        cut = full[max(0, c - width // 2) : c + width // 2]
    return {
        "surah": surah,
        "ayah": ayah,
        "ref": f"({surah}:{ayah})",
        "excerpt": cut.strip(),
        "chars_total": len(full),
        "source": "التحرير والتنوير لابن عاشور (tafsir_api/QUL)",
    }


def main():
    roots = Path(sys.argv[1]).read_text(encoding="utf-8").split()
    outdir = Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    for r in roots:
        meanings = [
            {"book": b, "definition": d}
            for b, d in con.execute(
                "SELECT rm.book_name, rm.definition FROM root_meanings rm JOIN roots rt ON rt.id=rm.root_id WHERE rt.root=? AND rm.book_name NOT LIKE '%الإنجليزي%'",
                (r,),
            )
        ]
        lanerow = con.execute(
            "SELECT rm.definition FROM root_meanings rm JOIN roots rt ON rt.id=rm.root_id WHERE rt.root=? AND rm.book_name LIKE '%الإنجليزي%'",
            (r,),
        ).fetchone()
        lane_info = None
        if lanerow:
            sys.path.insert(0, str(BASE / "scripts"))
            from lane_filter import clean as lane_clean

            kept, drops = lane_clean(r, lanerow[0])
            meanings.append(
                {
                    "book": "المعجم العربي الإنجليزي (Lane، مُنقّى من الدخيل)",
                    "definition": kept,
                }
            )
            lane_info = {
                "orig_chars": len(lanerow[0]),
                "kept_chars": len(kept),
                "dropped_heads": drops,
            }
        mi = (midx.get("index") or {}).get(r) or {}
        verses = con.execute(
            """SELECT a.surah, a.ayah, w.text, COUNT(*) c FROM word_morphology wm
            JOIN word_ayah wa ON wa.id=wm.word_ayah_id JOIN words w ON w.id=wa.word_id
            JOIN ayat a ON a.id=wa.ayah_id JOIN roots rt ON rt.id=wm.root_id
            WHERE rt.root=? GROUP BY a.surah, a.ayah, w.text ORDER BY c DESC LIMIT 25""",
            (r,),
        ).fetchall()
        occ = con.execute(
            """SELECT COUNT(*) FROM word_morphology wm JOIN roots rt ON rt.id=wm.root_id WHERE rt.root=?""",
            (r,),
        ).fetchone()[0]
        masadir = [
            x[0]
            for x in con.execute(
                "SELECT m.masdar_ar FROM masadir m JOIN roots rt ON rt.id=m.root_id WHERE rt.root=?",
                (r,),
            )
        ]
        deriv = con.execute(
            "SELECT d.form_ar, d.pattern, d.derivative_type FROM derivatives d JOIN roots rt ON rt.id=d.root_id WHERE rt.root=? AND d.is_quranic=1 LIMIT 15",
            (r,),
        ).fetchall()
        ash = []
        for s, a, w, _c in verses[:10]:
            ex = ashur_excerpt(s, a, w)
            if ex:
                ash.append(ex)
        bundle = {
            "root": r,
            "occurrences": occ,
            # §13.5: القائمة عيّنة معلنة لا حصر — العدد الكلي في occurrences
            "verses_sample_note": f"عينة من {len(verses)} موضعًا من أصل {occ} موضعًا",
            "meanings": meanings,
            "maqayis": {
                "entry": mi.get("entry"),
                "method": mi.get("method"),
                "text": maq_entry(mi["entry"]) if mi.get("entry") else None,
            },
            "verses": [
                {"surah": s, "ayah": a, "word": w, "count": c} for s, a, w, c in verses
            ],
            "masadir": masadir,
            "derivatives": [{"form": f, "pattern": p, "type": t} for f, p, t in deriv],
            "lane_filter": lane_info,
            "umda_exact": umda_lookup(r),
            "basair_hits": search_source_pages("basair_9856", r),
            "mutarak_hits": search_source_pages("mutarak_1417", r),
            "ibn_ashur_pages": ash,
        }
        (outdir / f"{r}.json").write_text(
            json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(
            r,
            len(meanings),
            "books, occ:",
            occ,
            "maq:",
            mi.get("entry"),
            "ashur:",
            len(ash),
        )


if __name__ == "__main__":
    main()
