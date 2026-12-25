#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص نوعي خفيف لحمولات المعنى السياقي لا يحل محل بوابة gate_sense.

يفحص:

- مطابقة الشواهد المقتبسة في old_example لنصوص bundle.json (مع تنبيه بتر محتمل).
- أنماطاً صرفية غير مشكولة (فعل يفعل، الأوزان، تكرار لغات بلا تشكيل).
- تفتيتاً عددياً مبدئياً (أصل واحد مع أكثر من 5 مداخل).
- تنافراً محتملاً بين عنوان المدخل وجذرِه (تنبيه غير قاطع).
- ألفاظاً معاصرة مريبة في المعنى القرآني/المعجمي.
- تقادم/عدم تطابق payload.json مع أرشيف data/senses إن وُجد (تحذير
  PAYLOAD-ARCHIVE-MISMATCH؛ راجع scripts/audit_sense_sync.py للفحص التفصيلي).
- مؤشرات جمع معنى آخر داخل تعريف/تطور: ألفاظ مثل «يقابلها/يقابله»، تكرار
  العناوين، تطابق فتح التعريف بين مدخلين، أو فتح تعريف قالبي ممنوع.
- فحوص خفيفة إضافية: غياب تظليل الكلمة في مطلع التعريف، عدد كلمات العنوان
  خارج 2–6، وغياب تظليل الكلمة المعنية داخل الشاهد.

الاستعمال:
    python3 scripts/audit_sense_quality.py [root ...] [--strict] [--json]
الافتراضي: فحص كل data/sense_work/*/payload.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "scripts"))
from sense_rules import normalize_quote, strip_d, normalize_ar  # noqa: E402
from audit_sense_sync import compare_payload_archive  # noqa: E402

DIAC_RE = re.compile(r"[\u064B-\u0652\u0670\u0640]")


def arabic_tokens(text):
    tokens = []
    start = None
    value = text or ""
    for idx, ch in enumerate(value):
        if "\u0621" <= ch <= "\u064a":
            if start is None:
                start = idx
        elif start is not None:
            tokens.append(value[start:idx])
            start = None
    if start is not None:
        tokens.append(value[start:])
    return tokens


def is_arabic_token(text):
    return bool(text) and all("\u0621" <= ch <= "\u064a" for ch in text)


MODERN_TERMS = (
    "الطائرة",
    "الطائرات",
    "السيارة",
    "السيارات",
    "القطار",
    "القطارات",
    "الكمبيوتر",
    "الحاسوب",
    "الإنترنت",
    "الهاتف",
    "الهواتف",
    "التلفاز",
    "الراديو",
    "الميكروفون",
    "الدراجة",
    "المطار",
    "المصعد",
)
DANGLING_WORDS = {"بنا", "بكم", "بهم"}
WARN_PREFIXES = ("WARN",)
# مؤشرات (غير قاطعة) لجمع معنى آخر أو مقارنته داخل تعريف/تطور
OTHER_SENSE_MARKERS = (
    "يقابلها",
    "يقابله",
    "يقابل ذلك",
    "المعنى المقابل",
    "المعنى الآخر",
    "بمعنى آخر",
    "أيضا بمعنى",
)
BAD_DEFINITION_OPENINGS = ("في هذا السياق", "في كلام العرب")


def payload_paths(args, base: Path = BASE) -> list[Path]:
    if args:
        out = []
        for r in args:
            p = base / "data" / "sense_work" / r / "payload.json"
            if p.exists():
                out.append(p)
            else:
                print(f"WARN NO-PAYLOAD {r}", file=sys.stderr)
        return out
    return sorted((base / "data" / "sense_work").glob("*/payload.json"))


