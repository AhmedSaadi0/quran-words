#!/usr/bin/env python3
"""
Stage R: تصحيح كتابة الجذور العربية (الهمزة/الألف/الياء) من مرجعية معجمية.

المشكلة
--------
`data/quran_words.db:roots.root` مبنيّة من جذور Quranic Arabic Corpus (نظام
Buckwalter) عبر خريطة تحويل في `build_morphology.py` فيها خطآن قاتلان:

    "A": "ى"     ← الألف (همزة قطع / ألف مجرّاة) صارت ألفاً مقصورة
    "}" / ">"    ← رموز الهمزة coronal مربوطة/مقلوبة بلا أثر

فنتجت جذور مثل:  ىمن (الصحيح: أمن)   ىكل (أكل)   ىخر (أخر)
                  ىبب (أبّ لا يَبِب)   بدى (بدأ)   سىل (سأل)
وأفسدت `root_meanings` و`root_glosses` و`root_ai_summary` و`masadir`
و`derivatives` كلها، لأن المعاني جُمعت على `normalize_ar(root)` التي تدمج
(أ/إ/آ/ا) في (ا) و(ى/ي) في (ي) — فجذر "أمن" أخذ معاني جذر "يمن".

المصدر المعجمي المعتمد
----------------------
`data/arabic_roots.json` (26,067 جذراً من تسعة معاجم: المفردات للراغب،
لسان العرب، الصحاح، المحكم، العين، القاموس، تاج العروس، أساس البلاغة،
والمعجم العربي الإنجليزي). هذا هو المرجع المعتمد لكتابة الجذر.

الخوارزمية
----------
لكل جذر خام (Buckwalter) من QAC:
  1. توليد كل الصيغ العربية الممكنة (A → ا/أ/إ/آ/ٱ/ى/ؤ … و y → ي/ى).
  2. تطبيع كل صيغة إلى "بصمة" (همزات وألفات موحّدة) والبحث في المعجم.
  3. استخراج الشواهد الإملائية من الكلمات القرآنية الحاملة للجذر فعلاً:
     مطابقة الجذر داخل الكلمة على مستوى *صفوف الحروف* (لا الحروف نفسها)،
     فـ«وَلى» و«أولياء» تُحسبان شاهداً واحداً على الراءف ى لا الياء.
  4. ترتيب المرشحين على: (أ) تطابق الشواهد القرآنية، (ب) أولوية المعجم
     العربي على المعجم الإنجليزي، (ج) نظافة الإملاء.
  5. الحسم النهائي-ALOverrides في `scripts/root_overrides.json` (قرار لغوي).

المخرجات
--------
  data/root_corrections.csv        جدول الجذر الخام ← الجذر المصحّح + الشاهد
  (stdout)                         تقرير موجز + الحالات التي تحتاج يداً

الاستعمال:
  python3 scripts/resolve_roots.py                 # تقرير + CSV
  python3 scripts/resolve_roots.py --review        # عرض كل الحالات للعين
  python3 scripts/resolve_roots.py --pending       # الحالات الملتبسة فقط
  python3 scripts/resolve_roots.py --only Amn,bdA  # فحص مجموعة
"""

import argparse
import collections
import csv
import json
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "quran_words.db"
LEXICON_PATH = BASE_DIR / "data" / "arabic_roots.json"
OUT_CSV = BASE_DIR / "data" / "root_corrections.csv"
OVERRIDES_PATH = Path(__file__).resolve().parent / "root_overrides.json"

# ---------------------------------------------------------------------------
# 1) Buckwalter (Quranic Arabic Corpus) → العربية
# ---------------------------------------------------------------------------
BW_CONSONANT = {
    "b": "ب", "p": "ة", "t": "ت", "v": "ث", "j": "ج", "H": "ح", "x": "خ",
    "d": "د", "*": "ذ", "r": "ر", "z": "ز", "s": "س", "$": "ش", "S": "ص",
    "D": "ض", "T": "ط", "Z": "ظ", "E": "ع", "g": "غ", "f": "ف", "q": "ق",
    "k": "ك", "l": "ل", "m": "م", "n": "ن", "h": "ه", "w": "و", "y": "ي",
    "A": "ا", "'": "ء", "<": "إ", ">": "آ", "}": "أ", "&": "ؤ", "|": "آ",
    "{": "ٱ", "%": "ٱ", "~": "ّ", "`": "ٰ", "Y": "ئ", "F": "ً", "N": "ٌ",
    "K": "ٍ", "^": "ْ", "a": "", "u": "", "i": "", "o": "",
}

