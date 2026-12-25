#!/usr/bin/env python3
"""بوابة قبول طبقة المعنى السياقي.

الاستخدام: python3 scripts/gate_sense.py <payload.json> <root>
تعيد 0 عند PASS (مع طباعة التحذيرات غير المانعة)، 1 عند FAIL.
"""

import json
import re
import sys
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_paths import TMP_BASES, safe_input_path  # noqa: E402
from sense_rules import (  # noqa: E402
    ALLOWED_EXCEPTION_REASONS,
    ALLOWED_ORIGIN_BASIS,
    BANNED_NEGATIVE,
    DEV_SOURCES,
    archive_has_source,
    archive_quote_texts,
    has_source_material_dev,
    has_bare_citation,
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
    "CLICHE-CLOSING-RECAP",
    "SCHOLAR-DUMP-IN-DEV",
    "TOO-MANY-SENSES-REVIEW",
    "INCONSISTENT-ORIGIN-OPENING",
    "ORIGIN-GRAMMAR-CASE",
    "SELF-ECHO-IN-DEV",
)

OFFICIAL_BOOK_NAMES = (
    "المقاييس",
    "المفردات",
    "الفروق",
    "أساس البلاغة",
    "اللسان",
    "الصحاح",
    "العين",
    "المحكم",
    "التاج",
    "معجم لين",
)
OFFICIAL_BOOK_NAMES_NORM = {normalize_ar(x) for x in OFFICIAL_BOOK_NAMES}
TAFSIR_REF_PREFIX = normalize_ar("التحرير والتنوير")


def _is_tafsir_ref(ref):
    return normalize_ar((ref or "").strip()).startswith(TAFSIR_REF_PREFIX)


def _book_head(ref):
    cite = (ref or "").strip()
    if ":" in cite and not _is_tafsir_ref(cite):
        return cite.split(":", 1)[0].strip()
    return cite


def _is_official_book(ref):
    return normalize_ar(_book_head(ref)) in OFFICIAL_BOOK_NAMES_NORM


def origin_grammar_case_warning(development):
    """تحذير غير مانع لضبط الإعراب بعد «يدل على» أو بعد «:» قبل مطلع الأصل."""
    opening = (development or "")[:250]
    d = r"[\u064B-\u0652]*"
    patterns = (
        (rf"ي{d}د{d}ل{d}\s+ع{d}ل{d}ى?{d}\s+\*\*([^*]+)\*\*", ("ُ", "ٌ")),
        (r":\s*\*\*([^*]+)\*\*", ("ِ", "ٍ")),
    )
    for pattern, endings in patterns:
        for match in re.finditer(pattern, opening):
            inner = (match.group(1) or "").strip()
            words = inner.split()
            if not words:
                continue
            first = words[0].strip("\"'»«()[]{}،,.:؛;!؟?")
            # قد تتأخر الشدّة أو السكون عن حركة الإعراب في الترتيب اليونيكودي
            first = first.rstrip("ّْٰـ")
            if first.endswith(endings):
                return True
    return False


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
# §3.2: يُمنع اختلاق نسبة «شاعر قديم/جاهلي» ما لم ترد العبارة في الأرشيف أو hissi
ANCIENT_POET_PHRASES = ["شاعر قديم", "شاعر جاهلي"]
# §3.2: الشاهد استعمال عربي قديم فقط؛ لا حديث ولا أثر ولا أقوال مفسرين
BANNED_HADITH_ISNAD_PHRASES = [
    "في الحديث",
    "وفي الحديث",
    "من الحديث",
    "حديث:",
    "عن النبي",
    "عن رسول الله",
    "قال رسول الله",
    "صلى الله عليه",
    "في الأثر",
    "عن ابن عباس",
    "عن ابن مسعود",
    "قال مجاهد",
    "قال قتادة",
]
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
BANNED_PURPOSE_OVERREACH = [
    "في مساق",
    "مساق التعجيز",
    "والتهكم",
    "للتهكم",
    "للتعجيز",
    "للتوبيخ",
    "للتهديد",
    "غرض الآية",
    "سياق الآية",
    "المراد في الآية",
    "المراد من الآية",
    "المقصود في الآية",
    "أراد الله",
    "جاءت الآية ل",
    "يرجح إرادة",
    "يرجح معنى",
    "صالحان في موضعه",
    "حمله على المعنيين",
    "الأرجح في الآية",
    "المراد به في الآية",
]  # صيغ الترجيح التفسيري المحظورة
EMPTY_CLOSER_PATTERNS = [
    re.compile(
        r"(?:و)?(?:قد\s+)?(?:جري|يجري)\s+"
        r"(?:(?:اللفظ|الفعل|الوصف|الاسم|الاستعمال|المعني)\s+)?"
        r"في\s+(?:التنزيل|القران|الاية)\s+علي\s+هذا\s+(?:المعني|الاصل|الوجه)"
    ),
    re.compile(r"وعليه\s+يجري\s+الاستعمال\s+في\s+الاية"),
    re.compile(r"علي\s+هذا\s+الوجه\s+تجري\s+في\s+التنزيل"),
    re.compile(r"(?:وقد\s+)?استقر\s+(?:المعني|اللفظ)\s+في\s+هذا\s+السياق"),
]
TASHKEEL_RE = re.compile(r"[\u064B-\u0652\u0670]")
ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064A]")
BOLD_PAIR_RE = re.compile(r"\*\*([^*]+)\*\*")
WORDS_RE = re.compile(r"[\u0621-\u064A\u064B-\u0652\u0670]+")
SINGLE_STAR_RE = re.compile(r"(?<!\*)\*(?!\*)")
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
UTHMANI_SPECIAL_RE = re.compile(r"[\u06D6-\u06DC\u06DE\u06E9]")
PAGENUM_IN_PROSE_RE = re.compile(r"\b\d{4,}\b")
IMPURE_REF_RE = re.compile(
    r"https?://|www\.|\.json|\.txt|\.db|shamela|9776", re.IGNORECASE
)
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
    " \t\n\r،؛؟!«»“”‘’()[]{}:;.,-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"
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
                re.search(r"(?:^|\s)اي\s*(?::|انه|أن|بمعنى|كذا)(?=\s|$)", nq)
                is not None
            )
        return re.search(r"(?:^|\s)اي(?=\s|$)", nq) is not None
    return nm in nq


