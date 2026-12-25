#!/usr/bin/env python3
"""بوابة المنهجية 3.0: python3 scripts/gate_root.py <json> <root> [--strict]

تطبق معايير القبول §5 من docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md على الحمولة
النشطة وحدها: `hissi`, `tatawwur`, `furuq` ومراجعها الثلاثة.
خروج 0 = PASS (مع طباعة التحذيرات غير المانعة إن وجدت)، 1 = FAIL مع طباعة
المخالفات واستدعاء save_for_review.py.
"""

import itertools
import json
import re
import sqlite3
import sys
from pathlib import Path

from safe_paths import TMP_BASES, safe_input_path  # noqa: E402
from sense_rules import has_bare_citation  # noqa: E402
from gate_rules import (  # noqa: E402  (المسار يُضاف عند التشغيل من scripts/)
    normalize_ar,
    strip_d,
    KEYS,
    SECTIONS,
    REF_OF,
    STD_SENTENCE,
    MAX_SECTION_LEN,
    WARN_SECTION_LEN,
    TEMPLATE_PHRASES,
    KALIMA_PHRASE,
    SEC7_ABSTRACTION_TERMS,
    SEC7_SUSPECT_TERMS,
    SEC7_PATTERN_MARKERS,
    HISSI_BLOCK_TERMS,
    HISSI_IMPURITY_EXCEPTIONS,
    term_pattern,
    HISSI_SUSPECT_TERMS,
    BANNED_HISSI_SOURCES,
    BANNED_SOURCE_PHRASES,
    NEGATIVE_FILLER_PAT,
    SOURCE_HINTS,
    MULTI_CORE_PAT,
    MULTI_CORE_REQUIRED,
    BRANCH_IMAGES,
    ORIGIN_HINTS,
)

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "quran_words.db"
con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)

SURAHS = [
    "الفاتحة",
    "البقرة",
    "آل عمران",
    "النساء",
    "المائدة",
    "الأنعام",
    "الأعراف",
    "الأنفال",
    "التوبة",
    "يونس",
    "هود",
    "يوسف",
    "الرعد",
    "إبراهيم",
    "الحجر",
    "النحل",
    "الإسراء",
    "الكهف",
    "مريم",
    "طه",
    "الأنبياء",
    "الحج",
    "المؤمنون",
    "النور",
    "الفرقان",
    "الشعراء",
    "النمل",
    "القصص",
    "العنكبوت",
    "الروم",
    "لقمان",
    "السجدة",
    "الأحزاب",
    "سبأ",
    "فاطر",
    "يس",
    "الصافات",
    "ص",
    "الزمر",
    "غافر",
    "فصلت",
    "الشورى",
    "الزخرف",
    "الدخان",
    "الجاثية",
    "الأحقاف",
    "محمد",
    "الفتح",
    "الحجرات",
    "ق",
    "الذاريات",
    "الطور",
    "النجم",
    "القمر",
    "الرحمن",
    "الواقعة",
    "الحديد",
    "المجادلة",
    "الحشر",
    "الممتحنة",
    "الصف",
    "الجمعة",
    "المنافقون",
    "التغابن",
    "الطلاق",
    "التحريم",
    "الملك",
    "القلم",
    "الحاقة",
    "المعارج",
    "نوح",
    "الجن",
    "المزمل",
    "المدثر",
    "القيامة",
    "الإنسان",
    "المرسلات",
    "النبأ",
    "النازعات",
    "عبس",
    "التكوير",
    "الانفطار",
    "المطففين",
    "الانشقاق",
    "البروج",
    "الطارق",
    "الأعلى",
    "الغاشية",
    "الفجر",
    "البلد",
    "الشمس",
    "الليل",
    "الضحى",
    "الشرح",
    "التين",
    "العلق",
    "القدر",
    "البينة",
    "الزلزلة",
    "العاديات",
    "القارعة",
    "التكاثر",
    "العصر",
    "الهمزة",
    "الفيل",
    "قريش",
    "الماعون",
    "الكوثر",
    "الكافرون",
    "النصر",
    "المسد",
    "الإخلاص",
    "الفلق",
    "الناس",
]
SURAH_NORM = {strip_d(s).replace(" ", ""): s for s in SURAHS}
SURAH_ID = {r[0]: r[1] for r in con.execute("SELECT name_ar, id FROM surahs")}
SURAH_AYAH_COUNT = {
    r[0]: r[1] for r in con.execute("SELECT name_ar, ayah_count FROM surahs")
}
SURAH_PAT = "|".join(sorted(SURAHS, key=len, reverse=True))
SURAH_PAT_STRIP = "|".join(sorted({strip_d(s) for s in SURAHS}, key=len, reverse=True))