# صيغ الألف/الياء الملتبسة داخل الجذر — تُولَّد كلها ثم يُختار المعجمي
# (A في QAC = ألف المجرّدة: تمثّل أ/إ/آ/ا/ى، وحين تنقل الهمزة إلى الحرف
#  التالي يبقى الجذر ثلاثياً: جاء = ج أ ء ← فـ"y" قد تكون همزة لا ياء)
AMBIGUOUS_VARIANTS = {
    "A": ["ا", "أ", "إ", "آ", "ٱ", "ى", "ؤ", "ئ", "ء"],
    "y": ["ي", "ى", "أ", "إ", "آ", "ء", "ؤ", "ئ"],
}

# ---------------------------------------------------------------------------
# 2) التطبيع والصفوف (classes)
# ---------------------------------------------------------------------------
TASHKEEL = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
HAS_TASHKEEL = re.compile("[\u064B-\u0652\u0653-\u0655\u0670\u06D6-\u06ED]")
NON_LETTER = re.compile(r"[^ء-ي]")
ALEF_LIKE = "اأإآٱٰ"
_ALEF_TR = str.maketrans({c: "ا" for c in ALEF_LIKE})

# صف الحروف: الحروف التي تتبادل في الإملاء تُوحَّد في صف واحد
_LETTER_CLASS = {}
for _c in ALEF_LIKE:
    _LETTER_CLASS[_c] = "A"
_LETTER_CLASS["ى"] = "Y"
_LETTER_CLASS["ي"] = "Y"
_LETTER_CLASS["ؤ"] = "W"
_LETTER_CLASS["و"] = "W"
_LETTER_CLASS["ة"] = "H"
_LETTER_CLASS["ه"] = "H"
_LETTER_CLASS["ئ"] = "Y"


def strip_tashkeel(text):
    return TASHKEEL.sub("", text or "").replace("ـ", "")


def signature(text):
    """بصمة الجذر: بلا تشكيل، الألفات مجمّعة، ى=ي، ؤ=و، ئ=ي، ة=ه."""
    s = strip_tashkeel(text).translate(_ALEF_TR)
    return s.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه")


def char_class(ch):
    return _LETTER_CLASS.get(ch, ch)


# المصحف تكتب همزة الألف همزةً مفردة فوق الساكن: «خَطَـٔا» = خطأ
DETACHED_HAMZA = re.compile("[\u0654\u0655]")


def word_letters(text):
    """حروف الكلمة: الهمزة المفردة تُقرأ همزة الألف قبل حذف التشكيل."""
    return NON_LETTER.sub("", strip_tashkeel(DETACHED_HAMZA.sub("\u0623", text)))


# أولوية المعاجم: الرقم الأكبر = موثوق أكثر لغوياً
BOOK_RANK = {
    "المفردات في غريب القرآن للراغب الأصفهاني": 8,
    "لسان العرب لابن منظور": 7,
    "تاج اللغة وصِحاح العربية للجوهري": 7,
    "المحكم والمحيط الأعظم لابن سيده الأندلسي": 6,
    "كتاب العين للخليل بن أحمد الفراهيدي": 6,
    "القاموس المحيط للفيروزآبادي": 5,
    "تاج العروس لمرتضى الزبيدي": 5,
    "أساس البلاغة للزمخشري": 4,
    "المعجم العربي الإنجليزي": 1,
}
MIN_BOOK_RANK = 1          # المعجم الإنجليزي (Lane) مصدر كلاسيكي معتمد

# ---------------------------------------------------------------------------
# 3) توليد الصيغ الممكنة من الجذر الخام
# ---------------------------------------------------------------------------
def expand_variants(raw_root):
    """كل الصيغ العربية الممكنة لجذر QAC الخام (A و y ملتبستان)."""
    per_pos = [AMBIGUOUS_VARIANTS.get(ch, [BW_CONSONANT.get(ch, ch)]) for ch in raw_root]
    variants = [""]
    for choices in per_pos:
        variants = [v + c for v in variants for c in choices]
    seen, out = set(), []
    for v in variants:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def default_arabic(raw_root):
    """الكتابة الافتراضية (A→ا، y→ي) تُستخدم كبصمة مطابقة داخل الكلمات."""
    return "".join(BW_CONSONANT.get(c, c) for c in raw_root)


# ---------------------------------------------------------------------------
# 4) الشواهد الإملائية من الكلمات القرآنية
# ---------------------------------------------------------------------------
PREFIX_STRIP = "وفبكلتسهٱا"