def _normalize_colon_spacing(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == ":":
            while out and out[-1].isspace():
                out.pop()
            out.append(":")
            i += 1
            while i < n and text[i].isspace():
                i += 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def hadith_example_flags(old_example: str):
    """يرفض صيغ عزو الحديث/الأثر/أقوال المفسرين دون حظر لفظ «حديث» وحده في الشعر."""
    if not old_example:
        return []
    text = _normalize_colon_spacing(normalize_ar(old_example))
    text = re.sub(r"\s+", " ", text)
    for phrase in BANNED_HADITH_ISNAD_PHRASES:
        target = _normalize_colon_spacing(normalize_ar(phrase))
        if target in text:
            return ["EXAMPLE-HADITH-DISALLOWED"]
    return []


def quote_policy_flags(old_example: str, warnings=None):
    """فحوص سياسة الشاهد (منفصلة لسهولة اختبارها): تعيد قائمة الرايات."""
    flags = []
    if not old_example:
        return flags
    flags.extend(hadith_example_flags(old_example))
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
        is_poetry = bool(SINGLE_STAR_RE.search(q))
        for marker in BANNED_QUOTE_DEF_MARKERS:
            if _quote_has_marker(nq, marker, is_poetry):
                flag = f"EXAMPLE-DEFINITIONAL-QUOTE:{marker.strip()}"
                if flag not in flags:
                    flags.append(flag)
        if (
            not is_poetry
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
    for flag in unattributed_ancient_poet_flags(
        old_example, archive_quotes, hissi_quote
    ):
        if flag not in flags:
            flags.append(flag)
    quotes = re.findall(r"«([^»]+)»", old_example)
    for q in quotes:
        q_no_bold = q.replace("**", "")
        pieces = [p for p in SINGLE_STAR_RE.split(q_no_bold) if p.strip()]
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


def unattributed_ancient_poet_flags(old_example, archive_quotes, hissi_quote):
    """يرفض وصف القائل بـ«شاعر قديم/جاهلي» إن لم ترد العبارة في الأرشيف أو hissi."""
    if not old_example:
        return []
    n = normalize_ar(old_example)
    flags = []
    for phrase in ANCIENT_POET_PHRASES:
        if normalize_ar(phrase) not in n:
            continue
        np = normalize_quote(phrase)
        in_hissi = np in (hissi_quote or "")
        in_archive = any(np in aq for aq in (archive_quotes or []))
        if not in_hissi and not in_archive:
            flags.append(f"UNATTRIBUTED-ANCIENT-POET:{phrase}")
    return flags


def maqayis_origin_quote_flags(development, archive):
    """يتحقق أن أي اقتباس «...» منسوب لابن فارس/المقاييس في أول 450 حرفاً
    أو عند جملة ابن فارس وارد في archive.maqayis."""
    dev = development or ""
    matches = list(re.finditer(r"«([^»]+)»", dev))
    if not matches:
        return []

    def _near_ibn_faris(m):
        before = dev[max(0, m.start() - 200) : m.start()]
        seg = re.split(r"[.!?؟\n]", before)[-1]
        nseg = normalize_ar(seg)
        verbs = ("قال", "بقول", "قوله", "نص", "ذكر", "عبارة", "صدر", "صدّر", "حكي")
        return "ابن فارس" in nseg and any(v in nseg for v in verbs)

    def _attributed(m):
        # إحالة [المقاييس] ملحقة مباشرة بالاقتباس
        tail = dev[m.end() : m.end() + 30]
        if re.match(r"^[\s،,:؛\-]*\[\s*المقاييس\s*\]", tail):
            return True
        # أو نسبة صريحة لابن فارس في الجملة/العبارة السابقة للاقتباس
        before = dev[max(0, m.start() - 160) : m.start()]
        seg = re.split(r"[.!?؟\n]", before)[-1]
        nseg = normalize_ar(seg)
        verbs = ("قال", "بقول", "قوله", "نص", "ذكر", "عبارة", "صدر", "صدّر", "حكي")
        return "ابن فارس" in nseg and any(v in nseg for v in verbs)

    src = ((archive or {}).get("sources") or {}) if isinstance(archive, dict) else {}
    entries = (src.get("maqayis") or {}).get("entries") or []
    maqayis_norm = " ".join(
        normalize_quote((e or {}).get("text") or "")
        for e in entries
        if isinstance(e, dict)
    )
    for m in matches:
        if m.start() >= 450 and not _near_ibn_faris(m):
            continue
        if not _attributed(m):
            continue
        nq = normalize_quote((m.group(1) or "").replace("**", ""))
        if not nq:
            continue
        if not maqayis_norm or nq not in maqayis_norm:
            return ["ORIGIN-QUOTE-NOT-IN-MAQAYIS"]
    return []


def _strip_quoted_contexts(text: str) -> str:
    """يجرد الآيات {..} والاقتباسات «..» و﴿..﴾ قبل فحص كلام المؤلف."""
    t = re.sub(r"\{[^{}]*\}", " ", text or "")
    t = re.sub(r"«[^«»]*»", " ", t)
    t = re.sub(r"﴿[^﴿﴾]*﴾", " ", t)
    return t


_DEV_STOPWORDS_RAW = """
من في علي الي عن أن إن ما لا ثم و أو أم بل لكن قد كان كانت يكون تكون هذا هذه ذلك تلك
الذي التي الذين هو هي هم هن به بها له لها مع عند كما أيضا حتى إذا إذ حيث كي لن لم لما
وهو وهي ومن وفي وعلي الي يا أيها أيتها كل بعض غير بين ماذا متى أين كيف لماذا كذلك هناك هنا
هنالك إنما كأن لكنه لكنها فهو فهي فمن ففي فما وقد فكان فكانت وكذلك أيضا ولا وما وإن وأن
لأنه لأنها بأن بأنه بما لما اليه ذا ذي أولئك هؤلاء ايضا حتي اذا اذ انه انها لكي فقد
ومما مما فيما بما ذات لدي منذ خلال حول دون سوي سواء بيد امام خلف فوق تحت قبل بعد حين
وقت يوم ربما لعل ليس لست لسنا لستم لسن الا اما انهم اننا انكم انتم نعم بلي اجل
عند عليه عليها فيها فيه منها منه بهما لهما منهم منهما أنفسهم نفسه نفسها وذلك وتلك وهذا
وهذه والذين واللذين اللذين
"""
_DEV_STOPWORDS = {normalize_ar(w) for w in _DEV_STOPWORDS_RAW.split()}
_DEV_ATTRIBUTION_RE = re.compile(
    r"وهذا المعني (?:من|متفرع عن|متفرع من|مشتق من|مشتق من ذلك|من صريح|راجع الي|مبني علي) "
    r"(?:ذلك )?الاصل(?: (?:الاول|الثاني|الثالث|الرابع|الخامس|السادس|السابع|الثامن|التاسع|العاشر))?"
)


def _dev_is_stop(word: str) -> bool:
    if word in _DEV_STOPWORDS:
        return True
    if len(word) > 3 and word[0] in "وفبل" and word[1:] in _DEV_STOPWORDS:
        return True
    return False


def self_echo_in_dev_warning(development: str) -> bool:
    """تحذير غير مانع: تكرار 4 كلمات متصلة أو تقارب جملتين داخل development."""
    raw = development or ""
    # يُستثنى اسم الأصل المبرز في أول صدر الفقرة من مقارنة التكرار
    t = re.sub(r"\*\*[^*]+\*\*", " ", raw, count=1)
    t = t.replace("**", " ").replace("«", " ").replace("»", " ")
    t = re.sub(r"\[[^\]]*\]", " ", t)
    t = normalize_ar(t)
    t = _DEV_ATTRIBUTION_RE.sub(" ", t)
    t = re.sub(r"(?:للمادة )?عند ابن فارس", " ", t)
    t = t.replace("ابن فارس", " ")
    sentences = []
    for part in re.split(r"[.!؟?؛\n]+", t):
        toks = re.findall(r"[\u0621-\u064a0-9]+", part)
        if toks:
            sentences.append(toks)

    windows = []
    for si, toks in enumerate(sentences):
        for i in range(len(toks) - 3):
            w = tuple(toks[i : i + 4])
            content_n = sum(0 if _dev_is_stop(x) else 1 for x in w)
            if content_n < 2:
                continue
            windows.append((si, i, w))

    for a in range(len(windows)):
        sia, pa, wa = windows[a]
        for b in range(a + 1, len(windows)):
            sib, pb, wb = windows[b]
            if sia == sib and abs(pa - pb) < 4:
                continue
            if wa == wb:
                return True
            # تطابق 4 كلمات مع اختلاف كلمة واحدة في جملتين مختلفتين
            if sia != sib:
                diff = sum(1 for x, y in zip(wa, wb) if x != y)
                shared_content = sum(
                    1 for x, y in zip(wa, wb) if x == y and not _dev_is_stop(x)
                )
                if diff == 1 and shared_content >= 2:
                    return True
            # تقارب عالٍ على مستوى الكلمات
            if sia != sib and SequenceMatcher(None, wa, wb).ratio() >= 0.75:
                shared_content = sum(
                    1 for x in set(wa) & set(wb) if not _dev_is_stop(x)
                )
                if shared_content >= 2:
                    return True

    # تقارب جملتين بنسبة عالية على مستوى كلمات المحتوى
    units = []
    for toks in sentences:
        ct = [w for w in toks if not _dev_is_stop(w) and len(w) > 1]
        if len(ct) >= 5:
            units.append(ct)
    for i in range(len(units)):
        for j in range(i + 1, len(units)):
            a, b = units[i], units[j]
            sa, sb = set(a), set(b)
            inter = sa & sb
            if len(inter) < 4:
                continue
            jac = len(inter) / len(sa | sb) if (sa | sb) else 0
            overlap = len(inter) / min(len(sa), len(sb)) if sa and sb else 0
            seq = SequenceMatcher(None, a, b).ratio()
            if seq >= 0.62 or jac >= 0.52 or overlap >= 0.75:
                return True
    return False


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


def sanitization_flags(text: str):
    """فحوص التطهير القياسية للنصوص والمراجع: أرقام عارية، أرقام صفحات، ومراجع غير نقية."""
    if not isinstance(text, str):
        return []
    out = []
    if has_bare_citation(text):
        out.append("BARE-CITATION")
    if PAGENUM_IN_PROSE_RE.search(text):
        out.append("PAGENUM-IN-PROSE")
    if IMPURE_REF_RE.search(text):
        out.append("IMPURE-REF")
    return out


def purpose_overreach_flags(text: str):
    """يرفض التصريح بغرض الآية البلاغي أو مراد الله فيها بعد تجريد «...» والآيات."""
    n = re.sub(r"\s+", " ", normalize_ar(_strip_quoted_contexts(text or "")))
    for phrase in BANNED_PURPOSE_OVERREACH:
        target = re.sub(r"\s+", " ", normalize_ar(phrase)).strip()
        if target and target in n:
            return ["AYAH-PURPOSE-OVERREACH"]
    return []


def empty_closer_flags(development: str):
    n = re.sub(r"\s+", " ", normalize_ar(development or ""))
    for pat in EMPTY_CLOSER_PATTERNS:
        if pat.search(n):
            return ["EMPTY-TANZIL-CLOSER"]
    return []


def example_in_development_flags(development: str):
    raw = development or ""
    n = re.sub(r"\s+", " ", normalize_ar(raw))
    for phrase in (
        "ومن امثاله",
        "من امثالهم",
        "مثل العرب",
        "ومن شواهده",
        "قول الشاعر",
        "قال الشاعر",
    ):
        if phrase in n:
            return ["EXAMPLE-IN-DEVELOPMENT"]
    for q in re.findall(r"«([^»]+)»", raw):
        words = re.findall(r"[\u0621-\u064A]+", normalize_ar(q))
        if len(words) >= 4:
            return ["EXAMPLE-IN-DEVELOPMENT"]
    return []


def scholar_dump_warning(development: str) -> bool:
    clean = _strip_quoted_contexts(development or "")
    n = re.sub(r"\s+", " ", normalize_ar(clean))
    verbs = r"(?:قال|ذكر|روي|روى|نقل|حكي|حكى|أورد|نص|استشهد)"
    names = (
        r"(?:ابن|ابو|أبو|أبي|الراغب|الجوهري|الازهري|الأزهري|الزمخشري|"
        r"سيبويه|اللغويون|اللغويين|اهل|أهل|اللسان|التاج|المحكم|الصحاح|"
        r"المفردات|الفروق|المقاييس)"
    )
    matches = re.findall(rf"{verbs}\s+{names}", n)
    return len(matches) >= 3


def tashkeel_ratio(text: str) -> float:
    t = re.sub(r"«[^«»]*»", " ", text or "")
    letters = len(ARABIC_LETTER_RE.findall(t))
    if not letters:
        return 0.0
    return len(TASHKEEL_RE.findall(t)) / letters


def _vowel_signature(word: str):
    return "".join(TASHKEEL_RE.findall(word or ""))


def _bare_word(word: str) -> str:
    return TASHKEEL_RE.sub("", word or "")


def homograph_pair_flags(text: str):
    """يرصد تكرار كلمتين متطابقتين رسماً متجاورتين بواو/أو دون اختلاف ضبط."""
    words = WORDS_RE.findall(text or "")
    for i, w1 in enumerate(words):
        if len(_bare_word(w1)) < 3 or i + 1 >= len(words):
            continue
        w2 = words[i + 1]
        bare2 = _bare_word(w2)
        candidates = []
        # الواو المتصلة بالكلمة الثانية مثل: العقر والعقر
        if len(bare2) >= 4 and bare2.startswith("و"):
            w2_no_conj = re.sub(r"^و[\u064B-\u0652\u0670]*", "", w2)
            candidates.append(w2_no_conj)
        # واو/أو منفصلة بين الكلمتين
        if bare2 in ("و", "او", "أو") and i + 2 < len(words):
            candidates.append(words[i + 2])
        for cand in candidates:
            if (
                len(_bare_word(cand)) >= 3
                and _bare_word(w1) == _bare_word(cand)
                and _vowel_signature(w1) == _vowel_signature(cand)
            ):
                return ["HOMOGRAPH-PAIR-UNVOCALIZED"]
    return []


def text_style_warnings(definition: str, development: str, old_example: str = ""):
    out = []
    if tashkeel_ratio(definition) > 0.32 or tashkeel_ratio(development) > 0.32:
        out.append("EXCESSIVE-TASHKEEL")
    for text in (definition, development, old_example):
        for m in BOLD_PAIR_RE.finditer(text or ""):
            j = m.start() - 1
            while j >= 0 and TASHKEEL_RE.match(text[j]):
                j -= 1
            if j >= 0 and ARABIC_LETTER_RE.match(text[j]):
                if "ATTACHED-BOLD-PREFIX" not in out:
                    out.append("ATTACHED-BOLD-PREFIX")
                break
        if "ATTACHED-BOLD-PREFIX" in out:
            break
    if homograph_pair_flags(definition) or homograph_pair_flags(development):
        out.append("HOMOGRAPH-PAIR-UNVOCALIZED")
    return out


def _is_ayah_citation(cite):
    parts = [part.strip() for part in cite.split(":")]
    if len(parts) == 3:
        if parts[0] != "التحرير والتنوير":
            return False
        name, num = parts[1], parts[2]
    elif len(parts) == 2:
        name, num = parts
    else:
        return False
    if not name or any(ch in name for ch in "[]"):
        return False
    return num.isdecimal()


def _strip_tafsir_prefix(cite):
    nc = normalize_ar(cite)
    prefix = "التحرير والتنوير"
    if nc.startswith(prefix):
        rest = nc[len(prefix) :].lstrip()
        if rest.startswith(":"):
            return rest[1:].strip()
    return nc


def _is_bullet_ayah_gap(gap_raw):
    text = gap_raw.strip()
    if text.startswith("**"):
        text = text[2:].lstrip()
    if not text.startswith("["):
        return False
    close = text.find("]")
    if close < 0:
        return False
    text = text[close + 1 :]
    idx = 0
    while idx < len(text) and text[idx].isspace():
        idx += 1
    if idx == 0 or "\n" not in text[:idx] or not text.startswith("-", idx):
        return False
    after_dash = text[idx + 1 :]
    stripped = after_dash.lstrip()
    if len(stripped) == len(after_dash) or not stripped.startswith("**"):
        return False
    return not stripped[2:].strip()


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
            if _is_ayah_citation(cite):
                nc = _strip_tafsir_prefix(cite)
                if nc not in cites:
                    cites.append(nc)
        if len(cites) > 3:
            out.append("TOO-MANY-AYAHS-IN-DEVELOPMENT")
            break
    # رصد رصف الآيات بالواو دون فاصل شارح كافٍ
    ayah_quotes = list(re.finditer(r"\{[^{}]*\}", development or ""))
    for prev, nxt in zip(ayah_quotes, ayah_quotes[1:]):
        gap_raw = (development or "")[prev.end() : nxt.start()]
        # بنود الآيات الصافية المشروعة ليست رصفاً نصياً قديماً
        if _is_bullet_ayah_gap(gap_raw):
            continue
        gap = re.sub(r"\[[^\]]*\]", " ", gap_raw)
        gap = normalize_ar(gap)
        letters = len(re.findall(r"[\u0621-\u064A]", gap))
        if letters < BARE_AYAH_GAP_MIN:
            out.append("BARE-AYAH-LISTING")
            break
    return out


def _word_tokens_for_echo(text: str):
    t = re.sub(r"\[[^\]]*\]", " ", text or "").replace("**", " ")
    return re.findall(r"[\u0621-\u064A0-9]+", normalize_ar(t))


def _definition_echo(definition: str, development: str) -> bool:
    ndev = normalize_quote(development or "")
    for sentence in re.split(r"[.!?؟\n؛،:]+", definition or ""):
        ns = normalize_quote(sentence)
        if len(ns) >= 25 and ns in ndev:
            return True
    dw = _word_tokens_for_echo(definition)
    dv = _word_tokens_for_echo(development)
    if len(dw) >= 6 and len(dv) >= 6:
        dev_grams = {" ".join(dv[i : i + 6]) for i in range(len(dv) - 5)}
        for i in range(len(dw) - 5):
            if " ".join(dw[i : i + 6]) in dev_grams:
                return True
    return False


def detached_waw_flags(text: str) -> bool:
    prose = _strip_quoted_contexts(text or "")
    if re.search(r"(?:^|\s)و\s", prose):
        return True
    if re.search(r"(?:^|\s)و\s+(?=\*\*)", text or ""):
        return True
    return False


def _development_checks(definition, development, flags, warnings):
    for flag in speculation_flags(development):
        if flag not in flags:
            flags.append(flag)
    for flag in empty_closer_flags(development):
        if flag not in flags:
            flags.append(flag)
    if _definition_echo(definition, development) and "DEFINITION-ECHO" not in warnings:
        warnings.append("DEFINITION-ECHO")
    if (
        origin_grammar_case_warning(development)
        and "ORIGIN-GRAMMAR-CASE" not in warnings
    ):
        warnings.append("ORIGIN-GRAMMAR-CASE")
    if self_echo_in_dev_warning(development) and "SELF-ECHO-IN-DEV" not in warnings:
        warnings.append("SELF-ECHO-IN-DEV")
    for w in development_style_warnings(development):
        if w not in warnings:
            warnings.append(w)
    ndev = re.sub(r"\s+", " ", normalize_ar(development or ""))
    if (
        any(
            normalize_ar(p) in ndev
            for p in (
                "استقر المعنى في هذا السياق",
                "استقر اللفظ في هذا السياق",
                "استقر في سياق",
                "وبذلك يجتمع في هذا المعنى",
            )
        )
        and "CLICHE-CLOSING-RECAP" not in warnings
    ):
        warnings.append("CLICHE-CLOSING-RECAP")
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
        if not isinstance(senses, list):
            add("SENSES-EMPTY")
            return flags, warnings
        if senses and len(senses) >= 7:
            warnings.append("TOO-MANY-SENSES-REVIEW")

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
        occ_rows = root_occurrences(con, rid)
        occ_map = {o["word_ayah_id"]: o for o in occ_rows}

        assigned = {}
        sense_nos = []
        root_origin_counts = set()
        root_bases = set()
        origin_first_bold = {}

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
            if not isinstance(raw_def, str) or not (
                MIN_DEF <= len(definition) <= MAX_DEF
            ):
                add(f"{tag}:LEN-DEFINITION:{len(definition)}")
            if not isinstance(raw_dev, str) or not (
                MIN_DEV <= len(development) <= MAX_DEV
            ):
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
            _content_checks(development, "development", flags)
            for field_text in (definition, development, old_example_text):
                if detached_waw_flags(field_text):
                    add("DETACHED-WAW")
            for field_text in (definition, development):
                for flag in purpose_overreach_flags(field_text):
                    add(flag)
            for flag in example_in_development_flags(development):
                add(flag)
            if (
                scholar_dump_warning(development)
                and "SCHOLAR-DUMP-IN-DEV" not in warnings
            ):
                warnings.append("SCHOLAR-DUMP-IN-DEV")
            for w in text_style_warnings(definition, development, old_example_text):
                if w not in warnings:
                    warnings.append(w)
            if old_example_text:
                _content_checks(old_example_text, "old_example", flags)
                _quote_checks(
                    old_example_text, archive_quotes, hissi_quote, flags, warnings
                )
            for flag in maqayis_origin_quote_flags(development, archive):
                add(flag)
            for field_name, field_text in (
                ("label", label if isinstance(label, str) else ""),
                ("definition", definition),
                ("old_example", old_example_text),
                ("development", development),
            ):
                for term in meta_pipeline_leaks(field_text):
                    add(f"META-PIPELINE-LEAK:{field_name}:{term}")
                for flag in sanitization_flags(field_text):
                    add(flag)
            bad_u = uthmani_symbols_in(development)
            if bad_u:
                add(
                    "UTHMANI-SYMBOLS-IN-DEVELOPMENT:"
                    + " ".join(f"U+{ord(c):04X}" for c in bad_u)
                )
            _development_checks(definition, development, flags, warnings)

            # refs
            def_refs = s.get("definition_refs")
            ex_refs = s.get("example_refs") or []
            dev_refs = s.get("development_refs")
            if not isinstance(def_refs, list) or not all(
                isinstance(x, str) for x in def_refs
            ):
                add(f"{tag}:BAD-DEFINITION-REFS")
                def_refs = []
            if not isinstance(ex_refs, list) or not all(
                isinstance(x, str) for x in ex_refs
            ):
                add(f"{tag}:BAD-EXAMPLE-REFS")
                ex_refs = []
            if not isinstance(dev_refs, list) or not all(
                isinstance(x, str) for x in dev_refs
            ):
                add(f"{tag}:BAD-DEVELOPMENT-REFS")
                dev_refs = []
            if old_example is not None and not ex_refs:
                add("EMPTY-EXAMPLE-REFS")
            for ref in def_refs + ex_refs + dev_refs:
                for flag in sanitization_flags(ref):
                    add(flag)

            for blk, text, refs in (
                ("definition", definition, def_refs),
                ("example", old_example_text, ex_refs),
                ("development", development, dev_refs),
            ):
                missing_r, orphan_r = _refs_parity(text, refs)
                if missing_r or orphan_r:
                    add(
                        f"{tag}:REFS-PARITY-{blk}:missing={missing_r[:2]}|orphan={orphan_r[:2]}"
                    )

            for r in def_refs + ex_refs:
                if not _is_tafsir_ref(r) and not _is_official_book(r):
                    add(f"{tag}:BAD-BOOK-NAME:{r}")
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
                    add(
                        f"{tag}:LOCATION-MISMATCH:{wid}:{loc}!={occ_map[wid]['location']}"
                    )

            known_dev_sources = {
                normalize_ar(x)
                for x in (
                    *DEV_SOURCES,
                    "أساس البلاغة",
                    "اللسان",
                    "الصحاح",
                    "العين",
                    "المحكم",
                    "التاج",
                    "معجم لين",
                )
            } | hissi_refs_norm
            for r in dev_refs:
                rn = normalize_ar(r)
                parsed = parse_ayah_ref(r, by_norm)
                if parsed is None:
                    if not _is_tafsir_ref(r) and not _is_official_book(r):
                        add(f"{tag}:BAD-DEVELOPMENT-REF:{r}")
                        continue
                    if has_source_material_dev(r, archive):
                        continue
                    if rn in known_dev_sources:
                        add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")
                    else:
                        add(f"{tag}:BAD-DEVELOPMENT-REF:{r}")
                    continue
                if not normalize_ar(r).startswith(normalize_ar("التحرير والتنوير")):
                    add("BARE-AYAH-REF-DISALLOWED")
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
            ndev = re.sub(r"\s+", " ", normalize_ar(development))
            if ob != "non_analogical" and ono is not None:
                if not BOLD_PAIR_RE.search(development[:220]):
                    add("ORIGIN-NOT-BOLDED")
            first_bold = BOLD_PAIR_RE.search(development)
            if isinstance(ono, int) and first_bold:
                fb = re.sub(r"\s+", " ", normalize_ar(first_bold.group(1))).strip()
                if ono in origin_first_bold and origin_first_bold[ono] != fb:
                    if "INCONSISTENT-ORIGIN-OPENING" not in warnings:
                        warnings.append("INCONSISTENT-ORIGIN-OPENING")
                else:
                    origin_first_bold.setdefault(ono, fb)
            ordinal_matches = []
            for m in re.finditer(
                r"الاصل\s+(الاول|الثاني|الثالث|الرابع|الخامس|السادس|السابع|الثامن|التاسع|العاشر)",
                ndev,
            ):
                prefix = ndev[max(0, m.start() - 30) : m.start()]
                if re.search(
                    r"(?:^|\s)(?:لا\s+من|وليس\s+من|ليس\s+من|بخلاف|دون|غير)\s*$",
                    prefix,
                ):
                    continue
                ordinal_matches.append((m.group(1), ORDINAL_MAP[m.group(1)]))
            for _, ordinal in ordinal_matches:
                if isinstance(ono, int) and ordinal != ono:
                    flag = f"{tag}:ORIGIN-ATTRIBUTION-MISMATCH:{ordinal}!={ono}"
                    if flag not in flags:
                        flags.append(flag)
            if (
                isinstance(ono, int)
                and isinstance(oc, int)
                and oc >= 2
                and not any(ordinal == ono for _, ordinal in ordinal_matches)
            ):
                flag = f"{tag}:ORIGIN-ATTRIBUTION-MISMATCH:missing-explicit-origin"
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
                        for k in (
                            "لا تنقاس",
                            "لا ينقاس",
                            "لا يقاس",
                            "غير منقاس",
                            "لا ينساق",
                        )
                    ):
                        add(f"{tag}:NONANALOGICAL-NOT-STATED")
                elif (
                    isinstance(oc, int)
                    and oc >= 1
                    and not any(
                        k in normalize_ar((development or "")[:280])
                        for k in (
                            "معرب",
                            "اعجمي",
                            "جامد",
                            "لا ينساق",
                            "غير منساق",
                            "شاذ",
                            "ابدال",
                            "لا يرجع",
                        )
                    )
                ):
                    add(f"{tag}:ORIGIN-NO-DECLARATION-MISSING")

        if senses:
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
                    add(
                        f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}"
                    )

            elif info["basis"] == "hissi_other":
                if basis != "hissi_other":
                    add(f"ORIGIN-BASIS-MISMATCH:expected=hissi_other got={basis}")

                if declared is not None and declared != info["count"]:
                    add(
                        f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}"
                    )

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
            elif isinstance(e.get("note"), str):
                for flag in sanitization_flags(e["note"]):
                    add(flag)

        missing_occ = sorted(set(occ_map) - set(assigned) - excluded)
        if missing_occ:
            locs = [occ_map[w]["location"] for w in missing_occ[:5]]
            add(f"MISSING-OCCURRENCES:{len(missing_occ)}:{locs}")
        if not senses and not (
            len(assigned) == 0 and len(excluded) == len(occ_map) and len(occ_map) > 0
        ):
            add("SENSES-EMPTY")
        return flags, sorted(set(warnings))
    finally:
        if own:
            con.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: gate_sense.py <payload.json> <root>")
        return 2
    try:
        payload_path = safe_input_path(sys.argv[1], bases=TMP_BASES)
        payload = json.loads(payload_path.read_text(encoding="utf-8-sig"))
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