FORBIDDEN_HISSI_TERMS = HISSI_BLOCK_TERMS
FORBIDDEN_IN_HISSI = FORBIDDEN_HISSI_TERMS

# 2.3 (معدّل §3): يمنع أي عزو قرآني بالاسم داخل الحسي.
HISSI_QURAN_PAT = r"(%s)\s*:\s*\d+" % SURAH_PAT

# ── التحذيرات غير المانعة ───────────────────────────────────────────────────
WARNING_PREFIXES = ("WARN-",)
WARNING_FLAGS = {"HISSI-SUSPECT-TERMS"}


def is_warning(flag):
    if any(flag.startswith(p) for p in WARNING_PREFIXES):
        return True
    return any(flag == w or flag.startswith(w + ":") for w in WARNING_FLAGS)


def blocking_flags(flags):
    return [f for f in flags if not is_warning(f)]


def warning_flags(flags):
    return [f for f in flags if is_warning(f)]


def _flag_context(text, start, end, radius=45):
    return re.sub(r"\s+", " ", text[max(0, start - radius) : end + radius]).strip()


def check_hissi_impurity(hissi_text):
    """يعيد (رايات الرفض القطعي، رايات المراجعة غير المانعة) لمتن hissi."""
    blocking, warnings = [], []
    if not isinstance(hissi_text, str) or not hissi_text.strip():
        return blocking, warnings
    normalized = normalize_ar(hissi_text)
    # العبارات الزمنية المشروعة تُمسح قبل الفحص: «قبل البعثة» و«قبل الإسلام».
    for phrase in HISSI_IMPURITY_EXCEPTIONS:
        normalized = normalized.replace(normalize_ar(phrase), " ")

    for term in HISSI_BLOCK_TERMS:
        pat = term_pattern(term)
        if pat is None:
            continue
        m = pat.search(normalized)
        if m:
            ctx = _flag_context(normalized, m.start(), m.end())
            blocking.append(f"HISSI-IMPURITY: {term} @ «{ctx}»")

    if re.search(HISSI_QURAN_PAT, hissi_text):
        blocking.append("HISSI-QURAN-CITE")

    # المفردات المشتركة لا تُفحص داخل الأقواس المرجعية (مثل [كتاب العين]).
    body = re.sub(r"\[[^\]]*\]", " ", hissi_text)
    nbody = normalize_ar(body)
    for term in HISSI_SUSPECT_TERMS:
        pat = term_pattern(term)
        if pat is None:
            continue
        m = pat.search(nbody)
        if m:
            ctx = _flag_context(nbody, m.start(), m.end())
            warnings.append(f"HISSI-SUSPECT-TERMS: {term} @ «{ctx}»")
    return list(dict.fromkeys(blocking)), list(dict.fromkeys(warnings))


def check_hissi_purity(hissi_text):
    """توافق خلفي: يعيد (سليم؟، رسالة/راية أولى)."""
    blocking, _warnings = check_hissi_impurity(hissi_text)
    if blocking:
        return False, blocking[0]
    return True, "سليم"


def check_hissi_banned_sources(payload):
    """§5: حظر مصادر التطور/التفسير/الفروق في مرجع hissi ومتنه."""
    flags = []
    refs = payload.get("hissi_refs", [])
    if isinstance(refs, str):
        refs = [refs]
    for ref in refs if isinstance(refs, list) else []:
        nr = normalize_ar(str(ref))
        for banned in BANNED_HISSI_SOURCES:
            if normalize_ar(banned) in nr:
                flags.append(f"HISSI-BANNED-SOURCES: {banned}")
    text = payload.get("hissi", "")
    if isinstance(text, str):
        for bracket in re.findall(r"\[(.*?)\]", text):
            nb = normalize_ar(bracket)
            for banned in BANNED_HISSI_SOURCES:
                if normalize_ar(banned) in nb:
                    flags.append(f"HISSI-BANNED-SOURCES: {banned}")
        ntext = normalize_ar(text)
        for phrase in BANNED_SOURCE_PHRASES:
            if normalize_ar(phrase) in ntext:
                flags.append(f"HISSI-BANNED-SOURCES: {phrase}")
    return list(dict.fromkeys(flags))


def _first_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[0] if lines else ""