def collect_strings(obj, out: list[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            collect_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_strings(v, out)
    elif isinstance(obj, str):
        out.append(obj)


def bundle_corpus(root: str, base: Path = BASE) -> list[str] | None:
    p = base / "data" / "sense_work" / root / "bundle.json"
    if not p.exists():
        return None
    b = json.loads(p.read_text(encoding="utf-8"))
    raw: list[str] = []
    if b.get("hissi"):
        raw.append(b["hissi"])
    arc = b.get("archive") or {}
    for key in ("lexicons", "maqayis", "furuq"):
        for x in arc.get(key) or []:
            if isinstance(x, dict):
                for k in ("definition", "text"):
                    if x.get(k):
                        raw.append(x[k])
    muf = arc.get("mufradat")
    if isinstance(muf, dict) and muf.get("definition"):
        raw.append(muf["definition"])
    # Normalize each source separately to preserve approximate boundaries.
    return [normalize_quote(x) for x in raw if x]


def strip_quoted_contexts(text: str) -> str:
    """تجريد الآيات والاقتباسات والمراجع قبل فحص كلام المؤلف."""
    t = re.sub(r"\{[^{}]*\}", " ", text or "")
    t = re.sub(r"«[^«»]*»", " ", t)
    t = re.sub(r"﴿[^﴿﴾]*﴾", " ", t)
    t = re.sub(r"\[[^\]]*\]", " ", t)
    return t


def other_sense_markers(text: str) -> list[str]:
    prose = normalize_ar(strip_quoted_contexts(text or ""))
    prose = re.sub(r"\s+", " ", prose)
    return [
        f"POSSIBLE-OTHER-SENSE-MARKER:{term}"
        for term in OTHER_SENSE_MARKERS
        if normalize_ar(term) in prose
    ]


def definition_opening_key(definition: str) -> str | None:
    t = (definition or "").replace("**", " ")
    t = strip_d(t)
    toks = arabic_tokens(t)
    if len(toks) < 5:
        return None
    key = " ".join(toks[:5])
    return key if len(key) >= 20 else None


def payload_archive_drift(payload, root: str, base: Path = BASE) -> list[str]:
    if not root:
        return []
    p = base / "data" / "senses" / root[0] / f"{root}.json"
    if not p.exists():
        cands = sorted((base / "data" / "senses").glob(f"*/{root}.json"))
        if not cands:
            return []
        p = cands[0]
    try:
        archive = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return ["PAYLOAD-ARCHIVE-MISMATCH:unreadable-archive"]
    diffs = compare_payload_archive(payload, archive)
    if not diffs:
        return []
    return [f"PAYLOAD-ARCHIVE-MISMATCH:{len(diffs)}:{diffs[0][:120]}"]


def extract_quotes(old_example: str) -> list[str]:
    text = (old_example or "").replace("**", "")
    quotes = re.findall(r"«([^»]+)»", text)
    pieces: list[str] = []
    for q in quotes:
        # Split verse hemistichs on a single star only.
        for p in re.split(r"(?<!\*)\*(?!\*)", q):
            p = p.strip()
            if len(normalize_quote(p)) >= 8:
                pieces.append(p)
    return pieces


def check_examples(root: str, s: dict, corpus: list[str]) -> list[str]:
    flags: list[str] = []
    old_ex = s.get("old_example") or ""
    if not old_ex:
        return flags
    pieces = extract_quotes(old_ex)
    is_poetry = "*" in old_ex.replace("**", "")
    for p in pieces:
        np = normalize_quote(p)
        found_at = None
        for src in corpus:
            i = src.find(np)
            if i >= 0:
                found_at = (src, i)
                break
        if found_at is None:
            flags.append(f"EXAMPLE-NOT-IN-BUNDLE:{np[:35]}")
            continue
        src, i = found_at
        tail = src[i + len(np) :]
        p_tokens = arabic_tokens(strip_d(p))
        last = p_tokens[-1] if p_tokens else ""
        # A hemistich ending with a word that normally needs a complement, while source continues.
        if (
            is_poetry
            and last in DANGLING_WORDS
            and re.match(r"^\s+[\u0621-\u064A]", tail)
        ):
            flags.append(f"EXAMPLE-POSSIBLE-TRUNCATION:{np[-35:]}")
    return flags


def has_unvocalized_pattern(text: str) -> list[str]:
    flags: list[str] = []
    if re.search(r"(?<![\u064B-\u0652])فعل\s+يفعل(?![\u064B-\u0652])", text):
        flags.append("UNVOCALIZED-PATTERN:فعل يفعل")
    for m in re.finditer(r"على\s+وزن\s+([^\s،؛.:\[\]]+)", text):
        tok = m.group(1)
        if (
            is_arabic_token(tok)
            and len(tok) <= 4
            and not tok.startswith("ال")
            and not DIAC_RE.search(tok)
        ):
            flags.append(f"UNVOCALIZED-WEIGHT:{tok}")
    for m in re.finditer(r"(?:لغات|لغة)[^.\n،؛]{0,120}", text):
        toks = arabic_tokens(m.group(0))
        for a, b in zip(toks, toks[1:]):
            if a == b and len(a) >= 2 and not DIAC_RE.search(a):
                flags.append(f"DUPLICATE-UNVOCALIZED-FORM:{a}")
                break
    return flags


def takes_form(text: str) -> list[str]:
    return [
        f"MODERN-TERM:{w}"
        for w in MODERN_TERMS
        if normalize_ar(w) in normalize_ar(text)
    ]


def root_letters(root: str) -> set[str]:
    t = strip_d(root)
    t = re.sub(r"[اأإآوىيئؤء]", "", t)
    return set(t)


def _strong_letters(text: str) -> set[str]:
    letters = set(re.sub(r"[^\u0621-\u064A]", "", strip_d(text)))
    return {c for c in letters if c not in "اأإآوىيئؤء"}


def label_root_mismatch(root: str, label: str, definition: str) -> bool | None:
    core = root_letters(root)
    if len(core) < 2:
        return None
    label_letters = _strong_letters(label)
    m = re.match(r"^\s*\*\*([^*]+)\*\*", definition or "")
    first_bold = m.group(1) if m else ""
    bold_letters = _strong_letters(first_bold)
    if not label_letters and not bold_letters:
        return None
    # تنبيه منخفض الثقة: لا يظهر أي من حروف الجذر في العنوان ولا في أول لفظ مبرز بالتعريف.
    return not (core & label_letters or core & bold_letters)


def audit_root(path: Path, base: Path = BASE) -> tuple[str, list[str]]:
    d = json.loads(path.read_text(encoding="utf-8-sig"))
    root = d.get("root") or path.parent.name
    issues: list[str] = []
    issues.extend(payload_archive_drift(d, root, base=base))
    corpus = bundle_corpus(root, base=base)
    if corpus is None:
        issues.append("NO-BUNDLE")
        corpus = []
    senses = d.get("senses") or []
    origin_count = None
    for s in senses:
        if isinstance(s.get("origin_count"), int):
            origin_count = s.get("origin_count")
            break
    if origin_count == 1 and len(senses) > 5:
        issues.append(f"FRAGMENTED-SENSES:origin_count=1,senses={len(senses)}")
    label_groups: dict[str, list[tuple[int, str]]] = {}
    opening_groups: dict[str, list[int]] = {}
    for s in senses:
        if not isinstance(s, dict):
            continue
        sn = s.get("sense_no")
        if not isinstance(sn, int):
            continue
        tag = f"[{sn}]"
        definition = s.get("definition") or ""
        development = s.get("development") or ""
        for f in ("definition", "development"):
            text = definition if f == "definition" else development
            for fl in has_unvocalized_pattern(text):
                issues.append(f"{tag}:{f}:{fl}")
            for fl in takes_form(text):
                issues.append(f"{tag}:{f}:{fl}")
            for fl in other_sense_markers(text):
                issues.append(f"{tag}:{f}:{fl}")
        if definition.strip():
            if not re.match(r"^\s*\*\*[^*]+\*\*", definition):
                issues.append(f"{tag}:definition:DEFINITION-NO-BOLD-OPENING")
            norm_open = re.sub(r"\s+", " ", strip_d(definition)).lstrip()
            for bad in BAD_DEFINITION_OPENINGS:
                if norm_open.startswith(strip_d(bad)):
                    issues.append(f"{tag}:definition:BAD-OPENING-TEMPLATE:{bad}")
        old = s.get("old_example") or ""
        if old and "«" in old:
            quotes = re.findall(r"«([^»]+)»", old)
            if quotes and not any(re.search(r"\*\*[^*]+\*\*", q) for q in quotes):
                issues.append(f"{tag}:old_example:EXAMPLE-NO-BOLD-IN-QUOTE")
        for fl in check_examples(root, s, corpus):
            issues.append(f"{tag}:old_example:{fl}")
        label = s.get("label") or ""
        mm = label_root_mismatch(root, label, definition)
        if mm:
            issues.append(f"{tag}:label:LABEL-ROOT-MISMATCH:{label}")
        lw = len(arabic_tokens(strip_d(label.replace("**", ""))))
        if lw and not (2 <= lw <= 6):
            issues.append(f"{tag}:label:LABEL-WORD-COUNT:{lw}")
        lkey = re.sub(r"\s+", " ", normalize_ar(label.replace("**", ""))).strip()
        if lkey:
            label_groups.setdefault(lkey, []).append((sn, label))
        okey = definition_opening_key(definition)
        if okey:
            opening_groups.setdefault(okey, []).append(sn)
    for group in label_groups.values():
        sns = sorted({sn for sn, _ in group})
        if len(sns) > 1:
            label_text = group[0][1]
            for sn in sns:
                issues.append(f"[{sn}]:label:DUPLICATE-LABEL:{label_text}:senses={sns}")
    for key, sns_raw in opening_groups.items():
        sns = sorted(set(sns_raw))
        if len(sns) > 1:
            for sn in sns:
                issues.append(
                    f"[{sn}]:definition:DUPLICATE-DEFINITION-OPENING:"
                    f"senses={sns}:{key[:40]}"
                )
    return root, issues


def main(argv=None, base: Path = BASE) -> int:
    ap = argparse.ArgumentParser(description="فحص نوعي خفيف لحمولات المعنى السياقي")
    ap.add_argument("roots", nargs="*", help="أسماء جذور مقيدة؛ الافتراضي كل الحمولات")
    ap.add_argument("--strict", action="store_true", help="إرجاع 1 عند وجود أي تنبيه")
    ap.add_argument("--json", action="store_true", help="إخراج JSON")
    args = ap.parse_args(argv)
    results = []
    total = 0
    for p in payload_paths(args.roots, base=base):
        root, issues = audit_root(p, base=base)
        results.append({"root": root, "issues": issues})
        total += len(issues)
    if args.json:
        print(
            json.dumps(
                {"roots": len(results), "issues": total, "results": results},
                ensure_ascii=False,
                indent=1,
            )
        )
    else:
        for item in results:
            if item["issues"]:
                print(item["root"], " :: ", " | ".join(item["issues"]))
        print(f"SCANNED={len(results)} ISSUES={total}")
    return 1 if args.strict and total else 0


if __name__ == "__main__":
    raise SystemExit(main())
