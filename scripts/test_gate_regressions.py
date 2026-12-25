#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اختبارات انحدار بوابة 3.0 + اختبار ظل على الحمولات الحالية والمراجعات.

يُشغَّل من جذر المستودع:
    python3 scripts/test_gate_regressions.py
يعيد 0 إذا نجحت كل التأكيدات، 1 إذا انكسر شيء.
"""

import copy
import glob
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "scripts"))

import gate_root as g  # noqa: E402
import gate_rules as R  # noqa: E402

FAILS = []
PASSES = []


def check(name, condition, detail=""):
    if condition:
        PASSES.append(name)
        print(f"PASS  {name}")
    else:
        FAILS.append((name, detail))
        print(f"FAIL  {name}  {detail}")


def load(path):
    return json.load(open(path, encoding="utf-8-sig"))


def test_terms():
    print("\n== 1) حدود الألفاظ والفخاخ النصية ==")
    cases = [
        ("كان ذلك قبل البعثة", False),
        ("البعثة النبوية", True),
        ("البعثرة", False),
        ("بعثرة", False),
        ("الزنيم", False),
        ("الزناد", False),
        ("الزنى", True),
        ("الزنا", True),
        ("هذه الشرعة", False),
        ("الشرعي", True),
        ("الشرعية", True),
        ("الإسلامي", True),
        ("قبل الإسلام", False),
        ("دخل في الإسلام", True),
        ("الجنتين", False),
        ("الجنة", True),
        ("الهدية", False),
        ("الهدي", True),
        ("الآخروي", True),
        ("المبعث", True),
    ]
    for text, expected in cases:
        blocking, _ = g.check_hissi_impurity(text)
        check(
            f"term: {text}",
            bool(blocking) == expected,
            f"expected blocking={expected}, got={blocking}",
        )


def test_current_payloads():
    print("\n== 2) اختبار الظل: 84 حمولة حالية ==")
    paths = sorted(glob.glob(os.path.join(BASE, "build/dsf41/payloads/*.json")))
    bad = []
    for p in paths:
        root = os.path.basename(p)[:-5]
        flags = g.gate_payload(load(p), root, strict=True)
        blocking = g.blocking_flags(flags)
        if blocking:
            bad.append((root, blocking))
    check(f"current payloads pass ({len(paths)})", not bad, str(bad[:5]))
    for root, flags in bad[:10]:
        print("   ", root, flags)


def test_review_payloads():
    print("\n== 3) اختبار الظل: 8 ملفات مراجعة ==")
    expected_real = {
        "رهو": "FABRICATED-ARCHIVE-REF",
        "لات": "FABRICATED-ARCHIVE-REF",
        "معى": "NONARABIC",
        "نبز": "NONARABIC",
    }
    for p in sorted(glob.glob(os.path.join(BASE, "data/review/*.json"))):
        root = os.path.basename(p)[:-5]
        d = load(p)
        flags = g.gate_payload(d.get("payload", {}), root, strict=True)
        blocking = g.blocking_flags(flags)
        print(f"   {root}: {blocking or 'PASS'}")
        if root in expected_real:
            check(
                f"review {root} keeps real failure",
                any(expected_real[root] in f for f in blocking),
                str(blocking),
            )
        if root in ("قدح", "قضب"):
            check(
                f"review {root} no false HISSI-IMPURITY",
                not any("HISSI-IMPURITY" in f for f in blocking),
                str(blocking),
            )


def test_multi_core():
    print("\n== 4) MULTI-CORE-MISSING ==")
    p = os.path.join(BASE, "build/dsf41/payloads/وفض.json")
    if not os.path.exists(p):
        check("multi-core sample exists", False, p)
        return
    d = load(p)
    arc = g.load_root_archive("وفض")
    check("وفض is multi-core", bool(g.check_multi_core(arc, d["hissi"]) is not None))
    check("وفض current passes multi-core", g.check_multi_core(arc, d["hissi"]) == [])
    # جذور «أصلان/أصول ثلاثة» كانت لا تُكتشف قبل تطبيع النمط
    for root in ("قدح", "زمل", "حرد"):
        fp = os.path.join(BASE, f"build/dsf41/payloads/{root}.json")
        if not os.path.exists(fp):
            continue
        arc2 = g.load_root_archive(root)
        check(f"{root} multi-core detected", g.check_multi_core(arc2, "- **الأصل المادي العام: حركةٌ في الشيء** — أصلٌ واحد؛ بخلاف مجرد السكون.") == ["MULTI-CORE-MISSING"])
    broken = copy.deepcopy(d)
    first = broken["hissi"].splitlines()[0]
    # استبدال السطر الأول بسطر أحادي الأصل يحقق باقي شروط الفارق الجذري
    rest = "\n".join(broken["hissi"].splitlines()[1:])
    broken["hissi"] = (
        "- **الأصل المادي العام: حركةُ إيفاضٍ في السير والعدو** — "
        "أصلٌ واحدٌ في ظاهر اللفظ، يدل على الإسراع [المقاييس]؛ "
        "بخلاف مجرد السرعة العارضة.\n" + rest
    )
    flags = g.gate_payload(broken, "وفض", strict=True)
    check("multi-core missing is detected", "MULTI-CORE-MISSING" in flags, str(flags))


def test_narrow_markers():
    print("\n== 5) تضييق أنماط الأصل ==")
    p = os.path.join(BASE, "build/dsf41/payloads/عهن.json")
    if not os.path.exists(p):
        check("narrow marker sample exists", False, p)
        return
    d = load(p)
    broken = copy.deepcopy(d)
    rest = "\n".join(broken["hissi"].splitlines()[1:])
    broken["hissi"] = (
        "- **الأصل المادي العام: ماءٌ جارٍ في الوادي، لا يكون ذلك إلا في الجريان؛** "
        "بخلاف مجرد الماء الساكن الذي لا جريان فيه [المقاييس].\n" + rest
    )
    flags = g.gate_payload(broken, "عهن", strict=True)
    check("content word alone is not a pattern", "SEC7-PATTERN-MISSING" in flags, str(flags))
    # «حدّ» نمط أصل حدّي مشروع، لكن بحدود الكلمة لا داخل «أحد/حديد/تحديد».
    hadd = g._opening_body("- **الأصل المادي العام: حدّ نفيٍ زمانيٍّ** — ...")
    check("standalone حدّ is a pattern marker", g.has_pattern_marker(hadd), hadd)
    for word in ("أحد الشياء", "حديدٌ صلب", "تحديد الحدود"):
        wrong = g._opening_body("- **الأصل المادي العام: " + word + "** — ...")
        check(f"{word} is not a حدّ marker", not g.has_pattern_marker(wrong), wrong)


def test_refs_parity():
    print("\n== 6) REFS-PARITY ==")
    p = os.path.join(BASE, "build/dsf41/payloads/عهن.json")
    if not os.path.exists(p):
        check("parity sample exists", False, p)
        return
    d = load(p)
    broken = copy.deepcopy(d)
    if broken.get("hissi_refs"):
        broken["hissi_refs"] = broken["hissi_refs"][:-1]
    flags = g.gate_payload(broken, "عهن", strict=True)
    check("parity mismatch is detected", any(f.startswith("REFS-PARITY-hissi") for f in flags), str(flags))


def test_nonarabic_context():
    print("\n== 7) NONARABIC بالسياق ==")
    p = os.path.join(BASE, "build/dsf41/payloads/عهن.json")
    if not os.path.exists(p):
        check("nonarabic sample exists", False, p)
        return
    d = load(p)
    broken = copy.deepcopy(d)
    broken["tatawwur"] = broken["tatawwur"] + " but"
    flags = g.gate_payload(broken, "عهن", strict=True)
    non = [f for f in flags if f.startswith("NONARABIC:")]
    check("nonarabic is detected", bool(non), str(flags))
    check("nonarabic carries context", bool(non) and "@" in non[0], non[0] if non else "")


def test_primary_branch():
    print("\n== 8) WARN-PRIMARY-BRANCH-SUSPECT ==")
    # ظلم: المقاييس تنص على أصل وضعي (وضع الشيء في غير موضعه)
    arc = g.load_root_archive("ظلم")
    if not arc:
        check("ظلم archive exists", False, "missing")
        return
    fake = "- **الأصل المادي العام: الماءُ الجاري في الوادي** — ...؛ بخلاف مجرد الماء الساكن."
    flags = g.warn_primary_branch(arc, fake)
    check("branch-first line warns", flags == ["WARN-PRIMARY-BRANCH-SUSPECT"], str(flags))


def main():
    test_terms()
    test_current_payloads()
    test_review_payloads()
    test_multi_core()
    test_narrow_markers()
    test_refs_parity()
    test_nonarabic_context()
    test_primary_branch()
    print("\n" + "=" * 60)
    print(f"PASSED: {len(PASSES)} | FAILED: {len(FAILS)}")
    if FAILS:
        for name, detail in FAILS:
            print(f"  - {name}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