def _opening_clause(hissi_text):
    """أول جملة من السطر الأول، قبل أدوات الاحتراز/السبب."""
    n = normalize_ar(_first_line(hissi_text))
    n = re.sub(r"^-\s*", "", n).replace("**", "")
    cut = len(n)
    for marker in ("بخلاف", "الناتج عن", "الناتجه عن"):
        i = n.find(normalize_ar(marker))
        if i != -1:
            cut = min(cut, i)
    return n[:cut]


def is_standard_sentence(text):
    if not isinstance(text, str) or not text.strip():
        return False
    return normalize_ar(text.strip().strip("* ")).rstrip(".") == normalize_ar(
        STD_SENTENCE
    ).rstrip(".")


def check_differential_first_line(hissi_text):
    """§5: الفارق الجذري — سطر أول متجاوز 80 حرفًا مع احتراز صريح.

    لا تُشترط عبارة «كل ما...» في 3.0، ولا يُشترط قالب لفظي بعينه.
    """
    if hissi_text is None:
        return False, "MISSING-DIFFERENTIAL-FIRST-LINE"
    text = (hissi_text or "").strip()
    if not text:
        return False, "MISSING-DIFFERENTIAL-FIRST-LINE"
    if is_standard_sentence(text):
        return True, "سليم"
    first_line = _first_line(text)
    if len(first_line) <= 80:
        return False, "MISSING-DIFFERENTIAL-FIRST-LINE"
    norm_first = normalize_ar(first_line)
    _opening = norm_first.split("الناتج عن")[0].split("الناتجه عن")[0]
    for _ban in ("ابتلاء", "محنه", "مشقه", "حصه", "نصيب", "ترتيل", "اعراض", "جور"):
        if normalize_ar(_ban) in _opening:
            return False, "MISSING-DIFFERENTIAL-FIRST-LINE"
    _first_sent = norm_first.split(".")[0]
    if normalize_ar("استعير") in _first_sent:
        return False, "HISSI-ISTIARA"
    if normalize_ar("بخلاف") not in norm_first:
        return False, "MISSING-DIFFERENTIAL-FIRST-LINE"
    return True, "سليم"


def check_negative_fillers(payload):
    pat = re.compile(normalize_ar(NEGATIVE_FILLER_PAT))
    std_norm = normalize_ar(STD_SENTENCE).rstrip(".")
    for f in SECTIONS:
        val = (payload or {}).get(f, "")
        if not isinstance(val, str) or not val.strip():
            continue
        if normalize_ar(val.strip().strip("* ")).rstrip(".") == std_norm:
            continue
        if pat.search(normalize_ar(val)):
            return False, "BANNED-NEGATIVE-FILLER"
    return True, "سليم"


def check_template_phrases(payload):
    """§4/§5: حظر «كلمة تدل» وحشو القوالب في الأقسام النشطة."""
    texts = [payload.get(k, "") for k in SECTIONS]
    blob = normalize_ar(" ".join(t if isinstance(t, str) else "" for t in texts))
    flags = []
    if normalize_ar(KALIMA_PHRASE) in blob:
        flags.append("TEMPLATE-KALIMA")
    if any(normalize_ar(p) in blob for p in TEMPLATE_PHRASES):
        flags.append("TEMPLATE-BOILERPLATE")
    return flags


def check_title_duplication(hissi_text):
    """§5/§9: منع تكرار «الأصل المادي العام» في السطر الأول."""
    if (
        normalize_ar(_first_line(hissi_text)).count(normalize_ar("الأصل المادي العام"))
        >= 2
    ):
        return ["TITLE-DUPLICATION"]
    return []


def _opening_body(hissi_text):
    """صدر السطر بعد نزع عنوان «الأصل المادي العام» مع إبقاء قوس النمط.

    مثال: «الأصل المادي العام (أصلان متباينان): ...» -> «(أصلان متباينان): ...»
    فلا يمر السطر لمجرد كلمة «مادي» في العنوان، ولا يُحرم من نمطه في القوس.
    """
    opening = _opening_clause(hissi_text)
    title = normalize_ar("الأصل المادي العام")
    return opening.replace(title, " ").strip()


def has_pattern_marker(opening):
    """هل صدر السطر يسمّي نمط الأصل؟ «حدّ» نمط حدّي مشروع بحدود الكلمة."""
    if any(normalize_ar(m) in opening for m in SEC7_PATTERN_MARKERS):
        return True
    # لا تلتقط «أحد» أو «حديد» أو «تحديد»؛ تقبل «حدّ» و«حدٍّ» و«حدّي».
    return bool(re.search(r"(?<![\u0621-\u064A])حد(?![\u0621-\u064A])", opening))


