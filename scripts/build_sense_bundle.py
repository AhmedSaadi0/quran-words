#!/usr/bin/env python3
"""بناء حزمة مصادر الجذر لطبقة المعنى السياقي.

الاستخدام: python3 scripts/build_sense_bundle.py <الجذر> [--out <path>]

تُنتج data/sense_work/<الجذر>/bundle.json وفيه:
- المواضع كاملة بـ word_ayah_id (المفتاح القانوني) مع الآية والكلمة والصرف
- hissi/tatawwur/furuq من root_ai_summary (قراءة فقط) + معلومات عدد الأصول
- مقتطفات ابن عاشور للآيات ذات الصلة (نوافذ ±400 حرف، سقف 1200)
- مواد الأرشيف: `lexicons` (نصوص كتب root_meanings كاملة: العين، الصحاح، المحكم،
  اللسان، التاج، أساس البلاغة، المفردات، معجم لين...)، والمقاييس والفروق كاملة، وأسماء الكتب
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_paths import TMP_BASES, safe_output_path  # noqa: E402
from sense_rules import (  # noqa: E402
    BASE,
    WS,
    load_archive,
    normalize_with_map,
    origin_info,
    parse_refs,
    resolve_root,
    ro_connect,
    root_occurrences,
)

WINDOW_RADIUS = 400
MAX_EXCERPT = 1200
HEAD_FALLBACK = 800


def strip_ar(t: str) -> str:
    t = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", t or "")
    return (
        t.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ى", "ي")
        .replace("ة", "ه")
    )


def make_terms(occ_rows, root):
    terms = set()
    rn = strip_ar(root)
    if len(rn) >= 2:
        terms.add(rn)
    for o in occ_rows:
        for key in ("lemma_ar", "word_plain"):
            v = strip_ar(o.get(key) or "")
            v = WS.sub(" ", v).strip()
            if len(v) >= 3 and " " not in v:
                terms.add(v)
    return sorted(terms, key=len, reverse=True)


def tafsir_excerpt(text: str, terms: list[str]):
    """نافذة ±400 حول أول موضعين (سقف 1200)، وإلا أول 800 حرف."""
    original = text or ""
    if not original.strip():
        return "", "empty", 0
    norm, positions = normalize_with_map(original)
    hits = []
    spans = []
    for term in terms:
        start = 0
        while len(hits) < 2:
            idx = norm.find(term, start)
            if idx < 0:
                break
            orig_a = positions[idx]
            orig_b = positions[idx + len(term) - 1] + 1
            hits.append(idx)
            spans.append(
                (
                    max(0, orig_a - WINDOW_RADIUS),
                    min(len(original), orig_b + WINDOW_RADIUS),
                )
            )
            start = idx + len(term)
        if len(hits) >= 2:
            break
    if not hits:
        out = original[:HEAD_FALLBACK].strip()
        return out, "head", len(out)
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 60:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    pieces = [original[a:b].strip() for a, b in merged]
    out = " … ".join(pieces)
    if len(out) > MAX_EXCERPT:
        out = out[:MAX_EXCERPT].rstrip() + "…"
    return out, "match", len(out)


def main():
    if len(sys.argv) < 2:
        print("Usage: build_sense_bundle.py <root> [--out path]")
        return 2
    root = sys.argv[1]
    con = ro_connect()
    rid, root = resolve_root(con, root)
    if not rid or not root:
        print(f"NO-SUCH-ROOT {root}")
        return 2
    root = str(root)
    try:
        if "--out" in sys.argv:
            out_path = safe_output_path(
                sys.argv[sys.argv.index("--out") + 1], bases=TMP_BASES
            )
        else:
            out_path = safe_output_path(
                BASE / "data" / "sense_work" / root / "bundle.json"
            )
    except ValueError as exc:
        print(f"REFUSED output path: {exc}")
        return 2

    summary = con.execute(
        """SELECT hissi, tatawwur, furuq, hissi_refs, tatawwur_refs, furuq_refs,
                  model, generated_at
           FROM root_ai_summary WHERE root_id=?""",
        (rid,),
    ).fetchone()
    if not summary:
        print(f"NO-SUMMARY {root}")
        return 2
    hissi = summary["hissi"] or ""
    occ = root_occurrences(con, rid)
    terms = make_terms(occ, root)

    # مقتطفات التفسير لكل آية فريدة
    ayat = {}
    tafsir_cache = {}
    for o in occ:
        key = (o["surah"], o["ayah"])
        if key in tafsir_cache:
            entry = tafsir_cache[key]
        else:
            row = con.execute(
                "SELECT chars, text FROM ibn_ashur_tafsir WHERE surah=? AND ayah=?",
                (o["surah"], o["ayah"]),
            ).fetchone()
            if row:
                excerpt, method, chars = tafsir_excerpt(row["text"], terms)
                entry = {
                    "chars_full": row["chars"],
                    "tafsir_excerpt": excerpt,
                    "tafsir_method": method,
                    "tafsir_chars": chars,
                }
            else:
                entry = {
                    "chars_full": 0,
                    "tafsir_excerpt": "",
                    "tafsir_method": "missing",
                    "tafsir_chars": 0,
                }
            tafsir_cache[key] = entry
        if key not in ayat:
            ayat[key] = {
                "surah": o["surah"],
                "ayah": o["ayah"],
                "ayah_text": o["ayah_text"],
                "text_imlaei": o["text_imlaei"],
                "text_uthmani": o["text_uthmani"],
                **entry,
                "occurrences": [],
            }
        ayat[key]["occurrences"].append(
            {
                "word_ayah_id": o["word_ayah_id"],
                "location": o["location"],
                "position": o["position"],
                "word_text": o["word_text"],
                "word_plain": o["word_plain"],
                "pos": o["pos"],
                "form": o["form"],
                "lemma_ar": o["lemma_ar"],
            }
        )

    archive = load_archive(root)
    arc_src = (archive or {}).get("sources", {})
    lexicons = [
        {
            "book_name": e.get("book_name"),
            "definition": e.get("definition") or "",
        }
        for e in (arc_src.get("root_meanings") or [])
        if isinstance(e, dict)
    ]
    mufradat = None
    for e in lexicons:
        if "المفردات" in (e.get("book_name") or ""):
            mufradat = e
            break
    furuq = [
        {"title": e.get("title"), "text": e.get("text") or ""}
        for e in (arc_src.get("furuq") or [])
        if isinstance(e, dict)
    ]
    maqayis = [
        {"title": e.get("title"), "text": e.get("text") or ""}
        for e in ((arc_src.get("maqayis") or {}).get("entries") or [])
        if isinstance(e, dict)
    ]
    archive_books = [e.get("book_name") for e in lexicons]

    bundle = {
        "root": root,
        "root_id": rid,
        "generated_at": summary["generated_at"],
        "summary_model": summary["model"],
        "origin_info": origin_info(hissi),
        "hissi": hissi,
        "tatawwur": summary["tatawwur"],
        "furuq": summary["furuq"],
        "hissi_refs": parse_refs(summary["hissi_refs"]),
        "tatawwur_refs": parse_refs(summary["tatawwur_refs"]),
        "furuq_refs": parse_refs(summary["furuq_refs"]),
        "occurrences_count": len(occ),
        "occurrences": [
            {
                "word_ayah_id": o["word_ayah_id"],
                "location": o["location"],
                "surah": o["surah"],
                "ayah": o["ayah"],
                "position": o["position"],
                "word_text": o["word_text"],
                "word_plain": o["word_plain"],
                "pos": o["pos"],
                "form": o["form"],
                "lemma_ar": o["lemma_ar"],
            }
            for o in occ
        ],
        "ayat": [ayat[k] for k in sorted(ayat)],
        "archive": {
            "found": bool(archive),
            "books": archive_books,
            "lexicons": lexicons,
            "mufradat": mufradat,
            "furuq": furuq,
            "maqayis": maqayis,
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    total_full = sum(a["chars_full"] for a in bundle["ayat"])
    total_ex = sum(a["tafsir_chars"] for a in bundle["ayat"])
    print(f"BUNDLE {out_path}")
    print(
        f"root={root} root_id={rid} occurrences={len(occ)} ayat={len(bundle['ayat'])}"
    )
    print(
        f"origin_info={bundle['origin_info']['basis']} count={bundle['origin_info']['count']}"
    )
    print(f"tafsir_full_chars={total_full} tafsir_excerpt_chars={total_ex}")
    print(
        f"archive_found={bool(archive)} books={len(archive_books)} "
        f"lexicons_chars={sum(len(x['definition']) for x in lexicons)} "
        f"mufradat={bool(mufradat)} furuq={len(furuq)} maqayis={len(maqayis)}"
    )
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
