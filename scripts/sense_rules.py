#!/usr/bin/env python3
"""ثوابت ومساعدات مشتركة لطبقة المعنى السياقي (docs/current/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md)."""

import glob
import hashlib
import json
import re
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
BACKUPS = BASE / "data" / "backups"
ROOT_ARCHIVE_DIR = BASE / "data" / "roots"
FINGERPRINT_FILE = BACKUPS / "root_ai_summary.sha256"

DIAC = set("ًٌٍَُِّْٰـ")
WS = re.compile(r"\s+")

ALLOWED_ORIGIN_BASIS = {
    "hissi_explicit",
    "hissi_other",
    "audited_inference",
    "non_analogical",
}
ALLOWED_EXCEPTION_REASONS = {"proper_name", "loanword", "morphology_anomaly", "other"}

# المصادر المسموحة لكل كتلة (تُطابق المنهجية §3)
DEV_SOURCES = {"المفردات", "الفروق", "المقاييس"}
HISSI_BOOK_HINTS = {
    "المقاييس": "maqayis",
    "الفروق": "furuq",
    "المفردات": "المفردات",
    "العين": "العين",
    "الصحاح": "صحاح",
    "المحكم": "محكم",
    "اللسان": "لسان",
    "التاج": "تاج",
    "أساس البلاغة": "أساس",
    "معجم لين": "انجليزي",
}

BANNED_NEGATIVE = re.compile(
    r"(لم يرد في|لم ترد في|غير وارد في|غير واردة في|لا يوجد في|لم نقف على|"
    r"لم يذكر المعجم|لا تتوفر شواهد|لم يثبت في)"
)


def strip_d(t: str) -> str:
    t = "".join(c for c in (t or "") if c not in DIAC)
    return re.sub(r"[أإآ]", "ا", t)


def normalize_ar(t: str) -> str:
    t = strip_d(t or "")
    return t.replace("ى", "ي")


def normalize_quote(t: str) -> str:
    """تطبيع للمقارنة النصية للشواهد: يحتفظ بالحروف العربية والأرقام فقط."""
    t = strip_d(t or "").replace("ى", "ي")
    t = re.sub(r"[^\u0621-\u064A0-9]+", " ", t)
    return WS.sub(" ", t).strip()


def normalize_preserve_len(t: str) -> str:
    """تطبيع يحافظ على الطول (لاستخراج نافذة من النص الأصلي بالفهرس)."""
    out = []
    for ch in t or "":
        if ch in DIAC:
            out.append(" ")
        elif ch in "أإآ":
            out.append("ا")
        elif ch == "ى":
            out.append("ي")
        elif ch == "ة":
            out.append("ه")
        elif ("\u0621" <= ch <= "\u064a") or ch.isdigit():
            out.append(ch)
        else:
            out.append(" ")
    return "".join(out)


def normalize_with_map(t: str):
    """يعيد (نص مطبّع، خريطة فهارس إلى النص الأصلي) — يحذف التشكيل بلا فراغات."""
    out, positions = [], []
    for i, ch in enumerate(t or ""):
        if ch in DIAC:
            continue
        if ch in "أإآ":
            ch = "ا"
        elif ch == "ى":
            ch = "ي"
        elif ch == "ة":
            ch = "ه"
        if ("\u0621" <= ch <= "\u064a") or ch.isdigit():
            out.append(ch)
        else:
            out.append(" ")
        positions.append(i)
    return "".join(out), positions


def ro_connect() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def rw_connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def root_fingerprint(con: sqlite3.Connection) -> str:
    """بصمة SHA-256 مستقرة لجدول root_ai_summary كاملاً (للتحقق من عدم تغيّره)."""
    h = hashlib.sha256()
    rows = con.execute(
        "SELECT root_id, hissi, tatawwur, furuq, hissi_refs, tatawwur_refs, "
        "furuq_refs, model, generated_at FROM root_ai_summary ORDER BY root_id"
    ).fetchall()
    for row in rows:
        h.update("\x1f".join("" if v is None else str(v) for v in row).encode("utf-8"))
        h.update(b"\x1e")
    return h.hexdigest()


def save_fingerprint(con: sqlite3.Connection, note: str = "") -> str:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    fp = root_fingerprint(con)
    payload = {"root_ai_summary_sha256": fp, "note": note}
    FINGERPRINT_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return fp


def load_saved_fingerprint() -> str | None:
    try:
        return json.loads(FINGERPRINT_FILE.read_text(encoding="utf-8"))[
            "root_ai_summary_sha256"
        ]
    except Exception:
        return None