def check_sec7_first_line(hissi_text, strict=False):
    """§7: حظر تصدير السطر الأول بالتجريد/التعبد، وفحص نمط الأصل."""
    if not isinstance(hissi_text, str) or not hissi_text.strip():
        return ["MISSING-DIFFERENTIAL-FIRST-LINE"]
    if is_standard_sentence(hissi_text):
        return []
    opening = _opening_body(hissi_text)
    flags = []
    if any(normalize_ar(t) in opening for t in SEC7_ABSTRACTION_TERMS):
        flags.append("SEC7-ABSTRACTION")
    if strict and not has_pattern_marker(opening):
        flags.append("SEC7-PATTERN-MISSING")
    return flags


def sec7_review_flags(hissi_text):
    """إشارات §7 التي تحتاج مراجعة بشرية ولا تُسقط البطاقة آليًا."""
    if not isinstance(hissi_text, str) or not hissi_text.strip():
        return []
    opening = _opening_body(hissi_text)
    return (
        ["SEC7-SUSPECT"]
        if any(normalize_ar(t) in opening for t in SEC7_SUSPECT_TERMS)
        else []
    )


def _maqayis_text(archive):
    src = _archive_sources(archive)
    mq = src.get("maqayis") or {}
    ents = mq if isinstance(mq, list) else (mq.get("entries") or [])
    return " ".join((e.get("text") or "") for e in ents if isinstance(e, dict))


def check_multi_core(archive, hissi_text):
    """§5/§9: إن نصّت المقاييس على تعدد الأصول وجب ذكر العدد والأصول."""
    if not archive or not isinstance(hissi_text, str):
        return []
    mq_text = normalize_ar(_maqayis_text(archive))
    if not MULTI_CORE_PAT.search(mq_text):
        return []
    first = normalize_ar(_first_line(hissi_text))
    if any(normalize_ar(x) in first for x in MULTI_CORE_REQUIRED):
        return []
    return ["MULTI-CORE-MISSING"]


def warn_primary_branch(archive, hissi_text):
    """راية مراجعة غير مانعة: صورة فرعية في **صدر** السطر مع أصل وضعي/علاقي/حدّي.

    لا يكفي وجود كلمة مثل «ماء» في مثال داخل السطر؛ يجب أن تكون هي المصدر
    نفسه بعد عنوان «الأصل المادي العام».
    """
    if not archive or not isinstance(hissi_text, str):
        return []
    opening = _opening_clause(hissi_text)
    title = re.escape(normalize_ar("الأصل المادي العام"))
    m = re.search(title + r"(?:\s*\([^)]*\))?\s*[:\-–—]\s*(.+)", opening)
    phrase = m.group(1) if m else opening
    first = re.split(r"[،؛:.!؟\s]", phrase.strip(), maxsplit=1)[0].strip("*«»\"' ")
    if not first:
        return []
    branch = {normalize_ar(x) for x in BRANCH_IMAGES}
    first_n = normalize_ar(first)
    if first_n.startswith("ال"):
        first_n = first_n[2:]
    if first_n not in branch:
        return []
    mq_text = normalize_ar(_maqayis_text(archive))
    head = mq_text[:400]
    if (
        any(normalize_ar(x) in head for x in ORIGIN_HINTS)
        and normalize_ar("أصل") in head
    ):
        return ["WARN-PRIMARY-BRANCH-SUSPECT"]
    return []


def _archive_negative_proof(archive, section):
    """إثبات بحث سلبي موثق في الأرشيف لقسم لا مادة له."""
    if not isinstance(archive, dict):
        return False
    for key in ("negative_search", "sections_absent", "absent_sections"):
        proof = archive.get(key)
        if isinstance(proof, dict):
            v = proof.get(section)
            if v is True:
                return True
            if isinstance(v, dict) and v.get("checked") is True:
                return True
        if isinstance(proof, list) and section in proof:
            return True
    return False


def _archive_has_material_for_section(archive, section):
    sources = _archive_sources(archive)
    if not sources:
        return False
    if section == "hissi":
        keys = ("root_meanings", "maqayis")
    elif section == "tatawwur":
        keys = ("ibn_ashur", "root_meanings")
    elif section == "furuq":
        keys = ("furuq",)
    else:
        keys = ()
    return any(_archive_has_text(sources.get(k)) for k in keys)


def _archive_furuq_has_real_entry(archive):
    sources = _archive_sources(archive)
    furuq = sources.get("furuq")
    if isinstance(furuq, list):
        for e in furuq:
            txt = e.get("text", "") if isinstance(e, dict) else str(e)
            if txt and not is_standard_sentence(txt):
                return True
        return False
    if isinstance(furuq, dict):
        txt = furuq.get("text") or furuq.get("definition") or ""
        return bool(txt) and not is_standard_sentence(str(txt))
    return False


