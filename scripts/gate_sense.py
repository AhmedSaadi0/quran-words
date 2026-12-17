#!/usr/bin/env python3
"""بوابة قبول طبقة المعنى السياقي.

الاستخدام: python3 scripts/gate_sense.py <payload.json> <root>
تعيد 0 عند PASS (مع طباعة التحذيرات غير المانعة)، 1 عند FAIL.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import (  # noqa: E402
    ALLOWED_EXCEPTION_REASONS,
    ALLOWED_ORIGIN_BASIS,
    BANNED_NEGATIVE,
    DEV_SOURCES,
    archive_has_source,
    archive_quote_texts,
    has_source_material_dev,
    load_archive,
    load_surahs,
    normalize_ar,
    normalize_quote,
    origin_info,
    parse_ayah_ref,
    parse_refs,
    resolve_root,
    ro_connect,
    root_occurrences,
)

REQUIRED_SENSE_KEYS = {
    "sense_no",
    "label",
    "definition",
    "old_example",
    "development",
    "definition_refs",
    "example_refs",
    "development_refs",
    "origin_count",
    "origin_no",
    "origin_label",
    "origin_basis",
    "occurrences",
}
MAX_DEF = 1500
MIN_DEF = 80
MAX_DEV = 2000
MIN_DEV = 100
MAX_EX = 800
FOUNDING_WINDOW = 450
WARN_PREFIXES = (
    "ORIGIN-COUNT-INFERRED",
    "ORIGIN-COUNT-NOT-FIRST-LINE",
    "NEEDS-EXAMPLE-REVIEW",
    "DEFINITION-ECHO",
    "ORIGIN-STATEMENT-WEAK",
    "ORIGIN-LABEL-NOT-MENTIONED",
)

# §3.2: يحظر اقتباس التعريفات والشروح المعجمية داخل «...»
BANNED_QUOTE_DEF_MARKERS = [
    "أي ",
    "ثم سمي",
    "بمعنى",
    "هو كل",
    "وهو كل",
    "في الأصل",
    "بالضم",
    "بالفتح",
    "يقال له",
]
BANNED_LEXICOGRAPHER_PREFACE = ["في وصفه", "في تعريفه", "في تفسيره"]
# §3.3: حظر عبارات التأليف/التخمين غير الموثقة
BANNED_SPECULATION = [
    "في البادية",
    "في الصحراء",
    "كان البدوي",
    "تخيل",
    "على الأرجح",
    "ربما",
    "لعلهم",
]
PIPELINE_LEAK_PATTERNS = [
    "السطر الأول",
    "مستنتج",
    "في الحزمة",
    "في الحمولة",
    "في الأرشيف",
    "وفق المنهجية",
    "المصفوفة السبعة",
    "في قاعدة البيانات",
]
DRY_PATTERN_TEMPLATES = [
    "نسبة وضعية أصلها",
    "حدث صوتي مركب",
]
BARE_AYAH_GAP_MIN = 15
AYAH_BULLET_RE = re.compile(
    r"^-\s+\*\*\{(?P<ayah>[^{}]+)\}\*\*\s+\[(?P<cite>[^\]]+)\]\s*(?:—|–|:)\s*(?P<gloss>.+)$"
)
UTHMANI_SPECIAL_RE = re.compile(r"[\u06D6-\u06DC\u06DE\u06E9]")
MAX_AYAH_WORDS = 10
WARN_AYAH_WORDS = 8
DANGLING_END_WORDS = {
    "من", "في", "على", "إلى", "عن", "بكل", "مع", "عند", "بين", "غير",
    "لا", "لم", "لن", "ما", "كما", "إلا", "ثم", "أو", "أم", "بل", "لكن",
    "أن", "إن", "لأن", "كي", "حتى", "الذي", "التي", "الذين", "اللاتي",
    "هم", "هن", "يا", "أيها", "أيتها", "قال", "قالوا",
}
BROKEN_START_WORDS = {
    "و", "ف", "ثم", "أو", "أم", "بل", "لكن", "كما", "لا", "أن", "إن",
    "الذي", "التي", "الذين", "اللاتي", "يا", "أيها", "أيتها", "بكل",
    "من", "في", "على", "إلى", "عن", "مع", "عند", "بين", "غير",
}
STOPWORDS_AR = {
    "في", "من", "على", "الى", "ما", "ان", "لا", "الذي", "التي", "هو",
    "هي", "هم", "هن", "كان", "كانت", "قد", "و", "ف", "ب", "ل", "ك",
    "عن", "مع", "اي", "ذلك", "هذا", "هذه", "ثم", "او", "بل", "حتى",
    "اذ", "اذا", "إن", "أن", "لكن", "لك",
}
ORDINAL_MAP = {
    "الاول": 1,
    "الثاني": 2,
    "الثالث": 3,
    "الرابع": 4,
    "الخامس": 5,
    "السادس": 6,
    "السابع": 7,
    "الثامن": 8,
    "التاسع": 9,
    "العاشر": 10,
}

ALLOWED_CHARS = set(
    " \t\n\r،؛؟!«»“”‘’()[]{}:;.,-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ"
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"
)
NONARABIC_RE = re.compile(
    r"[^\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF0-9\s"
    r"،؛؟!«»“”‘’()\[\]{}:;.,\-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹]"
)


def _is_warning(flag: str) -> bool:
    return flag.startswith(WARN_PREFIXES)


def _brackets(text: str):
    return [m.strip() for m in re.findall(r"\[(.*?)\]", text or "") if m.strip()]


def _refs_parity(text: str, refs):
    used = {normalize_ar(x) for x in _brackets(text)}
    have = {normalize_ar(x) for x in (refs or []) if isinstance(x, str)}
    missing = sorted(used - have)
    orphan = sorted(have - used)
    return missing, orphan


def _content_checks(text, field, flags, allow_bullets=False):
    if not allow_bullets and re.search(r"^\s*[-*]\s+", text or "", re.MULTILINE):
        flags.append(f"BULLET-LIST-{field}")
    if BANNED_NEGATIVE.search(text or ""):
        flags.append(f"NEGATIVE-FILLER-{field}")
    bad = sorted(set(NONARABIC_RE.findall(text or "")))
    if bad:
        flags.append(f"NONARABIC-{field}:{''.join(bad[:8])}")


def _quote_has_marker(nq: str, marker: str, is_poetry: bool = False) -> bool:
    nm = normalize_ar(marker)
    if marker.strip() == "أي":
        if is_poetry:
            # في الشعر: لا يُرفض إلا بصيغة شرح صريحة (أي أنه/أي بمعنى...)
            return (
                re.search(
                    r"(?:^|\s)اي\s*(?::|انه|أن|بمعنى|كذا)(?=\s|$)", nq
                )
                is not None
            )
        return re.search(r"(?:^|\s)اي(?=\s|$)", nq) is not None
    return nm in nq


def quote_policy_flags(old_example: str, warnings=None):
    """فحوص سياسة الشاهد (منفصلة لسهولة اختبارها): تعيد قائمة الرايات."""
    flags = []
    if not old_example:
        return flags
    if "«" in old_example:
        prefix = normalize_ar(old_example.split("«", 1)[0])
        for marker in BANNED_LEXICOGRAPHER_PREFACE:
            if normalize_ar(marker) in prefix:
                flag = f"EXAMPLE-LEXICOGRAPHER-PREFACE:{marker}"
                if flag not in flags:
                    flags.append(flag)
    quotes = re.findall(r"«([^»]+)»", old_example)
    if not quotes:
        flags.append("EXAMPLE-NOT-QUOTED")
        return flags
    for q in quotes:
        nq = normalize_ar(q)
        is_poetry = "*" in q
        for marker in BANNED_QUOTE_DEF_MARKERS:
            if _quote_has_marker(nq, marker, is_poetry):
                flag = f"EXAMPLE-DEFINITIONAL-QUOTE:{marker.strip()}"
                if flag not in flags:
                    flags.append(flag)
        if (
            "*" not in q
            and warnings is not None
            and "NEEDS-EXAMPLE-REVIEW" not in warnings
        ):
            warnings.append("NEEDS-EXAMPLE-REVIEW")
    return flags


def _quote_checks(old_example, archive_quotes, hissi_quote, flags, warnings):
    if not old_example:
        return
    for flag in quote_policy_flags(old_example, warnings):
        if flag not in flags:
            flags.append(flag)
    quotes = re.findall(r"«([^»]+)»", old_example)
    for q in quotes:
        pieces = [p for p in re.split(r"[*]", q) if p.strip()]
        for p in pieces:
            np = normalize_quote(p)
            if len(np) < 8:
                if "EXAMPLE-QUOTE-TOO-SHORT" not in flags:
                    flags.append("EXAMPLE-QUOTE-TOO-SHORT")
                continue
            found = np in hissi_quote or any(np in aq for aq in archive_quotes)
            if not found:
                flag = f"EXAMPLE-NOT-IN-ARCHIVE:{np[:40]}"
                if flag not in flags:
                    flags.append(flag)


def _strip_quoted_contexts(text: str) -> str:
    """يجرد الآيات {..} والاقتباسات «..» و﴿..﴾ قبل فحص كلام المؤلف."""
    t = re.sub(r"\{[^{}]*\}", " ", text or "")
    t = re.sub(r"«[^«»]*»", " ", t)
    t = re.sub(r"﴿[^﴿﴾]*﴾", " ", t)
    return t


def speculation_flags(development: str):
    """يعيد عبارات التأليف/التخمين غير الموثقة في كلام المؤلف دون المقتبسات."""
    ndev = normalize_ar(_strip_quoted_contexts(development or ""))
    return [
        f"UNVERIFIED-SPECULATION:{term}"
        for term in BANNED_SPECULATION
        if normalize_ar(term) in ndev
    ]


def uthmani_symbols_in(text: str):
    return sorted(set(UTHMANI_SPECIAL_RE.findall(text or "")))


def meta_pipeline_leaks(text: str):
    """يعيد مصطلحات خط الإنتاج/القالب التي تسربت إلى النص الموجّه للقارئ."""
    ndev = normalize_ar(_strip_quoted_contexts(text or ""))
    return [term for term in PIPELINE_LEAK_PATTERNS if normalize_ar(term) in ndev]


def development_style_warnings(development: str):
    """تحذيرات غير مانعة: قوالب جافة أو أكثر من 3 آيات في فقرة واحدة."""
    out = []
    ndev = normalize_ar(_strip_quoted_contexts(development or ""))
    if any(normalize_ar(t) in ndev for t in DRY_PATTERN_TEMPLATES):
        out.append("DRY-PATTERN-TEMPLATE")
    for para in re.split(r"\n\s*\n", development or ""):
        cites = []
        for m in re.finditer(r"\[([^\]]+)\]", para):
            cite = m.group(1).strip()
            if re.match(r"^(?:التحرير والتنوير\s*:\s*)?[^:\[\]]+\s*:\s*\d+$", cite):
                nc = re.sub(
                    r"^التحرير والتنوير\s*:\s*", "", normalize_ar(cite)
                )
                if nc not in cites:
                    cites.append(nc)
        if len(cites) > 3:
            out.append("TOO-MANY-AYAHS-IN-DEVELOPMENT")
            break
    # رصد رصف الآيات بالواو دون فاصل شارح كافٍ
    ayah_quotes = list(re.finditer(r"\{[^{}]*\}", development or ""))
    for prev, nxt in zip(ayah_quotes, ayah_quotes[1:]):
        gap = (development or "")[prev.end():nxt.start()]
        gap = re.sub(r"\[[^\]]*\]", " ", gap)
        gap = normalize_ar(gap)
        letters = len(re.findall(r"[\u0621-\u064A]", gap))
        if letters < BARE_AYAH_GAP_MIN:
            out.append("BARE-AYAH-LISTING")
            break
    return out


def _norm_word(w: str) -> str:
    w = w.replace("\u0671", "ا")
    if len(w) > 3 and w[0] in "وف":
        w = w[1:]
    if len(w) > 3 and w.startswith("ال"):
        w = w[2:]
    return w


def _arabic_content_words(text: str):
    n = normalize_ar(text or "").replace("\u0671", "ا")
    words = re.findall(r"[\u0621-\u064A]{2,}", n)
    return [_norm_word(w) for w in words if w not in STOPWORDS_AR]


def _gloss_echo(ayah: str, gloss: str) -> bool:
    aw = set(_arabic_content_words(ayah))
    gw = set(_arabic_content_words(gloss))
    if not aw or not gw:
        return False
    inter = aw & gw
    return len(inter) >= 2 and len(inter) / len(gw) >= 0.6


def clean_ayah_markup(text: str) -> str:
    t = UTHMANI_SPECIAL_RE.sub(" ", text or "")
    return re.sub(r"\s+", " ", t).strip()


def _norm_quote_word(w: str) -> str:
    w = normalize_ar(w or "")
    w = re.sub(r"[^\u0621-\u064A]", "", w)
    return w


def development_format_checks(development: str, flags, warnings, ayah_lookup=None):
    """يفحص صيغة development: فقرة نثرية ثم 1-3 بنود آيات بالصيغة الثابتة."""
    lines = (development or "").splitlines()
    if any(re.match(r"^\s*[*+]\s+", ln) for ln in lines):
        if "AYAH-BULLET-FORMAT" not in flags:
            flags.append("AYAH-BULLET-FORMAT")
    bullet_indices = [i for i, ln in enumerate(lines) if re.match(r"^\s*-\s+", ln)]
    if not bullet_indices:
        if "NO-AYAH-BULLETS" not in flags:
            flags.append("NO-AYAH-BULLETS")
        return
    first = bullet_indices[0]
    prose = "\n".join(lines[:first]).strip()
    if not re.search(r"[\u0621-\u064A]", normalize_ar(prose)):
        if "NO-DEVELOPMENT-PROSE" not in flags:
            flags.append("NO-DEVELOPMENT-PROSE")
    for ln in lines[first:]:
        if ln.strip() and not re.match(r"^\s*-\s+", ln):
            if "BULLET-NOT-AT-END" not in flags:
                flags.append("BULLET-NOT-AT-END")
            break
    bullets = [lines[i] for i in bullet_indices]
    if len(bullets) > 3 and "TOO-MANY-AYAHS" not in flags:
        flags.append("TOO-MANY-AYAHS")
    for ln in bullets:
        m = AYAH_BULLET_RE.match(ln.strip())
        if not m:
            if "AYAH-BULLET-FORMAT" not in flags:
                flags.append("AYAH-BULLET-FORMAT")
            continue
        cite = m.group("cite").strip()
        if not re.match(r"^[^:\[\]]+:\s*\d+$", cite):
            if "AYAH-BULLET-CITATION" not in flags:
                flags.append("AYAH-BULLET-CITATION")
        gloss = m.group("gloss")
        clean = re.sub(r"\[[^\]]*\]", " ", gloss)
        clean = re.sub(r"\{[^{}]*\}", " ", clean)
        letters = len(re.findall(r"[\u0621-\u064A]", normalize_ar(clean)))
        if letters < 15 and "AYAH-GLOSS-TOO-SHORT" not in flags:
            flags.append("AYAH-GLOSS-TOO-SHORT")
        if _gloss_echo(m.group("ayah"), gloss) and "AYAH-ECHO-GLOSS" not in warnings:
            warnings.append("AYAH-ECHO-GLOSS")

        # فحوص مقطع الآية العثماني
        qclean = clean_ayah_markup(m.group("ayah"))
        qwords = qclean.split()
        wc = len(qwords)
        if wc > MAX_AYAH_WORDS and "AYAH-QUOTE-TOO-LONG" not in flags:
            flags.append("AYAH-QUOTE-TOO-LONG")
        elif wc > WARN_AYAH_WORDS and "AYAH-QUOTE-OVER-8-WORDS" not in warnings:
            warnings.append("AYAH-QUOTE-OVER-8-WORDS")
        if wc < 3 and "AYAH-QUOTE-TOO-SHORT" not in flags:
            # يُسمح بـ1-2 فقط إذا كانت الآية نفسها بهذا الطول
            short_ok = False
            if ayah_lookup:
                raw0 = ayah_lookup(cite)
                if raw0:
                    short_ok = len(clean_ayah_markup(raw0).split()) <= 2
            if not short_ok:
                flags.append("AYAH-QUOTE-TOO-SHORT")
        raw = ayah_lookup(cite) if ayah_lookup else None
        if ayah_lookup is not None:
            if not raw:
                if "AYAH-TEXT-MISMATCH" not in flags:
                    flags.append("AYAH-TEXT-MISMATCH")
            else:
                aya_clean = clean_ayah_markup(raw)
                if qclean not in aya_clean:
                    if "AYAH-TEXT-MISMATCH" not in flags:
                        flags.append("AYAH-TEXT-MISMATCH")
                else:
                    ends_at_end = aya_clean.endswith(qclean)
                    last_norm = _norm_quote_word(qwords[-1]) if qwords else ""
                    dangling = {normalize_ar(x) for x in DANGLING_END_WORDS}
                    if not ends_at_end and last_norm in dangling:
                        if "BROKEN-AYAH-SLICE" not in flags:
                            flags.append("BROKEN-AYAH-SLICE")
                    starts_at_start = aya_clean.startswith(qclean)
                    first_norm = _norm_quote_word(qwords[0]) if qwords else ""
                    bstarts = {normalize_ar(x) for x in BROKEN_START_WORDS}
                    if not starts_at_start and first_norm in bstarts:
                        if "BROKEN-AYAH-START" not in warnings:
                            warnings.append("BROKEN-AYAH-START")


def _definition_echo(definition: str, development: str) -> bool:
    ndev = normalize_quote(development or "")
    for sentence in re.split(r"[.!?؟\n]+|؛", definition or ""):
        ns = normalize_quote(sentence)
        if len(ns) >= 25 and ns in ndev:
            return True
    return False


def _development_checks(definition, development, flags, warnings):
    for flag in speculation_flags(development):
        if flag not in flags:
            flags.append(flag)
    if _definition_echo(definition, development) and "DEFINITION-ECHO" not in warnings:
        warnings.append("DEFINITION-ECHO")
    for w in development_style_warnings(development):
        if w not in warnings:
            warnings.append(w)
    opening = normalize_ar((development or "")[:250])
    if (
        not any(
            k in opening
            for k in ("اصل", "اصول", "تنقاس", "ينقاس", "معرب", "اعجمي", "شاذ", "مادة")
        )
        and "ORIGIN-STATEMENT-WEAK" not in warnings
    ):
        warnings.append("ORIGIN-STATEMENT-WEAK")


def gate_payload(payload, root, con=None, verbose=False):
    own = con is None
    con = con or ro_connect()
    flags, warnings = [], []

    def add(f):
        if f not in flags:
            flags.append(f)

    try:
        if not isinstance(payload, dict):
            return ["SCHEMA-NOT-OBJECT"], []
        for k in ("root", "model", "generated_at", "senses"):
            if k not in payload:
                add(f"MISSING-KEY:{k}")
        if flags:
            return flags, warnings
        rid, db_root = resolve_root(con, root)
        if not rid or not db_root:
            return ["NO-SUCH-ROOT"], []
        db_root = str(db_root)
        if str(payload.get("root", "")).strip() != db_root:
            add("ROOT-MISMATCH")
        if not isinstance(payload.get("model"), str) or not payload["model"].strip():
            add("MODEL-MISSING")
        try:
            date.fromisoformat(str(payload.get("generated_at")))
        except Exception:
            add("BAD-GENERATED-AT")
        senses = payload.get("senses")
        if not isinstance(senses, list) or not senses:
            add("SENSES-EMPTY")
            return flags, warnings

        row = con.execute(
            "SELECT hissi, hissi_refs FROM root_ai_summary WHERE root_id=?", (rid,)
        ).fetchone()
        if not row:
            add("NO-SUMMARY")
            return flags, warnings
        hissi = row["hissi"] or ""
        hissi_refs = parse_refs(row["hissi_refs"])
        hissi_refs_norm = {normalize_ar(x) for x in hissi_refs}
        info = origin_info(hissi)
        archive = load_archive(db_root)
        archive_quotes = archive_quote_texts(archive)
        hissi_quote = normalize_quote(hissi)
        _, by_norm = load_surahs(con)

        def _ayah_lookup(cite):
            parsed = parse_ayah_ref(cite, by_norm)
            if not parsed or not parsed.get("valid"):
                return None
            ar = con.execute(
                "SELECT text_uthmani FROM ayat WHERE surah=? AND ayah=?",
                (parsed["surah_id"], parsed["ayah"]),
            ).fetchone()
            return ar["text_uthmani"] if ar else None

        occ_rows = root_occurrences(con, rid)
        occ_map = {o["word_ayah_id"]: o for o in occ_rows}

        assigned = {}
        sense_nos = []
        root_origin_counts = set()
        root_bases = set()

        for idx, s in enumerate(senses):
            tag = f"sense[{idx}]"
            if not isinstance(s, dict):
                add(f"{tag}:NOT-OBJECT")
                continue
            missing = REQUIRED_SENSE_KEYS - set(s)
            if missing:
                add(f"{tag}:MISSING-KEYS:{','.join(sorted(missing))}")
                continue
            sn = s.get("sense_no")
            if not isinstance(sn, int) or isinstance(sn, bool):
                add(f"{tag}:BAD-SENSE-NO")
            else:
                if sn in sense_nos:
                    add(f"DUPLICATE-SENSE-NO:{sn}")
                sense_nos.append(sn)
                tag = f"sense[{sn}]"

            label = s.get("label")
            if not isinstance(label, str) or not (1 <= len(label.strip()) <= 80):
                add(f"{tag}:BAD-LABEL")
            elif "-" in label or "\n" in label:
                add(f"{tag}:LABEL-STYLE")

            raw_def, raw_dev = s.get("definition"), s.get("development")
            definition = raw_def if isinstance(raw_def, str) else ""
            development = raw_dev if isinstance(raw_dev, str) else ""
            old_example = s.get("old_example")
            if not isinstance(raw_def, str) or not (MIN_DEF <= len(definition) <= MAX_DEF):
                add(f"{tag}:LEN-DEFINITION:{len(definition)}")
            if not isinstance(raw_dev, str) or not (MIN_DEV <= len(development) <= MAX_DEV):
                add(f"{tag}:LEN-DEVELOPMENT:{len(development)}")
            if old_example is not None and (
                not isinstance(old_example, str)
                or len(old_example) > MAX_EX
                or not old_example.strip()
            ):
                add(f"{tag}:LEN-OLD-EXAMPLE")
                old_example = old_example if isinstance(old_example, str) else None
            old_example_text = old_example if isinstance(old_example, str) else ""

            _content_checks(definition, "definition", flags)
            _content_checks(development, "development", flags, allow_bullets=True)
            if old_example_text:
                _content_checks(old_example_text, "old_example", flags)
                _quote_checks(old_example_text, archive_quotes, hissi_quote, flags, warnings)
            for field_name, field_text in (
                ("label", label if isinstance(label, str) else ""),
                ("definition", definition),
                ("old_example", old_example_text),
                ("development", development),
            ):
                for term in meta_pipeline_leaks(field_text):
                    add(f"META-PIPELINE-LEAK:{field_name}:{term}")
            bad_u = uthmani_symbols_in(development)
            if bad_u:
                add(
                    "UTHMANI-SYMBOLS-IN-DEVELOPMENT:"
                    + " ".join(f"U+{ord(c):04X}" for c in bad_u)
                )
            development_format_checks(development, flags, warnings, ayah_lookup=_ayah_lookup)
            _development_checks(definition, development, flags, warnings)

            # refs
            def_refs = s.get("definition_refs")
            ex_refs = s.get("example_refs") or []
            dev_refs = s.get("development_refs")
            if not isinstance(def_refs, list) or not all(isinstance(x, str) for x in def_refs):
                add(f"{tag}:BAD-DEFINITION-REFS")
                def_refs = []
            if not isinstance(ex_refs, list) or not all(isinstance(x, str) for x in ex_refs):
                add(f"{tag}:BAD-EXAMPLE-REFS")
                ex_refs = []
            if not isinstance(dev_refs, list) or not all(isinstance(x, str) for x in dev_refs):
                add(f"{tag}:BAD-DEVELOPMENT-REFS")
                dev_refs = []

            for blk, text, refs in (
                ("definition", definition, def_refs),
                ("example", old_example_text, ex_refs),
                ("development", development, dev_refs),
            ):
                missing_r, orphan_r = _refs_parity(text, refs)
                if missing_r or orphan_r:
                    add(f"{tag}:REFS-PARITY-{blk}:missing={missing_r[:2]}|orphan={orphan_r[:2]}")

            for r in def_refs + ex_refs:
                if normalize_ar(r) not in hissi_refs_norm:
                    add(f"{tag}:SOURCE-NOT-IN-HISSI:{r}")
                elif not archive_has_source(r, archive, hissi_refs):
                    add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")

            occs = s.get("occurrences")
            sense_wids = set()
            if not isinstance(occs, list) or not occs:
                add(f"{tag}:OCCURRENCES-EMPTY")
                occs = []
            for item in occs:
                if isinstance(item, dict):
                    wid = item.get("word_ayah_id")
                    loc = item.get("location")
                elif isinstance(item, int) and not isinstance(item, bool):
                    wid, loc = item, None
                else:
                    add(f"{tag}:BAD-OCCURRENCE-ITEM")
                    continue
                if not isinstance(wid, int) or isinstance(wid, bool):
                    add(f"{tag}:BAD-WORD-AYAH-ID")
                    continue
                if wid not in occ_map:
                    add(f"{tag}:OCCURRENCE-NOT-OF-ROOT:{wid}")
                    continue
                if wid in assigned:
                    add(f"DUPLICATE-OCCURRENCE:{wid}")
                assigned[wid] = sn
                sense_wids.add(wid)
                if loc is not None and loc != occ_map[wid]["location"]:
                    add(f"{tag}:LOCATION-MISMATCH:{wid}:{loc}!={occ_map[wid]['location']}")

            first_window = normalize_ar(development[:FOUNDING_WINDOW])
            bracket_hits = [
                (m.start(), normalize_ar(m.group(1).strip()))
                for m in re.finditer(r"\[(.*?)\]", development or "")
                if m.group(1).strip()
            ]
            for r in dev_refs:
                rn = normalize_ar(r)
                if rn in {normalize_ar(x) for x in DEV_SOURCES}:
                    if not has_source_material_dev(r, archive):
                        add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")
                    if "مقاييس" in rn and "المقاييس" not in first_window:
                        add(f"{tag}:MAQAYIS-NOT-IN-OPENING")
                    continue
                if rn in hissi_refs_norm:
                    if not archive_has_source(r, archive, hissi_refs):
                        add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")
                    positions = [pos for pos, cite in bracket_hits if cite == rn]
                    first_pos = min(positions) if positions else None
                    if (
                        first_pos is None
                        or first_pos >= FOUNDING_WINDOW
                        or any(pos >= FOUNDING_WINDOW for pos in positions)
                    ):
                        add(f"{tag}:HISSI-REF-OUTSIDE-FIRST-MOVEMENT:{r}")
                    continue
                parsed = parse_ayah_ref(r, by_norm)
                if parsed is None:
                    add(f"{tag}:BAD-DEVELOPMENT-REF:{r}")
                    continue
                if not parsed["valid"]:
                    add(f"{tag}:BAD-AYAH:{r}")
                    continue
                if parsed["surah_id"] is None or not any(
                    o["surah"] == parsed["surah_id"] and o["ayah"] == parsed["ayah"]
                    for o in (occ_map[w] for w in sense_wids)
                ):
                    add(f"{tag}:AYAH-NOT-IN-SENSE:{r}")

            # origin fields
            oc = s.get("origin_count")
            ob = s.get("origin_basis")
            if ob not in ALLOWED_ORIGIN_BASIS:
                add(f"{tag}:BAD-ORIGIN-BASIS")
            elif isinstance(sn, int):
                root_bases.add(ob)
            if ob == "non_analogical":
                if oc not in (None, 0):
                    add(f"{tag}:NONANALOGICAL-COUNT-MUST-BE-ZERO-OR-NULL")
            else:
                if (
                    not isinstance(oc, int)
                    or isinstance(oc, bool)
                    or not (1 <= oc <= 10)
                ):
                    add(f"{tag}:BAD-ORIGIN-COUNT")
            if isinstance(sn, int):
                root_origin_counts.add(oc)
            ono = s.get("origin_no")
            if ono is not None and (
                not isinstance(ono, int)
                or isinstance(ono, bool)
                or not isinstance(oc, int)
                or isinstance(oc, bool)
                or oc <= 0
                or not (1 <= ono <= oc)
            ):
                add(f"{tag}:BAD-ORIGIN-NO")
            ol = s.get("origin_label")
            if ol is not None and not isinstance(ol, str):
                add(f"{tag}:BAD-ORIGIN-LABEL")

            # توافق development مع الأصل
            ndev = normalize_ar(development)
            open_dev = ndev[:300]
            for m in re.finditer(
                r"الاصل\s+(الاول|الثاني|الثالث|الرابع|الخامس|السادس|السابع|الثامن|التاسع|العاشر)",
                open_dev,
            ):
                ordinal = ORDINAL_MAP[m.group(1)]
                if isinstance(ono, int) and ordinal != ono:
                    flag = f"{tag}:ORIGIN-ATTRIBUTION-MISMATCH:{ordinal}!={ono}"
                    if flag not in flags:
                        flags.append(flag)
            if (
                isinstance(ono, int)
                and isinstance(oc, int)
                and oc > 1
                and isinstance(ol, str)
                and ol.strip()
                and normalize_ar(ol) not in ndev
                and "ORIGIN-LABEL-NOT-MENTIONED" not in warnings
            ):
                warnings.append("ORIGIN-LABEL-NOT-MENTIONED")
            if ono is None:
                if ob == "non_analogical":
                    if not any(
                        k in ndev
                        for k in ("لا تنقاس", "لا ينقاس", "لا يقاس", "غير منقاس", "لا ينساق")
                    ):
                        add(f"{tag}:NONANALOGICAL-NOT-STATED")
                elif (
                    isinstance(oc, int)
                    and oc > 1
                    and not any(
                        k in ndev
                        for k in ("معرب", "اعجمي", "لا ينساق", "غير منساق", "شاذ")
                    )
                ):
                    add(f"{tag}:ORIGIN-NO-DECLARATION-MISSING")

        if sorted(sense_nos) != list(range(1, len(sense_nos) + 1)):
            add(f"SENSE-NO-SEQUENCE:{sorted(sense_nos)}")

        if len(root_origin_counts) > 1:
            add(f"ORIGIN-COUNT-INCONSISTENT:{sorted(root_origin_counts, key=str)}")
        if len(root_bases) > 1:
            add(f"ORIGIN-BASIS-INCONSISTENT:{sorted(root_bases)}")
        declared = next(iter(root_origin_counts)) if root_origin_counts else None
        basis = next(iter(root_bases)) if root_bases else None
        if info["basis"] == "non_analogical":
            if basis != "non_analogical":
                add(f"ORIGIN-BASIS-MISMATCH:expected=non_analogical got={basis}")
            if declared not in (None, 0):
                add("NONANALOGICAL-COUNT-MUST-BE-ZERO-OR-NULL")
        elif info["basis"] == "hissi_explicit":
            if basis != "hissi_explicit":
                add(f"ORIGIN-BASIS-MISMATCH:expected=hissi_explicit got={basis}")
            if declared is not None and declared != info["count"]:
                add(f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}")
        elif info["basis"] == "hissi_other":
            if basis != "hissi_other":
                add(f"ORIGIN-BASIS-MISMATCH:expected=hissi_other got={basis}")
            if declared is not None and declared != info["count"]:
                add(f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}")
            if "ORIGIN-COUNT-NOT-FIRST-LINE" not in warnings:
                warnings.append("ORIGIN-COUNT-NOT-FIRST-LINE")
        else:
            if basis != "audited_inference":
                add(f"ORIGIN-BASIS-MISMATCH:expected=audited_inference got={basis}")
            if "ORIGIN-COUNT-INFERRED" not in warnings:
                warnings.append("ORIGIN-COUNT-INFERRED")

        exceptions = payload.get("exceptions") or []
        if not isinstance(exceptions, list):
            add("EXCEPTIONS-NOT-LIST")
            exceptions = []
        excluded = set()
        for e in exceptions:
            if not isinstance(e, dict):
                add("BAD-EXCEPTION-ITEM")
                continue
            wid = e.get("word_ayah_id")
            if not isinstance(wid, int) or isinstance(wid, bool) or wid not in occ_map:
                add(f"EXCEPTION-NOT-OF-ROOT:{wid}")
                continue
            if wid in excluded:
                add(f"DUPLICATE-EXCEPTION:{wid}")
            if wid in assigned:
                add(f"OCCURRENCE-ASSIGNED-AND-EXCLUDED:{wid}")
            excluded.add(wid)
            if e.get("reason") not in ALLOWED_EXCEPTION_REASONS:
                add(f"BAD-EXCEPTION-REASON:{e.get('reason')}")
            if not isinstance(e.get("note"), str) or not e.get("note", "").strip():
                add(f"EXCEPTION-NOTE-MISSING:{wid}")

        missing_occ = sorted(set(occ_map) - set(assigned) - excluded)
        if missing_occ:
            locs = [occ_map[w]["location"] for w in missing_occ[:5]]
            add(f"MISSING-OCCURRENCES:{len(missing_occ)}:{locs}")
        return flags, sorted(set(warnings))
    finally:
        if own:
            con.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: gate_sense.py <payload.json> <root>")
        return 2
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"BAD-PAYLOAD {sys.argv[1]}: {exc}")
        return 2
    root = sys.argv[2]
    flags, warnings = gate_payload(payload, root)
    blocking = [f for f in flags if not _is_warning(f)]
    if warnings:
        print("WARN", warnings)
    if blocking:
        print("FAIL", blocking)
        return 1
    print("PASS", root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