def _match_at(wclass, j, raw_root, pattern):
    """أطول بادئة متطابقة ابتداءً من الموضع j — تتسامح مع الهمزة المنفصلة (ء).

    يُرجع (عدد المواضع المتطابقة، قائمة مواضعها).
    """
    matched = []
    for i, pc in enumerate(pattern):
        if j + i >= len(wclass):
            break
        wc = wclass[j + i]
        if raw_root[i] in AMBIGUOUS_VARIANTS:
            if wc != pc and wc != "\u0621":
                break
        elif wc != pc:
            break
        matched.append(i)
    return len(matched), matched


def _word_evidence(words, raw_root):
    """مواقع الجذر داخل كل كلمة + الصف المستعمل في كل موضع ملتبس.

    تُطابَق الكلمة بنمط *صفوف* الحروف (A=الهمزات والألفات، Y=ي/ى …)
    فتصحّ مطابقة «وَلى» و«أولياء» على الراءف ى، وتُقبل الهمزة المفردة
    حيث تكتب الكلمة «درأ» بـ«درء» و«هزأ» بـ«هزء».
    """
    pattern = "".join(char_class(c) for c in default_arabic(raw_root))
    n = len(pattern)
    spans = []
    for w in words:
        letters = word_letters(w)
        if len(letters) < n:
            continue
        wclass = "".join(char_class(c) for c in letters)
        for j in range(len(wclass)):
            if wclass[j] != pattern[0]:
                continue
            length, positions = _match_at(wclass, j, raw_root, pattern)
            if length < min(2, n):
                continue                              # بادئة قصيرة بلا قيمة
            spans.append({
                "word": w,
                "raw_start": j,
                "at_word_start": j == 0,
                "at_word_end": length == n and j + n == len(wclass),
                "letters": letters,
                "positions": positions,
            })
    return spans


def _vote(span, pos, raw_root):
    """الحرف المستعمل فعلياً في موضع الجذر `pos` داخل هذه الكلمة.

    الهمزة المفردة: بعد ألف ⇒ همزة رابعة مستقلة (جآء = جاء)، وإلا ⇒ همزة فوق
    الألف نُقلت إلى ما بعدها (درء = درأ، سـٔل = سأل).
    """
    idx = span["raw_start"] + pos
    if idx < 0 or idx >= len(span["letters"]):
        return None
    ch = span["letters"][idx]
    if ch == "\u0626":
   # ئ لا ة
        # ئ في وسط الكلمة = راءف همزة (جِئْت = جاء، سَئِح = ساح)،
        # وبعد ألف = ائ (مِائَة = مأى)
        prv = span["letters"][idx - 1] if idx > 0 else ""
        return "\u0649" if prv in ALEF_LIKE else "\u0623"
    if ch == "\u0621":
        prv = span["letters"][idx - 1] if idx > 0 else ""
        if prv in ALEF_LIKE:
            return "\u0621"
        return "أ"
    return ch


def evidence_for(words, raw_root):
    """{position: (Counter شواهد طرفية, Counter شواهد داخلية)} لكل موضع ملتبس."""
    spans = _word_evidence(words, raw_root)
    n = len(raw_root)
    strong = {i: collections.Counter() for i in range(n)}
    weak = {i: collections.Counter() for i in range(n)}
    for span in spans:
        for pos in span["positions"]:
            if raw_root[pos] not in AMBIGUOUS_VARIANTS:
                continue
            # الشاهد القاطع هو موضعٌ طرف الجذر: طرف الكلمة نفسه
            at_edge = ((pos == 0 and span["at_word_start"]) or
                       (pos == len(raw_root) - 1 and span["at_word_end"]))
            cls = _vote(span, pos, raw_root)
            if cls is None:
                continue
            (strong if at_edge else weak)[pos][cls] += 1
    return strong, weak, spans


# ---------------------------------------------------------------------------
# 5) تحميل المعجم
# ---------------------------------------------------------------------------
def load_lexicon_index():
    """بصمة الجذر -> [(صورة الجذر المعجمية, أفضل رتبة معجم)]"""
    raw = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    index = collections.defaultdict(list)
    for headword, entries in raw.items():
        if not headword or HAS_TASHKEEL.search(headword):
            continue
        rank = max((BOOK_RANK.get(e.get("book_name", ""), 0) for e in entries), default=0)
        index[signature(headword)].append((headword, rank))
    return index