def check_archive_presence(archive):
    """§8: لا صياغة بلا أرشيف، والتمييز بين «مفقود» و«فارغ»."""
    if archive is None:
        return ["ARCHIVE-MISSING"]
    if not _archive_sources(archive):
        return ["ARCHIVE-EMPTY"]
    return []


def check_standard_sections(payload, archive):
    """§5: الجملة القياسية لا تُقبل إلا بدليل غياب مادة."""
    flags = []
    for sec in ("hissi", "tatawwur"):
        if not is_standard_sentence(payload.get(sec)):
            continue
        if archive is None:
            flags.append("STD-SENTENCE-NO-ARCHIVE:%s" % sec)
            continue
        if _archive_has_material_for_section(archive, sec):
            flags.append("STD-SENTENCE-UNJUSTIFIED:%s" % sec)
        elif not _archive_negative_proof(archive, sec):
            flags.append("EMPTY-SECTION:%s" % sec)
    if is_standard_sentence(payload.get("furuq")):
        if archive is None:
            flags.append("STD-SENTENCE-NO-ARCHIVE:furuq")
        elif _archive_furuq_has_real_entry(archive):
            flags.append("STD-SENTENCE-UNJUSTIFIED:furuq")
    return flags


def check_maqayis_absent(archive):
    """§5/§7: تحذير غير مانع إذا غابت المقاييس بلا maqayis_note."""
    if archive is None:
        return []
    sources = _archive_sources(archive)
    if _archive_has_text(sources.get("maqayis")):
        return []
    note = archive.get("maqayis_note") if isinstance(archive, dict) else None
    if not note:
        maq = sources.get("maqayis")
        if isinstance(maq, dict):
            note = maq.get("maqayis_note") or maq.get("note")
    if note:
        return []
    return ["WARN-MAQAYIS-ABSENT"]


def check_human_audit(archive, model=None, require_audit=False):
    """§5/§9: حارسة التدقيق البشري.

    عند التثبيت (require_audit=True) يجب أن تُمرَّر هوية model. ولا يُقبل
    أرشيف موسوم بالرفض البشري. أما غياب الأرشيف فترفعه ARCHIVE-MISSING.
    """
    flags = []
    if require_audit and not (isinstance(model, str) and model.strip()):
        flags.append("HUMAN-AUDIT-REQUIRED")
    if isinstance(archive, dict) and archive.get("review_status") == "rejected":
        flags.append("HUMAN-AUDIT-REQUIRED")
    return flags


def load_root_archive(root):
    if not root:
        return None
    try:
        char = root[0]
        p = BASE / "data" / "roots" / char / (root + ".json")
        if p.exists():
            return json.load(open(p, encoding="utf-8-sig"))
        cands = (
            list((BASE / "data" / "roots").rglob(root + ".json"))
            if (BASE / "data" / "roots").exists()
            else []
        )
        if cands:
            return json.load(open(cands[0], encoding="utf-8-sig"))
    except Exception:
        return None
    return None


def _archive_sources(archive):
    if not archive:
        return {}
    src = archive.get("sources") if isinstance(archive, dict) else None
    if isinstance(src, dict) and src:
        return src
    if isinstance(archive, dict) and any(
        k in archive
        for k in ("root_meanings", "maqayis", "furuq", "ibn_ashur", "leeds")
    ):
        return archive
    return {}


def _archive_has_text(value):
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_archive_has_text(v) for v in value)
    if isinstance(value, dict):
        if not value:
            return False
        for k in ("entries", "pages", "text", "definition", "title", "index_entry"):
            if k in value and _archive_has_text(value[k]):
                return True
        return False
    return False


def _archive_has_root_meanings_book(archive_sources, citation_norm):
    rm = archive_sources.get("root_meanings")
    if not rm:
        return False
    core = citation_norm[2:] if citation_norm.startswith("ال") else citation_norm
    for entry in rm:
        bn = normalize_ar(entry.get("book_name", "") if isinstance(entry, dict) else "")
        if citation_norm and citation_norm in bn:
            return True
        if core and core in bn:
            return True
    return False