def load_surahs(con: sqlite3.Connection):
    """يعيد (by_id, by_norm): اسم/رقم السورة وعدد آياتها."""
    by_id, by_norm = {}, {}
    for row in con.execute("SELECT id, name_ar, ayah_count FROM surahs"):
        name = row["name_ar"].strip()
        rec = {"id": row["id"], "name": name, "ayah_count": row["ayah_count"]}
        by_id[row["id"]] = rec
        by_norm[normalize_ar(name)] = rec
        by_norm[normalize_ar(name.replace(" ", ""))] = rec
    return by_id, by_norm


def has_bare_citation(text):
    """يفحص وجود نمط «رقم:رقم» دون regex قد يسبب تراجعاً غير خطي."""
    s = text or ""
    n = len(s)
    i = 0
    while i < n:
        if not s[i].isdecimal():
            i += 1
            continue
        j = i
        while j < n and s[j].isdecimal():
            j += 1
        k = j
        while k < n and s[k].isspace():
            k += 1
        if k < n and s[k] == ":":
            k += 1
            while k < n and s[k].isspace():
                k += 1
            start = k
            while k < n and s[k].isdecimal():
                k += 1
            if k > start:
                return True
        i = j
    return False


def parse_ayah_ref(ref: str, by_norm: dict):
    """يحلل مرجع آية: 'سورة: آية' أو 'التحرير والتنوير: سورة: آية'.

    يعيد dict {source, surah_id, surah, ayah, valid} أو None إن لم يكن مرجع آية.
    """
    s = (ref or "").strip()
    source = ""
    body = s
    tafsir_prefix = "التحرير والتنوير"
    if s.startswith(tafsir_prefix):
        rest = s[len(tafsir_prefix) :].lstrip()
        if rest.startswith(":"):
            source = tafsir_prefix
            body = rest[1:].strip()
    if ":" not in body:
        return None
    name, num_s = body.rsplit(":", 1)
    name = name.strip()
    num_s = num_s.strip()
    if not name or not num_s.isdecimal():
        return None
    num = int(num_s)
    rec = by_norm.get(normalize_ar(name)) or by_norm.get(
        normalize_ar(name.replace(" ", ""))
    )
    if not rec:
        return None
    valid = 1 <= num <= rec["ayah_count"]
    return {
        "source": source,
        "surah_id": rec["id"],
        "surah": rec["name"],
        "ayah": num,
        "valid": valid,
    }


NUM_WORD_FORMS = {
    2: r"(?:اصلان|اصلين)",
    3: r"(?:ثلاثة|ثلاث)",
    4: r"(?:اربعة|اربعه|اربع)",
    5: r"(?:خمسة|خمس)",
    6: r"(?:ستة|ست)",
    7: r"(?:سبعة|سبع)",
    8: r"(?:ثمانية|ثمان)",
    9: r"(?:تسعة|تسع)",
    10: r"(?:عشرة|عشر)",
}
NON_ANALOGICAL_PHRASES = [
    "لا تنقاس",
    "لا ينقاس",
    "لا يقاس",
    "غير منقاس",
    "مما لا ينقاس",
    "لا تكاد تنقاس",
]


def origin_info(hissi: str):
    """يستخرج عدد الأصول (أو عدم الانقياس) من hissi وفق قواعد §4 من المنهجية."""
    lines = [ln.strip() for ln in (hissi or "").splitlines() if ln.strip()]
    first_line = lines[0] if lines else ""

    def detect(text):
        n = normalize_ar(text)
        for cnt, num_form in NUM_WORD_FORMS.items():
            if cnt == 2:
                continue
            pat = re.compile(
                rf"({num_form}\s+(?:اصول|ابواب)|(?:اصول|ابواب)\s+{num_form})"
            )
            m = pat.search(n)
            if m:
                return cnt, m.group(1)
        m = re.search(r"(?<![\u0621-\u064a])(اصلان|اصلين)(?![\u0621-\u064a])", n)
        if m:
            return 2, m.group(1)
        if "اصل واحد" in n:
            return 1, "اصل واحد"
        return None, None

    cnt, phrase = detect(first_line)
    if cnt is not None:
        return {
            "basis": "hissi_explicit",
            "count": cnt,
            "phrase": phrase,
            "first_line": first_line,
        }
    cnt, phrase = detect(hissi)
    if cnt is not None:
        return {
            "basis": "hissi_other",
            "count": cnt,
            "phrase": phrase,
            "first_line": first_line,
        }
    nh = normalize_ar(hissi)
    for phrase in NON_ANALOGICAL_PHRASES:
        if normalize_ar(phrase) in nh:
            return {
                "basis": "non_analogical",
                "count": None,
                "phrase": phrase,
                "first_line": first_line,
            }
    return {
        "basis": "audited_inference",
        "count": None,
        "phrase": None,
        "first_line": first_line,
    }


