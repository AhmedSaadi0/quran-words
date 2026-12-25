#!/usr/bin/env python3
"""أرشفة مصادر الجذر كاملة: python3 scripts/collect_root_sources.py <root> [options]

يجمع كامل المواد المستشارة للجذر دون نقص ويحفظها في:
    data/roots/<الحرف الأول>/<الجذر>.json
مصادر الاستخراج مطابقة لجدول خريطة المصادر في
docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md (§3/§7)، مع ربط الرباعي المضعّف
وجدول الإبدال الموثّق في data/maqayis_index.json، وتسجيل maqayis_note عند الغياب.
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
OUTBASE = BASE / "data" / "roots"
METHODOLOGY = "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md/3.0"

DIAC = set("ًٌٍَُِّْٰـ")
WS = re.compile(r"\s+")

SOURCE_BOOK_NAMES = {
    "ayn": "كتاب العين للخليل بن أحمد الفراهيدي",
    "sihah": "تاج اللغة وصِحاح العربية للجوهري",
    "muhkam": "المحكم والمحيط الأعظم لابن سيده الأندلسي",
    "lisan": "لسان العرب لابن منظور",
    "taj": "تاج العروس لمرتضى الزبيدي",
    "asas": "أساس البلاغة للزمخشري",
    "mufradat": "المفردات في غريب القرآن للراغب الأصفهاني",
}

# A root may have its material under an inflectional variant in sources.db.
SOURCE_ROOT_ALIASES = {
    "كان": ["كون"],
}


def load_meaning_rows(con, root, rid):
    """Full lexicon entries from sources.db, with root_meanings as fallback."""
    out, covered = [], set()
    sdb = BASE / "data" / "sources.db"
    if sdb.exists():
        sc = sqlite3.connect(f"file:{sdb}?mode=ro", uri=True)
        sc.row_factory = sqlite3.Row
        for code, name in SOURCE_BOOK_NAMES.items():
            book = sc.execute(
                "SELECT id, source_url FROM books WHERE code=?", (code,)
            ).fetchone()
            if not book:
                continue
            wanted = [root] + SOURCE_ROOT_ALIASES.get(root, [])
            marks = ",".join("?" for _ in wanted)
            rows = sc.execute(
                f"SELECT headword, text FROM entries WHERE book_id=? "
                f"AND root IN ({marks}) ORDER BY id",
                (book["id"], *wanted),
            ).fetchall()
            if not rows:
                continue
            covered.add(name)
            definition = "\n\n".join(
                f"## {e['headword']}\n\n{e['text']}" for e in rows
            )
            out.append({
                "book_name": name,
                "definition": definition,
                "source_url": book["source_url"],
                "entry_headword": rows[0]["headword"],
            })
        sc.close()
    for m in con.execute(
        "SELECT book_name, definition, source_url FROM root_meanings WHERE root_id=?",
        (rid,),
    ):
        if m["book_name"] in covered:
            continue
        out.append({
            "book_name": m["book_name"],
            "definition": m["definition"],
            "source_url": m["source_url"],
        })
    return out


def strip_d(t):
    t = "".join(c for c in (t or "") if c not in DIAC)
    return re.sub(r"[أإآ]", "ا", t)


def norm_root(t):
    return strip_d(t).replace("ة", "ه").replace("ـ", "")


def norm_maqayis(t):
    """تطبيع إملائي للمقارنة مع عناوين المقاييس (ى/ي، ة/ه، الهمزات)."""
    return norm_root(t).replace("ى", "ي")


def load_entries(path):
    d = json.load(open(path, encoding="utf-8-sig"))
    return d.get("entries", [])


def load_entries_optional(path):
    """مصادرُ الأقسام المعطَّلة اختيارية صامتة: لا توقف الجمع إن غابت."""
    try:
        return load_entries(path)
    except FileNotFoundError:
        return []
    except Exception:
        return []


def load_json_optional(path):
    try:
        return json.load(open(path, encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except Exception:
        return {}


def quad_base(root):
    """الرباعي المضعّف C1 C2 C1 C2 ⇒ بابه الثنائي C1 C2 (§7/2)."""
    r = norm_maqayis(root)
    if len(r) == 4 and r[0] == r[2] and r[1] == r[3]:
        return r[:2]
    return ""


def doubled_base(root):
    """الثلاثي المضعّف C1 C2 C2 ⇒ باب المقاييس الثنائي C1 C2 (§7/2 قياسًا)."""
    r = norm_maqayis(root)
    if len(r) == 3 and r[1] == r[2]:
        return r[:2]
    return ""


def resolve_maqayis(root, mq_index, mq_by_key, extra_titles):
    """يعيد (مفتاح المدخل، طريقة الربط، ملاحظة) وفق §7/2–4."""
    # الفهرس هو المصدر الأول للربط (يحمل method الموثقة).
    idx_entry = (mq_index.get("index") or {}).get(root)
    if isinstance(idx_entry, dict) and idx_entry.get("entry"):
        key = norm_maqayis(idx_entry["entry"])
        if key in mq_by_key:
            return key, idx_entry.get("method", "exact"), ""
    rr = norm_maqayis(root)
    if rr in mq_by_key:
        return rr, ("exact" if mq_by_key[rr]["title"] == root else "normalized"), ""
    q = quad_base(root)
    if q and q in mq_by_key:
        return q, "quad", ""
    d = doubled_base(root)
    if d and d in mq_by_key:
        return d, "doubled", ""
    alias = (mq_index.get("aliases") or {}).get(root)
    if isinstance(alias, dict):
        alias = alias.get("entry")
    if alias and norm_maqayis(alias) in mq_by_key:
        return norm_maqayis(alias), "alias", ""
    for alt in extra_titles or []:
        na = norm_maqayis(alt)
        if na in mq_by_key:
            return na, "manual", ""
    return "", "", (
        "لا مدخل مباشر للجذر في المقاييس، ولا ربط رباعي مضعّف، "
        "ولا إحالة إبدال موثّقة في maqayis_index.json؛ "
        "يُتجاوز بصمت ويُعتمد على العين والصحاح والمحكم واللسان (§7/4)."
    )


SUFFIXES = ("ة", "ا", "ان", "ين", "ون", "ات", "ية", "وا", "و", "ي", "اء")
LEAD = "وفبكل"


def strip_lead(t):
    for _ in range(4):
        if len(t) > 1 and t[0] in LEAD:
            t = t[1:]
        elif t.startswith("ال") and len(t) > 2:
            t = t[2:]
        else:
            break
    return t


def topical(token, root):
    """هل اللفظة صيغة صرفية من الجذر (بعد تجريد السوابق واللواحق)؟"""
    t = strip_lead(token)
    if t == root:
        return True
    for suf in ("ك", "ه", "ها", "هم", "هن", "كم", "نا"):
        if t.endswith(suf) and len(t) - len(suf) >= len(root):
            t = t[: -len(suf)]
            break
    if t == root:
        return True
    if t.startswith(root) and t[len(root) :] in SUFFIXES:
        return True
    if t.startswith("أ") and t[1:] == root:
        return True
    return False


def title_topical(title, root):
    toks = re.split(r"[\s«»\"'()\[\]{}|/:؛،,.—–-]+", title)
    return any(topical(t, root) for t in toks if t)


def damghani_match(title, root):
    """يطابق عنوان الدامغاني: حروف مفرقة في الصدر تحدد الجذر، وإلا مطابقة الصدر."""
    head = title.split(" على ")[0]
    head = re.sub(r"[~()0-9]", "", head).strip()
    spaced = re.findall(r"[ء-ي](?: [ء-ي])+", head)
    if spaced:
        cand = norm_root(spaced[-1].replace(" ", ""))
        if cand == norm_root(root):
            return True, "spaced-letters:" + spaced[-1]
        return False, ""
    if norm_root(head) == norm_root(root):
        return True, "head-exact"
    return False, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--cited-umda", nargs="*", default=[])
    ap.add_argument("--cited-basair", nargs="*", default=[])
    ap.add_argument("--cited-nuzha", nargs="*", default=[])
    ap.add_argument("--cited-damghani", nargs="*", default=[])
    ap.add_argument("--cited-furuq", nargs="*", default=[])
    ap.add_argument("--cited-ayahs", nargs="*", default=[])  # surah:ayah
    ap.add_argument("--maqayis-titles", nargs="*", default=[],
                    help="عناوينُ «المقاييس» البديلة للجذر (حين يقع المدخل تحت لفظٍ آخر: رضو←رضى)")
    a = ap.parse_args()
    root = a.root

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    r = con.execute(
        "SELECT id, occurrences_count FROM roots WHERE root=?", (root,)
    ).fetchone()
    if not r:
        sys.exit("root not found: " + root)
    rid, occ = r["id"], r["occurrences_count"]
    log = []

    # 1) المصادر المعجمية: sources.db أولاً، ثم root_meanings للناقص (ومنها لين)
    meanings = []
    sys.path.insert(0, str(BASE / "scripts"))
    try:
        from lane_filter import clean as lane_clean
    except Exception:
        lane_clean = None
    for item in load_meaning_rows(con, root, rid):
        if "الإنجليزي" in (item["book_name"] or "") and lane_clean:
            kept, dropped = lane_clean(root, item["definition"])
            item["definition_cleaned"] = kept
            item["dropped_heads"] = dropped
        meanings.append(item)
    log.append(f"meanings: {len(meanings)} rows")

    # 2) المقاييس: مطابقة مباشرة ← رباعي مضعّف ← إبدال موثّق (§7/2–4)
    mq = load_entries_optional(BASE / "data/sources_json/maqayis_21710.json")
    mq_idx = load_json_optional(BASE / "data/maqayis_index.json")
    mq_by_key = {}
    for e in mq:
        mq_by_key.setdefault(norm_maqayis(e.get("title", "")), e)
    mq_key, mq_method, mq_note = resolve_maqayis(
        root, mq_idx, mq_by_key, a.maqayis_titles
    )
    mq_entry = mq_by_key.get(mq_key) if mq_key else None
    mq_hits = [mq_entry] if mq_entry else []
    maqayis = {
        "index": mq_idx.get("index", {}).get(root),
        "method": mq_method or "absent",
        "entries": [
            {
                "id": e["id"],
                "title": e["title"],
                "text": e["text"],
                "match": mq_method,
            }
            for e in mq_hits
        ],
    }
    if mq_note:
        maqayis["note"] = mq_note
    log.append(
        f"maqayis: {len(mq_hits)} entries (method={mq_method or 'absent'})"
    )

    # 3) العمدة: مصدرٌ معطَّل في 3.0، يُجمع اختياريًّا وصامتًا إن وُجد (§3).
    ui = load_json_optional(BASE / "data/umda_index.json")
    uidx = ui.get("index", {})
    umda_pages = {
        e["id"]: e
        for e in load_entries_optional(BASE / "data/sources_json/umda_17829.json")
    }
    umda = {
        "index_entry": uidx.get(root),
        "pages": [
            {
                "id": pid,
                "title": umda_pages[pid].get("title", ""),
                "text": umda_pages[pid].get("text", ""),
            }
            for pid in a.cited_umda
            if pid in umda_pages
        ],
    }

    # 4) البصائر/النزهة/الدامغاني/الفروق: مطابقة العناوين + المستشهد.
    #    الثلاثة الأولى معطَّلة في 3.0، فتبقى اختيارية صامتة إن غابت ملفاتها.
    def collect(path, match_fn, cited):
        out, seen = [], set()
        entries = load_entries_optional(path)
        for e in entries:
            ok, why = match_fn(e.get("title", ""))
            if ok:
                out.append(
                    {
                        "id": e["id"],
                        "title": e.get("title", ""),
                        "text": e.get("text", ""),
                        "match": why,
                    }
                )
                seen.add(e["id"])
        by_id = {e["id"]: e for e in entries}
        for cid in cited:
            if cid in by_id and cid not in seen:
                e = by_id[cid]
                out.append(
                    {
                        "id": e["id"],
                        "title": e.get("title", ""),
                        "text": e.get("text", ""),
                        "match": "cited",
                    }
                )
        return out

    sr = strip_d(root)
    basair = collect(
        BASE / "data/sources_json/basair_9856.json",
        lambda t: (
            (True, "topic-header")
            if ("بصيرة" in t[:15] and title_topical(strip_d(t), strip_d(root)))
            else (False, "")
        ),
        a.cited_basair,
    )
    nuzha = collect(
        BASE / "data/sources_json/nuzha_6334.json",
        lambda t: (True, "title") if sr in strip_d(t) else (False, ""),
        a.cited_nuzha,
    )
    damghani = collect(
        BASE / "data/sources_json/damghani_0034085.json",
        lambda t: damghani_match(t, root),
        a.cited_damghani,
    )
    furuq_formula = re.compile(r"\b[وفبك]?قول(ك|ه|ها|هم|هن|كم|نا|ي)\b")
    furuq = collect(
        BASE / "data/sources_json/furuq_salim_10414.json",
        lambda t: (
            (True, "topical")
            if title_topical(furuq_formula.sub("", strip_d(t)), strip_d(root))
            else (False, "")
        ),
        a.cited_furuq,
    )
    log.append(
        f"basair={len(basair)} nuzha={len(nuzha)} damghani={len(damghani)} furuq={len(furuq)}"
    )

    # 5) الصرف
    masadir = [
        dict(m)
        for m in con.execute(
            "SELECT masdar_ar, pattern, source FROM masadir WHERE root_id=?", (rid,)
        )
    ]
    derivatives = [
        dict(m)
        for m in con.execute(
            "SELECT form_ar, pattern, derivative_type, pos, is_quranic FROM derivatives WHERE root_id=?",
            (rid,),
        )
    ]

    # 6) الآيات الكاملة للجذر + التفسير للآيات المستشهدة
    ayat = [
        {"surah": x["surah"], "ayah": x["ayah"], "text": x["text_uthmani"]}
        for x in con.execute(
            """SELECT DISTINCT a.surah, a.ayah, a.text_uthmani FROM ayat a
                   JOIN word_ayah wa ON wa.ayah_id=a.id
                   JOIN word_morphology wm ON wm.word_ayah_id=wa.id
                   WHERE wm.root_id=? ORDER BY a.surah, a.ayah""",
            (rid,),
        )
    ]
    tafsir = []
    for sa in a.cited_ayahs:
        s, ay = sa.split(":")
        t = con.execute(
            "SELECT text FROM ibn_ashur_tafsir WHERE surah=? AND ayah=?",
            (int(s), int(ay)),
        ).fetchone()
        if t:
            tafsir.append({"surah": int(s), "ayah": int(ay), "text": t["text"]})
    log.append(f"ayat={len(ayat)} tafsir={len(tafsir)}")

    # 7) ليدز: شفرات الجذر من segments ثم أسطر المدونة
    codes = set()
    for (seg,) in con.execute(
        "SELECT segments FROM word_morphology WHERE root_id=?", (rid,)
    ):
        try:
            for part in json.loads(seg or "[]"):
                rc = (part.get("features") or {}).get("root")
                if rc:
                    codes.add(rc)
        except Exception:
            pass
    leeds = []
    lp = BASE / "data/sources_raw/corpus_leeds/quranic-corpus-morphology-0.4.txt"
    if lp.exists() and codes:
        pats = [re.compile(r"ROOT:" + re.escape(c) + r"(\||$)") for c in codes]
        with open(lp, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#"):
                    continue
                if any(p.search(line) for p in pats):
                    leeds.append(line.rstrip("\n"))
    log.append(f"leeds_codes={sorted(codes)} lines={len(leeds)}")

    # 8) الإحصاء
    forms = [
        {"form": x[0], "count": x[1]}
        for x in con.execute(
            """SELECT w.text_plain, COUNT(*) c FROM words w JOIN word_ayah wa ON wa.word_id=w.id
           JOIN word_morphology wm ON wm.word_ayah_id=wa.id WHERE wm.root_id=?
           GROUP BY w.text_plain ORDER BY c DESC LIMIT 10""",
            (rid,),
        )
    ]
    surahs = [
        {"surah": x[0], "count": x[1]}
        for x in con.execute(
            """SELECT s.name_ar, COUNT(*) c FROM word_morphology wm
           JOIN word_ayah wa ON wa.id=wm.word_ayah_id JOIN ayat at ON at.id=wa.ayah_id
           JOIN surahs s ON s.id=at.surah WHERE wm.root_id=?
           GROUP BY s.name_ar ORDER BY c DESC""",
            (rid,),
        )
    ]

    bundle = {
        "root": root,
        "root_id": rid,
        "occurrences_count": occ,
        "first_letter": root[0],
        "methodology": METHODOLOGY,
        "collected_at": date.today().isoformat(),
        "maqayis_note": mq_note or None,
        "sources": {
            "root_meanings": meanings,
            "maqayis": maqayis,
            "umda": umda,
            "basair": basair,
            "nuzha": nuzha,
            "damghani": damghani,
            "furuq": furuq,
            "masadir": masadir,
            "derivatives": derivatives,
            "ayat": ayat,
            "ibn_ashur": tafsir,
            "leeds": leeds,
            "stats": {"forms": forms, "surahs": surahs},
        },
        "queries_log": log,
    }
    out = OUTBASE / root[0] / f"{root}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(bundle, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"WROTE {out} bytes={out.stat().st_size}")
    for line in log:
        print(" -", line)


if __name__ == "__main__":
    main()