# ---------------------------------------------------------------------------
# 6) اختيار الصيغة الصحيحة
# ---------------------------------------------------------------------------
def char_kind(ch):
    """تصنيف الحرف لأغراض المقارنة مع الشواهد — هو نفسه صف المطابقة."""
    return _LETTER_CLASS.get(ch, ch)


def _best(votes):
    return votes.most_common(1)[0][0] if votes else None


def _top(votes):
    """(الحرف الأظهر, عدد أصواته)"""
    return (votes.most_common(1)[0] if votes else (None, 0))


def score_candidate(candidate, rank, raw_root, strong, weak):
    """درجة المرشح: أكبر = أفضل."""
    score = 0.0
    n = len(raw_root)
    last = n - 1
    kinds = [char_kind(c) for c in candidate]

    # (أ) الشواهد القرآنية — المرجع الأسمى لكتابة الجذر، موضعاً موضعاً
    for pos in range(n):
        if raw_root[pos] not in AMBIGUOUS_VARIANTS:
            continue
        edge, edge_n = _top(strong.get(pos))
        seen = _best(weak.get(pos))
        if edge is not None:
            score += 12 if candidate[pos] == edge else (
                3 if kinds[pos] == char_kind(edge) else -10)
        elif seen is not None:
            # في وسط الكلمة تكتب المصحف الياء بدل الألف المقصورة، فالصف
            # وحده دليل هنا (قَرِيمَة/قرية، عَصِيّ/عصى)
            score += 5 if kinds[pos] == char_kind(seen) else -6
        # همزة منفصلة (ء) في آخر الجذر ⇒ صيغته بالهمزة (أ): درأ، هزأ، بأس
        observed = edge if edge is not None else seen
        if observed == "ء" and pos == last:
            score += 4 if candidate[-1] == "أ" else -4

    # (ب) قاعدة الراءف: همزة قطع في أول الجذر، وألف مقصورة في آخره افتراضاً
    if raw_root[0] == "A" and candidate[0] == "أ":
        score += 6
    for i in range(1, last):
        if raw_root[i] == "A" and candidate[i] == "أ":
            score += 3            # سأل، نَبَأ، قَرَأ، رَأَى، دَرَأ
    # الراءفWeak ي/ى: غلبت الألف المقصورة إلا بدليل قاطع على الياء
    edge, edge_n = _top(strong.get(last))
    total = sum(strong.get(last, {}).values())
    decisive = edge is not None and edge_n >= 3 and edge_n >= 2 * (total - edge_n)
    if raw_root[last] in "Ay" and candidate[-1] == "ى" and not decisive:
        score += 4

    # (ج) موثوقية المعجم العربي
    score += 0.8 * rank
    # (د) نظافة الإملاء
    score += 3 if len(candidate) == n else -8
    if HAS_TASHKEEL.search(candidate):
        score -= 12
    if any(c in "أإآ" for c in candidate[1:-1]):
        score -= 1
    return score


def fallback_spelling(raw_root, strong, weak):
    """قاعدة صياغة الجذر حين لا وجود له في المعجم (الحواشي والصفير)."""
    last = len(raw_root) - 1
    votes = strong.get(last) or weak.get(last)
    top = votes.most_common(1)[0][0] if votes else None
    chars = []
    for i, ch in enumerate(raw_root):
        if ch == "A":
            if i == 0:
                chars.append("أ")
            elif i == last and top == "Y":
                chars.append("ى")
            else:
                chars.append("ا")
        elif ch == "y":
            chars.append("ى" if (i == last and top == "Y") else "ي")
        else:
            chars.append(BW_CONSONANT.get(ch, ch))
    return "".join(chars)


# ---------------------------------------------------------------------------
# 7) الأدلة: الجذور الخام وكلماتها من الـ DB
# ---------------------------------------------------------------------------
def load_raw_roots_and_words(max_words=80):
    """{raw_root: {"count": int, "words": Counter}}"""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    data = collections.defaultdict(lambda: {"count": 0, "words": collections.Counter()})
    query = """
        SELECT wm.segments, w.text, w.text_clean
        FROM word_morphology wm
        JOIN word_ayah wa ON wa.id = wm.word_ayah_id
        JOIN words w ON w.id = wa.word_id
        WHERE wm.segments IS NOT NULL AND wm.segments <> ''
    """
    for seg, text, clean in conn.execute(query):
        raw = None
        for part in json.loads(seg):
            feats = part.get("features") or {}
            if "root" in feats:
                raw = feats["root"]
        if not raw:
            continue
        entry = data[raw]
        entry["count"] += 1
        entry["words"][text or clean] += 1        # يُجرَّد داخل word_letters
    conn.close()
    for entry in data.values():
        entry["words"] = collections.Counter(
            dict(entry["words"].most_common(max_words)))
    return data