def _archive_has_source(citation, archive_sources):
    if not archive_sources:
        return False
    cite = citation.split(":")[0].strip() if ":" in citation else citation
    cn = normalize_ar(cite)
    if "مقاييس" in cn:
        return _archive_has_text(archive_sources.get("maqayis"))
    if "فروق" in cn:
        return _archive_has_text(archive_sources.get("furuq"))
    if "تحرير" in cn or "تنوير" in cn or "عاشور" in cn:
        return _archive_has_text(archive_sources.get("ibn_ashur"))
    if "ليدز" in cn:
        return _archive_has_text(archive_sources.get("leeds"))
    # الاسم الرسمي حصرًا: [معجم لين] — تُطابَق book_name "المعجم العربي الإنجليزي" برمجيًا
    if "معجم" in cn and "لين" in cn:
        rm = archive_sources.get("root_meanings") or []
        return any(
            "انجليزي"
            in normalize_ar((e.get("book_name") or "") if isinstance(e, dict) else "")
            for e in rm
        )
    if "معجم" in cn and "انجليزي" in cn:
        return False
    return _archive_has_root_meanings_book(archive_sources, cn)


def _looks_like_source_ref(cite):
    cn = normalize_ar(cite)
    return any(normalize_ar(h) in cn for h in SOURCE_HINTS)


def check_refs_integrity(payload, root_archive_json):
    d = payload or {}
    for f in SECTIONS:
        _v = d.get(f, "") if isinstance(d.get(f, ""), str) else ""
        if normalize_ar(_v.strip().strip("* ")).rstrip(".") == normalize_ar(
            STD_SENTENCE
        ).rstrip("."):
            continue
        used_raw = re.findall(
            r"\[(.*?)\]", d.get(f, "") if isinstance(d.get(f, ""), str) else ""
        )
        used = set(normalize_ar(u.strip()) for u in used_raw if u.strip())
        have_raw = d.get(REF_OF[f], [])
        have = set(normalize_ar(r) for r in have_raw if isinstance(r, str))
        missing = sorted(used - have)
        orphan = sorted(have - used)
        if missing or orphan:
            return False, f"REFS-PARITY-{f}:missing={missing[:2]}|orphan={orphan[:2]}"
    archive_sources = _archive_sources(root_archive_json)
    if archive_sources:
        all_cites = []
        for f in SECTIONS:
            all_cites.extend(
                re.findall(
                    r"\[(.*?)\]", d.get(f, "") if isinstance(d.get(f, ""), str) else ""
                )
            )
        for cite in all_cites:
            cite = cite.strip()
            if not cite:
                continue
            head = cite.split(":")[0].strip() if ":" in cite else cite
            head_norm = normalize_ar(head)
            if head_norm in {normalize_ar(s) for s in SURAHS}:
                continue
            if not _looks_like_source_ref(head):
                continue
            if not _archive_has_source(cite, archive_sources):
                return False, f"FABRICATED-ARCHIVE-REF: {cite}"
    return True, "سليم"


def load_fr():
    jp = BASE / "data" / "sources_json" / "furuq_salim_10414.json"
    if jp.exists():
        d = json.load(open(jp, encoding="utf-8-sig"))
        return strip_d(" ".join(e["title"] + " " + e["text"] for e in d["entries"]))
    return ""


_FR = None


def get_fr():
    """تحميل مدونة الفروق عند الحاجة فقط (1.4MB)."""
    global _FR
    if _FR is None:
        _FR = load_fr()
    return _FR


def has_ayah(root, surah_no, ayah_no):
    return con.execute(
        "SELECT COUNT(*) FROM word_morphology wm JOIN word_ayah wa ON wa.id=wm.word_ayah_id "
        "JOIN ayat ay ON ay.id=wa.ayah_id JOIN roots r ON r.id=wm.root_id "
        "WHERE r.root=? AND ay.surah=? AND ay.ayah=?",
        (root, surah_no, ayah_no),
    ).fetchone()[0]


def check_ayahs(payload, root):
    """§5: تatawwur يلزم ارتباط الآية بالجذر؛ furuq يكفي صحة السورة والآية."""
    flags = []
    for sec in ("tatawwur", "furuq"):
        text = payload.get(sec, "") if isinstance(payload.get(sec, ""), str) else ""
        for m in re.finditer(r"(%s)\s*:\s*(\d+)" % SURAH_PAT, text):
            name, num = m.group(1), int(m.group(2))
            norm = strip_d(name).replace(" ", "")
            if norm not in SURAH_NORM:
                flags.append("BAD-SURAH-NAME:%s" % name)
                continue
            name_std = SURAH_NORM[norm]
            max_ayah = SURAH_AYAH_COUNT.get(name_std)
            if max_ayah and not (1 <= num <= max_ayah):
                flags.append("AYAH-NOT-FOR-ROOT:%s:%s" % (name, num))
                continue
            if sec == "tatawwur":
                sno = SURAH_ID.get(name_std)
                if sno is None or not has_ayah(root, sno, num):
                    flags.append("AYAH-NOT-FOR-ROOT:%s:%s" % (name, num))
    return list(dict.fromkeys(flags))