def load_archive(root: str):
    p = ROOT_ARCHIVE_DIR / root[0] / f"{root}.json"
    if not p.exists():
        cands = glob.glob(str(ROOT_ARCHIVE_DIR / "*" / f"{root}.json"))
        if not cands:
            return None
        p = Path(cands[0])
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def archive_quote_texts(archive) -> list[str]:
    """نصوص أرشيف الجذر المطبيعّة للبحث عن الشواهد."""
    if not archive:
        return []
    src = archive.get("sources", {})
    parts = []
    for e in src.get("root_meanings") or []:
        if isinstance(e, dict):
            parts.append(e.get("definition") or "")
    for e in (src.get("maqayis") or {}).get("entries") or []:
        parts.append((e or {}).get("text") or "")
    for key in ("furuq", "basair", "nuzha", "damghani"):
        for e in src.get(key) or []:
            if isinstance(e, dict):
                parts.append(e.get("text") or "")
    umda = src.get("umda") or {}
    for page in umda.get("pages") or []:
        if isinstance(page, dict):
            parts.append(page.get("text") or "")
    return [normalize_quote(x) for x in parts if x]


def archive_has_source(citation: str, archive, hissi_refs: list[str]) -> bool:
    """يتحقق أن المصدر مستشهد به في hissi وأن له مادة فعلية في الأرشيف."""
    cite = (citation or "").strip()
    if ":" in cite and not cite.startswith("التحرير والتنوير"):
        # قد يكون مرجع آية أو مصدراً بذيل؛ نأخذ الرأس
        head = cite.split(":")[0].strip()
    else:
        head = cite
    hn = normalize_ar(head)
    if not any(normalize_ar(str(r)) == hn for r in (hissi_refs or [])):
        return False
    if not archive:
        return False
    src = archive.get("sources", {})
    books = [
        normalize_ar(e.get("book_name") or "")
        for e in (src.get("root_meanings") or [])
        if isinstance(e, dict)
    ]
    if "مقاييس" in hn:
        return bool((src.get("maqayis") or {}).get("entries"))
    if "فروق" in hn:
        return bool(src.get("furuq"))
    for key, hint in HISSI_BOOK_HINTS.items():
        if normalize_ar(key) == hn:
            return any(normalize_ar(hint) in b for b in books)
    return any(hn in b for b in books)


def has_source_material_dev(citation: str, archive) -> bool:
    """وجود مادة أصلية للمصدر في أرشيف الجذر لأي موضع في development."""
    if not archive:
        return False
    src = archive.get("sources", {})
    cn = normalize_ar((citation or "").split(":", 1)[0].strip())
    if "مقاييس" in cn:
        return bool((src.get("maqayis") or {}).get("entries"))
    if "فروق" in cn:
        return bool(src.get("furuq"))
    books = [
        normalize_ar(e.get("book_name") or "")
        for e in (src.get("root_meanings") or [])
        if isinstance(e, dict)
    ]
    if not books:
        return False
    for key, hint in HISSI_BOOK_HINTS.items():
        nk = normalize_ar(key)
        if nk == cn:
            hint_n = normalize_ar(hint)
            if any(hint_n in b for b in books):
                return True
    return any(cn and cn in b for b in books)


def parse_refs(raw):
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, str):
        try:
            d = json.loads(raw)
            return [str(x) for x in d] if isinstance(d, list) else []
        except Exception:
            return []
    return []


def root_occurrences(con: sqlite3.Connection, root_id: int):
    """كل مواضع الجذر مع بيانات العرض (word_ayah_id هو المفتاح القانوني)."""
    rows = con.execute(
        """SELECT m.word_ayah_id, wa.ayah_id, wa.location, a.surah, a.ayah,
                  wa.position, w.text AS word_text, w.text_plain AS word_plain,
                  m.pos, m.form, l.lemma_ar,
                  a.text_imlaei, a.text_uthmani,
                  COALESCE(a.text_imlaei, a.text_uthmani_plain, a.text_uthmani) AS ayah_text
           FROM word_morphology m
           JOIN word_ayah wa ON wa.id = m.word_ayah_id
           JOIN words w ON w.id = wa.word_id
           JOIN ayat a ON a.id = wa.ayah_id
           LEFT JOIN lemmas l ON l.id = m.lemma_id
           WHERE m.root_id = ?
           ORDER BY a.surah, a.ayah, wa.position""",
        (root_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def resolve_root(con: sqlite3.Connection, root_arg: str):
    if str(root_arg).isdigit():
        row = con.execute(
            "SELECT id, root FROM roots WHERE id=?", (int(root_arg),)
        ).fetchone()
    else:
        row = con.execute(
            "SELECT id, root FROM roots WHERE root=?", (root_arg,)
        ).fetchone()
    return (row["id"], row["root"]) if row else (None, None)