# ---------------------------------------------------------------------------
# PUBLIC API: resolve_all
# ---------------------------------------------------------------------------
def resolve_all(overrides=None, review=False, only=None, corpus=None):
    """يحلّ كل الجذور الخام ويعيد (rows)."""
    overrides = overrides or {}
    lexicon = load_lexicon_index()
    corpus = corpus if corpus is not None else load_raw_roots_and_words()

    rows = []
    for raw, info in sorted(corpus.items(), key=lambda kv: -kv[1]["count"]):
        if only and raw not in only:
            continue
        words = list(info["words"])

        # --- مرشحون من المعجم ---
        candidates = {}
        for var in expand_variants(raw):
            for headword, rank in lexicon.get(signature(var), []):
                if len(headword) != len(raw):
                    continue
                prev = candidates.get(headword)
                if prev is None or rank > prev:
                    candidates[headword] = rank
        # لا يُعتمد إلا معجم عربي كلاسيكي
        solid = {h: r for h, r in candidates.items() if r >= MIN_BOOK_RANK}
        if solid:
            candidates = solid

        strong, weak, _spans = evidence_for(words, raw)
        best, best_score, ranked = None, None, []
        for headword, rank in candidates.items():
            s = score_candidate(headword, rank, raw, strong, weak)
            ranked.append((s, headword))
            if best_score is None or s > best_score or (s == best_score and headword < best):
                best, best_score = headword, s
        ranked.sort(key=lambda t: (-t[0], t[1]))
        in_lexicon = int(bool(candidates))
        if best is None:
            best = fallback_spelling(raw, strong, weak)

        rows.append({
            "raw_root": raw,
            "corrected_root": overrides.get(raw, best),
            "auto_choice": best,
            "occurrences": info["count"],
            "words": " ".join(w for w, _ in info["words"].most_common(6)),
            "in_lexicon": in_lexicon,
            "n_candidates": len(candidates),
            "top_candidates": " | ".join(f"{h}({s:.0f})" for s, h in ranked[:4]),
            "vote_end": strong.get(len(raw) - 1, {}).most_common(3),
            "vote_mid": weak.get(len(raw) - 1, {}).most_common(3),
            "overridden": 1 if raw in overrides else 0,
        })

    if review:
        for r in rows:
            flag = "*" if r["overridden"] else " "
            print(f"{flag}{r['raw_root']:8s} → {r['corrected_root']:8s} "
                  f"[{r['in_lexicon']}] {r['occurrences']:5d} "
                  f"end={r['vote_end']} mid={r['vote_mid']} "
                  f"{r['top_candidates'][:60]}")
    return rows


# ---------------------------------------------------------------------------
def write_csv(rows, path=OUT_CSV):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            r = dict(r)
            r["vote_end"] = str(r["vote_end"])
            r["vote_mid"] = str(r["vote_mid"])
            w.writerow(r)
    print(f"→ {path} ({len(rows)} سطراً)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--review", action="store_true", help="عرض كل الحالات")
    ap.add_argument("--pending", action="store_true", help="الحالات الملتبسة فقط")
    ap.add_argument("--only", help="قائمة جذور خام مفصولة بفاصلة")
    ap.add_argument("--out", help="مسار CSV بديل")
    ns = ap.parse_args()

    overrides = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8")) \
        if OVERRIDES_PATH.exists() else {}
    only = set(ns.only.split(",")) if ns.only else None
    rows = resolve_all(overrides, ns.review, only)

    if ns.review:
        pass
    else:
        changed = [r for r in rows if r["auto_choice"] != r["corrected_root"]]
        no_lex = [r for r in rows if not r["in_lexicon"]]
        print(f"جذور محلولة   : {len(rows)}")
        print(f"مطابقة للقاعدة: {len(rows) - len(changed)} | مُصحَّحة يدوياً: {len(changed)}")
        print(f"بلا معجم (قاعدة صياغة): {len(no_lex)}")
        for r in no_lex:
            print(f"   {r['raw_root']} → {r['corrected_root']}  [{r['occurrences']} موضعاً]")
    write_csv(rows, Path(ns.out) if ns.out else OUT_CSV)


if __name__ == "__main__":
    main()