_ALLOWED_OUTSIDE = set(
    " \t\n\r،؛؟!«»“”‘’()[]{}:;.,-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"
)


def find_nonarabic(text):
    found = {}
    for ch in text or "":
        if ch in _ALLOWED_OUTSIDE or ch.isdigit():
            continue
        if "\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f":
            continue
        if "\ufb50" <= ch <= "\ufdff" or "\ufe70" <= ch <= "\ufeff":
            continue
        found[ch] = found.get(ch, 0) + 1
    return found


def check_nonarabic(payload):
    parts = []
    for key in SECTIONS:
        text = payload.get(key, "")
        if not isinstance(text, str):
            continue
        found = find_nonarabic(text)
        if found:
            parts.append((key, text, found))
    if not parts:
        return []
    chars = "".join(sorted({c for _, _, f in parts for c in f}))
    examples = []
    for key, text, found in parts[:3]:
        ch = sorted(found)[0]
        i = text.find(ch)
        ctx = re.sub(r"\s+", " ", text[max(0, i - 40) : i + 40]).strip()
        examples.append(f"{key}: «{ctx}»")
    return ["NONARABIC:" + chars + " @ " + " | ".join(examples)]


def gate_payload(d, root, strict=False, model=None, require_audit=False):
    flags = []
    if set(d) != KEYS:
        return ["KEYS:%s" % (set(d) ^ KEYS)]

    # §5: الأقسام القياسية معفاة من اشتراط المراجع، لا من اشتراط النص.
    std_texts = {k for k in SECTIONS if is_standard_sentence(d.get(k))}
    if any(not isinstance(d[k], str) or not d[k].strip() for k in SECTIONS):
        flags.append("EMPTY")
    for k in SECTIONS:
        base = k
        ref_key = REF_OF[k]
        if base in std_texts:
            continue
        if not isinstance(d[ref_key], list) or not d[ref_key]:
            flags.append("EMPTY")

    # §5: الأطوال (30–8000) + تنبيه غير مانع فوق 5000.
    lens = {k: len(d[k]) for k in SECTIONS}
    bad = [k for k in SECTIONS if not 30 <= lens[k] <= MAX_SECTION_LEN]
    if bad:
        flags.append("LEN:%s" % bad)
    for k in SECTIONS:
        if lens[k] > WARN_SECTION_LEN:
            flags.append("WARN-LONG-SECTION:%s" % k)

    blob = " ".join(d[k] for k in SECTIONS)
    refsblob = " ".join(itertools.chain.from_iterable(d[REF_OF[k]] for k in SECTIONS))
    plain = strip_d(blob)

    # §5: حظر الحشو النفيي الموسّع.
    ok_neg, msg_neg = check_negative_fillers(d)
    if not ok_neg:
        flags.append(msg_neg)
    for k in SECTIONS:
        sec = strip_d(d[k]).replace("*", "").strip().rstrip(".")
        if strip_d(STD_SENTENCE) in strip_d(d[k]) and sec != strip_d(STD_SENTENCE):
            flags.append("STD-SENTENCE-MIXED:%s" % k)

    # §5: العزو القرآني القياسي [سورة: آية] — لا أرقام مجردة.
    if has_bare_citation(blob + refsblob):
        flags.append("BARE-CITATION")
    if re.search(r"\b\d{4,}\b", blob):
        flags.append("PAGENUM-IN-PROSE")
    if re.search(r"https?://|www\.|\.json|\.txt|\.db|shamela|9776", blob + refsblob):
        flags.append("IMPURE-REF")

    # §5: الشواهد المسماة، وتفريق tatawwur عن furuq.
    flags.extend(check_ayahs(d, root))

    # عزو التحرير والتنوير بالصيغة الاسمية حصرًا [التحرير والتنوير: سورة: آية]
    for m in re.finditer(r"التحرير والتنوير", plain):
        ctx = plain[max(0, m.start() - 150) : m.end() + 150]
        if not re.search(r"(%s)\s*:\s*\d+" % SURAH_PAT_STRIP, ctx):
            flags.append("ASHUR-ANCHOR-LESS")
            break

    # §5: تكافؤ المراجع ثنائي الاتجاه + منع فبركة الأرشيف.
    archive = load_root_archive(root)
    ok_refs, msg_refs = check_refs_integrity(d, archive)
    if not ok_refs:
        flags.append(msg_refs)

    # §5: الفارق الجذري (قانون 7) — السطر الأول الحتمي.
    ok_diff, msg_diff = check_differential_first_line(d["hissi"])
    if not ok_diff:
        flags.append(
            msg_diff
            if msg_diff.startswith(("MISSING-DIFFERENTIAL", "HISSI-ISTIARA"))
            else "MISSING-DIFFERENTIAL-FIRST-LINE"
        )

    # §5: حظر مصادر الأقسام الأخرى في hissi، ثم تطهير الحسي.
    flags.extend(check_hissi_banned_sources(d))
    blocking, warnings = check_hissi_impurity(d["hissi"])
    flags.extend(blocking)
    flags.extend(warnings)

    # §5: منع القوالب و«كلمة تدل» في الأقسام النشطة.
    flags.extend(check_template_phrases(d))
    # §8: الأرشيف إلزامي، والتمييز بين المفقود والفارغ.
    flags.extend(check_archive_presence(archive))
    # §5: الجملة القياسية لا تُقبل إلا بدليل غياب.
    flags.extend(check_standard_sections(d, archive))
    # §7: حظر تصدير الأصل بالتجريد/التعبد (والنمط في الوضع الصارم).
    flags.extend(check_sec7_first_line(d["hissi"], strict=strict))
    # §5/§9: تعدد الأصول يجب أن يُنصّ عليه في السطر الأول.
    flags.extend(check_multi_core(archive, d["hissi"]))
    # §5/§9: راية مراجعة غير مانعة لتصدير صورة فرعية مع أصل وضعي/علاقي.
    flags.extend(warn_primary_branch(archive, d["hissi"]))
    # §5/§9: منع تكرار عنوان الأصل المادي العام.
    flags.extend(check_title_duplication(d["hissi"]))
    # §5/§7: تحذير غياب المقاييس بلا maqayis_note.
    flags.extend(check_maqayis_absent(archive))
    # §5: الشوائب غير العربية.
    flags.extend(check_nonarabic(d))
    # §5/§9: حارسة التدقيق البشري.
    flags.extend(check_human_audit(archive, model=model, require_audit=require_audit))

    # §5: تأصيل الفروق: أي ادعاء "الفرق بين X" بصيغة عنوان يجب وجوده في مدونة الفروق.
    for m in re.finditer(r"الفرق بين ([^،.:\[\]«»\"-]{2,40})", plain):
        pre = plain[max(0, m.start() - 40) : m.start()]
        title = "الفرق بين " + m.group(1).strip()
        if (
            re.search(r"عنوان|مدخل|باب|يعقد|عقد|يثبت", pre)
            and not re.search(r"لم|لا|لن|ما|غير|غياب|يفتقد|يخلو|عدم", pre)
            and title not in get_fr()
        ):
            flags.append("FURUQ-FABRICATED:%s" % m.group(1).strip()[:30])

    return list(dict.fromkeys(flags))


def gate(path, root, strict=False, model=None, require_audit=False):
    path = safe_input_path(path, bases=TMP_BASES)
    with open(path, encoding="utf-8-sig") as fh:
        d = json.load(fh)
    return gate_payload(
        d, root, strict=strict, model=model, require_audit=require_audit
    )


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    strict = "--strict" in sys.argv
    no_review = "--no-review" in sys.argv
    as_json = "--json" in sys.argv
    if len(args) < 2:
        print(
            "Usage: python3 scripts/gate_root.py <json> <root> [--strict] [--no-review] [--json]",
            flush=True,
        )
        sys.exit(2)
    path, root = args[0], args[1]
    flags = gate(path, root, strict=strict)
    warnings = warning_flags(flags)
    blocking = blocking_flags(flags)
    if as_json:
        print(
            json.dumps(
                {
                    "root": root,
                    "path": path,
                    "status": "PASS" if not blocking else "FAIL",
                    "blocking": blocking,
                    "warnings": warnings,
                    "flags": flags,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    elif warnings:
        print("WARN %s" % warnings, flush=True)
    if not blocking:
        if not as_json:
            print("PASS", flush=True)
        sys.exit(0)
    if not as_json:
        print("FAIL %s" % blocking, flush=True)
    if no_review:
        sys.exit(1)
    try:
        from save_for_review import save_review

        save_review(path, root, flags=flags)
    except Exception as e:
        print(f"WARN: save_for_review failed: {e}", flush=True)
    sys.exit(1)
