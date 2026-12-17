#!/usr/bin/env python3
"""اختبارات وحدة لبوابة طبقة المعنى السياقي (قراءة فقط؛ لا تكتب في القاعدة).

التشغيل: python3 scripts/test_gate_sense.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_sense import (  # noqa: E402
    _development_checks,
    _is_warning,
    development_style_warnings,
    gate_payload,
    uthmani_symbols_in,
    meta_pipeline_leaks,
    quote_policy_flags,
    speculation_flags,
)
from sense_rules import (  # noqa: E402
    normalize_ar,
    origin_info,
    resolve_root,
    ro_connect,
    root_occurrences,
)

BASELINE_DEF = (
    "هذا تعريف سياقي تجريبي طويل بما يكفي لاجتياز حد الطول الأدنى في البوابة "
    "من غير أن يحتوي على أي أقواس مراجع أو عبارات ممنوعة."
)
BASELINE_DEV = (
    "أصل الكلمة يعود إلى الحبل والوصلة، وقد بيّن اللغويون أن أصل المدار هو الأصل الأول "
    "الذي تجتمع عليه الفروع، ثم جاء استعمالها في الآية على المعنى المذكور."
)

def refs_from(text):
    out = []
    for m in re.findall(r"\[(.*?)\]", text or ""):
        m = m.strip()
        if m and m not in out:
            out.append(m)
    return out


def strip_uthmani_marks(text):
    t = re.sub(r"[\u06D6-\u06DC\u06DE\u06E9]", " ", text or "")
    return re.sub(r"\s+", " ", t).strip()


def _dangling_words():
    return {
        normalize_ar(w)
        for w in (
            "من في على إلى عن بكل مع عند بين غير لا لم لن ما كما إلا ثم أو أم بل لكن أن إن لأن كي حتى الذي التي الذين اللاتي هم هن يا أيها أيتها قال قالوا"
        ).split()
    }


def default_bullet(root):
    con = ro_connect()
    try:
        rid, _ = resolve_root(con, root)
        row = con.execute(
            """SELECT a.surah, a.ayah, s.name_ar, a.text_uthmani
               FROM word_morphology m
               JOIN word_ayah wa ON wa.id = m.word_ayah_id
               JOIN ayat a ON a.id = wa.ayah_id
               JOIN surahs s ON s.id = a.surah
               WHERE m.root_id = ?
               ORDER BY a.surah, a.ayah, wa.position LIMIT 1""",
            (rid,),
        ).fetchone()
        toks = strip_uthmani_marks(row["text_uthmani"]).split()
        dangling = _dangling_words()
        chosen = toks
        if len(toks) > 8:
            chosen = None
            for n in range(8, 2, -1):
                if normalize_ar(toks[n - 1]) not in dangling:
                    chosen = toks[:n]
                    break
            if chosen is None:
                chosen = toks[:3]
        elif len(toks) > 2:
            if normalize_ar(toks[-1]) in dangling:
                for n in range(len(toks) - 1, 1, -1):
                    if normalize_ar(toks[n - 1]) not in dangling:
                        chosen = toks[:n]
                        break
        snippet = " ".join(chosen)
        return (
            f"- **{{{snippet}}}** [{row['name_ar']}: {row['ayah']}] — "
            "بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        )
    finally:
        con.close()


def find_quote_ending(ending):
    """يبحث في الآيات عن مقطع 3 كلمات ينتهي بكلمة معلّقة (ليست نهاية الآية)."""
    con = ro_connect()
    try:
        target = normalize_ar(ending)
        for r in con.execute(
            "SELECT s.name_ar, a.surah, a.ayah, a.text_uthmani FROM ayat a "
            "JOIN surahs s ON s.id=a.surah ORDER BY a.surah, a.ayah"
        ):
            toks = strip_uthmani_marks(r["text_uthmani"]).split()
            if len(toks) < 4:
                continue
            for i in range(2, len(toks) - 1):
                if normalize_ar(toks[i]) == target:
                    return r["name_ar"], r["ayah"], " ".join(toks[i - 2 : i + 1])
        return None
    finally:
        con.close()


def with_bullet(root, prose, bullet=None):
    return prose + "\n\n" + (bullet or default_bullet(root))


def make_payload(root, sense_overrides=None, exceptions=None):
    con = ro_connect()
    try:
        rid, root_name = resolve_root(con, root)
        assert rid and root_name
        occ = root_occurrences(con, rid)
        row = con.execute(
            "SELECT hissi FROM root_ai_summary WHERE root_id=?", (rid,)
        ).fetchone()
        info = origin_info(row["hissi"] if row else "")
        if info["basis"] == "non_analogical":
            defaults = {
                "origin_count": 0,
                "origin_no": None,
                "origin_label": None,
                "origin_basis": "non_analogical",
                "development": with_bullet(
                    root,
                    "هذه مادة لا تنقاس على قياس مطرد، وقد جاءت في الاستعمال على وجهها "
                    "المذكور من غير أن تُرد إلى أصل واحد، واستُعملت في الآية المرتبطة "
                    "بها استعمالاً واضحاً يدل على معناها السياقي.",
                ),
            }
        else:
            defaults = {
                "origin_count": info["count"] or 1,
                "origin_no": 1,
                "origin_label": "الحبل والوصلة",
                "origin_basis": info["basis"],
                "development": with_bullet(root, BASELINE_DEV),
            }
        sense = {
            "sense_no": 1,
            "label": "معنى تجريبي",
            "definition": BASELINE_DEF,
            "old_example": None,
            "definition_refs": [],
            "example_refs": [],
            "development_refs": [],
            "occurrences": [
                {"word_ayah_id": o["word_ayah_id"], "location": o["location"]}
                for o in occ
            ],
            **defaults,
        }
        if sense_overrides:
            sense.update(sense_overrides)
        sense["development_refs"] = refs_from(sense["development"])
        return {
            "root": root_name,
            "model": "test-model/CS-test",
            "generated_at": "2026-12-16",
            "senses": [sense],
            "exceptions": exceptions or [],
        }
    finally:
        con.close()


def blocking(flags):
    return [f for f in flags if not _is_warning(f)]


class QuotePolicyTests(unittest.TestCase):
    def test_rejects_lexicographer_preface_and_definitional_quote(self):
        old_example = (
            "قولُ أبي عبيدة في وصفه: «هو كل حبل حدرته من فوق» — أي أنزلته من علو."
        )
        flags = quote_policy_flags(old_example, warnings=[])
        self.assertIn("EXAMPLE-LEXICOGRAPHER-PREFACE:في وصفه", flags)
        self.assertTrue(
            any(f.startswith("EXAMPLE-DEFINITIONAL-QUOTE:هو كل") for f in flags)
        )

    def test_rejects_definitional_markers_inside_quote(self):
        for marker_quote in (
            "«ثم سمي كل ما يتوصل به إلى غيره سبباً»",
            "«تخذت مالا أي كسبته»",
            "«هو بمعنى كذا»",
            "«يقال له كذا»",
            "«الكلمة بالضم كذا»",
        ):
            flags = quote_policy_flags(marker_quote, warnings=[])
            self.assertTrue(
                any(f.startswith("EXAMPLE-DEFINITIONAL-QUOTE:") for f in flags),
                msg=marker_quote,
            )

    def test_accepts_poetry_witness_and_flags_non_poetry_for_review(self):
        warnings = []
        flags = quote_policy_flags(
            "قول زهير: «ومن هاب أسباب المنية يلقها * ولو رام أسباب السماء بسُلَّم» — أي طلب الصعود.",
            warnings=warnings,
        )
        self.assertEqual(flags, [])
        self.assertNotIn("NEEDS-EXAMPLE-REVIEW", warnings)

        warnings = []
        flags = quote_policy_flags(
            "من أمثال العرب: «رهبوت خير من رحموت» — أي لأن ترهب خير من أن ترحم.",
            warnings=warnings,
        )
        self.assertEqual(flags, [])
        self.assertIn("NEEDS-EXAMPLE-REVIEW", warnings)

    def test_accepts_poetry_with_kaannah_or_ayyu(self):
        for old_example in (
            "قول الشاعر: «كأنه العهد لم يخلق له أبداً * على الفراق» — تشبيه.",
            "قول الشاعر: «أيُّ امرئ من الرجال لا يُلام * على ما ليس من شأنه» — استفهام.",
        ):
            warnings = []
            flags = quote_policy_flags(old_example, warnings=warnings)
            self.assertEqual(flags, [], msg=old_example)
            self.assertNotIn("NEEDS-EXAMPLE-REVIEW", warnings)

    def test_still_rejects_definitional_prose_and_quotes(self):
        for old_example in (
            "«ثم سمي كل ما يتوصل به إلى غيره سبباً»",
            "من قولهم: «تخذت مالا أي كسبته» — شرح",
        ):
            flags = quote_policy_flags(old_example, warnings=[])
            self.assertTrue(
                any(f.startswith("EXAMPLE-DEFINITIONAL-QUOTE:") for f in flags),
                msg=old_example,
            )


class DevelopmentPolicyTests(unittest.TestCase):
    def test_speculation_phrases_are_flagged(self):
        for term in ("في البادية", "في الصحراء", "كان البدوي", "تخيل", "على الأرجح", "ربما", "لعلهم"):
            self.assertIn(
                f"UNVERIFIED-SPECULATION:{term}",
                speculation_flags(f"نص تجريبي فيه {term} كلام."),
            )

    def test_speculation_ignores_quran_and_quoted_witness(self):
        dev = (
            "ثم جاء في {وَاتَّقُوا اللَّهَ لَعَلَّهُمْ يَرْحَمُونَ} [الحجرات: 10] "
            "وفي {وَرُبَمَا يَوَدُّ الَّذِينَ كَفَرُوا} [الحجر: 2]، "
            "ومن كلامهم «ربما تأخر المطر» في هذا المقام."
        )
        self.assertEqual(speculation_flags(dev), [])
        self.assertIn("UNVERIFIED-SPECULATION:ربما", speculation_flags("ربما كان كذا"))

    def test_meta_pipeline_leak_detected(self):
        for phrase in (
            "في السطر الأول",
            "أصل واحد مستنتَج من السطر الأول",
            "في الحزمة",
            "في الحمولة",
            "في الأرشيف",
            "وفق المنهجية",
            "المصفوفة السبعة",
            "في قاعدة البيانات",
        ):
            self.assertTrue(
                meta_pipeline_leaks(f"نص تجريبي فيه {phrase} كلام."), msg=phrase
            )
        self.assertEqual(meta_pipeline_leaks("نص عربي موجه للقارئ فقط."), [])

    def test_meta_pipeline_leak_gate_end_to_end(self):
        dev_one = (
            "هذه مادة لا تنقاس على قياس مطرد، وصورتها في السطر الأول حدث صوتي "
            "يدل على التضجر، ثم استقرت في الاستعمال على الاستقذار."
        )
        dev_one = with_bullet("أفف", dev_one)
        payload = make_payload("أفف", {"origin_count": 0, "development": dev_one})
        flags, _ = gate_payload(payload, "أفف")
        self.assertTrue(
            any(f == "META-PIPELINE-LEAK:development:السطر الأول" for f in flags),
            msg=flags,
        )
        dev_two = (
            "هذه مادة لا تنقاس على قياس مطرد، وأصل واحد مستنتَج من السطر الأول "
            "يدل على التضجر والاستقذار في الاستعمال العربي."
        )
        dev_two = with_bullet("أفف", dev_two)
        payload2 = make_payload("أفف", {"origin_count": 0, "development": dev_two})
        flags2, _ = gate_payload(payload2, "أفف")
        self.assertTrue(
            any(f == "META-PIPELINE-LEAK:development:مستنتج" for f in flags2),
            msg=flags2,
        )
        self.assertTrue(
            any(f == "META-PIPELINE-LEAK:development:السطر الأول" for f in flags2),
            msg=flags2,
        )

    def test_development_style_warnings(self):
        many = (
            "أصل الكلمة يعود إلى الحبل والوصلة [الحج: 15] [الكهف: 85] "
            "[ص: 10] [غافر: 36]."
        )
        self.assertIn(
            "TOO-MANY-AYAHS-IN-DEVELOPMENT", development_style_warnings(many)
        )
        dry = "المعنى نسبة وضعية أصلها الميل والعدول عن الطريق."
        self.assertIn("DRY-PATTERN-TEMPLATE", development_style_warnings(dry))
        bare = (
            "نص {آية أولى} [البقرة: 83]، و{آية ثانية} [النساء: 154]، "
            "و{آية ثالثة} [الأحزاب: 7]."
        )
        self.assertIn("BARE-AYAH-LISTING", development_style_warnings(bare))
        explained = (
            "نص {آية أولى} [البقرة: 83] وهذا الموضع يبين جزاء الذنوب على العباد، "
            "و{آية ثانية} [النساء: 154] وفيه بيان شدة الأخذ للقرى الظالمة."
        )
        self.assertNotIn("BARE-AYAH-LISTING", development_style_warnings(explained))
        self.assertEqual(development_style_warnings("المعنى كلام عربي طبيعي."), [])

    def test_definition_echo_warning(self):
        flags, warnings = [], []
        definition = (
            "الرحمة رقة في القلب تقتضي الإحسان إلى المرحوم، وتكون في الخالق "
            "إنعاما وإفضالا وفي المخلوقين رقة وتعطفا."
        )
        development = (
            "أصل واحد عند ابن فارس هو الرقة والعطف. "
            + definition
            + " ثم اتسع في التنزيل."
        )
        _development_checks(definition, development, flags, warnings)
        self.assertIn("DEFINITION-ECHO", warnings)


class DevelopmentFormatTests(unittest.TestCase):
    def test_accepts_prose_plus_one_to_three_bullets(self):
        payload = make_payload("سبب")
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)

    def test_rejects_no_bullets(self):
        payload = make_payload("سبب", {"development": BASELINE_DEV})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("NO-AYAH-BULLETS", flags)

    def test_rejects_bullets_in_definition(self):
        definition = BASELINE_DEF + "\n" + default_bullet("سبب")
        payload = make_payload("سبب", {"definition": definition})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("BULLET-LIST-definition", flags)

    def test_rejects_bullet_before_prose(self):
        bullet = default_bullet("سبب")
        dev = bullet + "\n\n" + BASELINE_DEV
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("NO-DEVELOPMENT-PROSE", flags)
        self.assertIn("BULLET-NOT-AT-END", flags)

    def test_rejects_bullet_without_ayah(self):
        dev = with_bullet(
            "سبب",
            BASELINE_DEV,
            "- بند بلا آية — شرح طويل بما يكفي للاختبار هنا فقط.",
        )
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("AYAH-BULLET-FORMAT", flags)

    def test_rejects_more_than_three_bullets(self):
        bullet = default_bullet("سبب")
        dev = BASELINE_DEV + "\n\n" + "\n".join([bullet] * 4)
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("TOO-MANY-AYAHS", flags)

    def test_rejects_short_gloss(self):
        bullet = default_bullet("سبب").split(" — ")[0] + " — شرح قصير"
        dev = with_bullet("سبب", BASELINE_DEV, bullet)
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("AYAH-GLOSS-TOO-SHORT", flags)

    def test_rejects_uthmani_symbols_and_allows_wasla_and_dagger_alef(self):
        bad_bullet = (
            "- **{۞ ٱلسَّمَاوَاتِ ۖ}** [البقرة: 26] — "
            "بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        )
        dev = with_bullet("سبب", BASELINE_DEV, bad_bullet)
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertTrue(
            any(f.startswith("UTHMANI-SYMBOLS-IN-DEVELOPMENT") for f in flags),
            msg=flags,
        )
        self.assertEqual(uthmani_symbols_in("ٱلرَّحْمَٰنِ"), [])
        self.assertEqual(uthmani_symbols_in("الرَّحْمَٰنِ"), [])
        self.assertTrue(uthmani_symbols_in("۞"))
        self.assertTrue(uthmani_symbols_in("ۖ"))

    def test_accepts_uthmani_quote_3_to_8_words(self):
        con = ro_connect()
        try:
            txt = con.execute(
                "SELECT text_uthmani FROM ayat WHERE surah=22 AND ayah=15"
            ).fetchone()["text_uthmani"]
        finally:
            con.close()
        toks = strip_uthmani_marks(txt).split()
        quote = " ".join(toks[:3])
        bullet = (
            f"- **{{{quote}}}** [الحج: 15] — "
            "بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        )
        dev = with_bullet("سبب", BASELINE_DEV, bullet)
        payload = make_payload("سبب", {"development": dev})
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertNotIn("AYAH-TEXT-MISMATCH", flags)

    def test_rejects_ayah_mismatch(self):
        con = ro_connect()
        try:
            txt = con.execute(
                "SELECT text_uthmani FROM ayat WHERE surah=22 AND ayah=15"
            ).fetchone()["text_uthmani"]
        finally:
            con.close()
        toks = strip_uthmani_marks(txt).split()
        bad_quote = toks[0] + " " + toks[1] + " زيد"
        bullet = (
            f"- **{{{bad_quote}}}** [الحج: 15] — "
            "بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        )
        dev = with_bullet("سبب", BASELINE_DEV, bullet)
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("AYAH-TEXT-MISMATCH", flags)

    def test_rejects_quote_too_long_and_warns_over_8(self):
        con = ro_connect()
        try:
            txt = con.execute(
                "SELECT text_uthmani FROM ayat WHERE surah=24 AND ayah=35"
            ).fetchone()["text_uthmani"]
        finally:
            con.close()
        toks = strip_uthmani_marks(txt).split()
        q9 = " ".join(toks[:9])
        bullet9 = f"- **{{{q9}}}** [النور: 35] — بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        dev9 = with_bullet("سبب", BASELINE_DEV, bullet9)
        # جذر سبب لا يملك النور:35 ضمن مواضعه، لذا نختبر الدالة المنفصلة للتنسيق
        flags, warnings = [], []
        from gate_sense import development_format_checks
        development_format_checks(dev9, flags, warnings, ayah_lookup=lambda c: txt)
        self.assertIn("AYAH-QUOTE-OVER-8-WORDS", warnings)
        self.assertNotIn("AYAH-QUOTE-TOO-LONG", flags)
        q11 = " ".join(toks[:11])
        bullet11 = f"- **{{{q11}}}** [النور: 35] — بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
        dev11 = with_bullet("سبب", BASELINE_DEV, bullet11)
        flags2, warnings2 = [], []
        development_format_checks(dev11, flags2, warnings2, ayah_lookup=lambda c: txt)
        self.assertIn("AYAH-QUOTE-TOO-LONG", flags2)

    def test_rejects_broken_ayah_slice_endings(self):
        for ending in ("إلا", "كما", "بكل", "هم"):
            found = find_quote_ending(ending)
            self.assertIsNotNone(found, msg=ending)
            name, num, quote = found
            bullet = (
                f"- **{{{quote}}}** [{name}: {num}] — "
                "بيان وظيفي دقيق يوضح دلالة الآية في هذا السياق."
            )
            dev = with_bullet("سبب", BASELINE_DEV, bullet)
            payload = make_payload("سبب", {"development": dev})
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("BROKEN-AYAH-SLICE", flags, msg=(ending, flags))

    def test_warns_ayah_echo_gloss(self):
        con = ro_connect()
        try:
            ayah_txt = con.execute(
                "SELECT text_uthmani FROM ayat WHERE surah=31 AND ayah=34"
            ).fetchone()["text_uthmani"]
        finally:
            con.close()
        clean_ayah = strip_uthmani_marks(ayah_txt)
        # مقطع حقيقي من الآية يحتوي «يعلم ما في الأرحام»
        start = clean_ayah.find("وَيَعْلَمُ مَا فِى ٱلْأَرْحَامِ")
        self.assertGreaterEqual(start, 0)
        quote = "وَيَعْلَمُ مَا فِى ٱلْأَرْحَامِ"
        echo = (
            f"- **{{{quote}}}** [لقمان: 34] — "
            "أي يعلم ما في الأرحام"
        )
        dev = with_bullet("رحم", BASELINE_DEV, echo)
        payload = make_payload("رحم", {"development": dev})
        flags, warnings = gate_payload(payload, "رحم")
        self.assertIn("AYAH-ECHO-GLOSS", warnings)
        self.assertEqual(blocking(flags), [], msg=flags)


class GateOriginTests(unittest.TestCase):
    def _find_non_analogical_root(self):
        con = ro_connect()
        try:
            for row in con.execute(
                "SELECT r.root, s.hissi FROM root_ai_summary s JOIN roots r ON r.id=s.root_id"
            ):
                if origin_info(row["hissi"])["basis"] == "non_analogical":
                    return row["root"]
        finally:
            con.close()
        return None

    def test_non_analogical_accepts_zero_and_null_origin_count(self):
        root = self._find_non_analogical_root()
        self.assertIsNotNone(root, "لا يوجد جذر non_analogical في القاعدة")
        for count in (0, None):
            payload = make_payload(root, {"origin_count": count})
            flags, warnings = gate_payload(payload, root)
            self.assertEqual(blocking(flags), [], msg=f"count={count} flags={flags}")
            self.assertIn("origin_basis", payload["senses"][0])
            self.assertEqual(payload["senses"][0]["origin_basis"], "non_analogical")

    def test_non_analogical_rejects_positive_origin_count(self):
        root = self._find_non_analogical_root()
        self.assertIsNotNone(root)
        payload = make_payload(root, {"origin_count": 2})
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any("NONANALOGICAL-COUNT-MUST-BE-ZERO-OR-NULL" in f for f in flags),
            msg=flags,
        )

    def test_origin_no_null_allowed_with_declaration(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "origin_no": None,
                "origin_label": None,
                "development": with_bullet(
                    "سبب",
                    "أصل الكلمة متعدد عند ابن فارس؛ وهذا الوجه لا ينساق إلى أصل واحد "
                    "بعينه، بل هو وجه مستقل جاء في الاستعمال القرآني على معناه.",
                ),
            },
        )
        flags, warnings = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)

    def test_origin_attribution_mismatch_flagged(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "origin_no": 1,
                "origin_label": "الحبل والوصلة",
                "development": with_bullet(
                    "سبب",
                    "أصل الكلمة متعدد؛ وهذه الدلالة من الأصل الثاني عند ابن فارس، "
                    "وجاءت في الآية على المعنى المذكور من الحبل والوصلة.",
                ),
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any("ORIGIN-ATTRIBUTION-MISMATCH" in f for f in flags), msg=flags
        )

    def test_gate_rejects_definitional_example_and_speculation_end_to_end(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "old_example": (
                    "قولُ أبي عبيدة في وصفه: «هو كل حبل حدرته من فوق» — وصف الحبل."
                ),
                "development": with_bullet(
                    "سبب",
                    "أصل الكلمة يعود إلى الحبل والوصلة عند ابن فارس، وربما تخيل "
                    "البدوي هذا المشهد في البادية، ثم جاء الاستعمال في الآية.",
                ),
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any(f == "EXAMPLE-LEXICOGRAPHER-PREFACE:في وصفه" for f in flags), msg=flags
        )
        self.assertTrue(
            any(f.startswith("EXAMPLE-DEFINITIONAL-QUOTE:هو كل") for f in flags),
            msg=flags,
        )
        self.assertTrue(
            any(f == "UNVERIFIED-SPECULATION:ربما" for f in flags), msg=flags
        )
        self.assertTrue(
            any(f == "UNVERIFIED-SPECULATION:في البادية" for f in flags), msg=flags
        )

    def test_gate_warns_definition_echo(self):
        root = "سبب"
        definition = (
            "الحبل الممدود هو الحبل القوي الطويل الذي يمد ويصعد به، ولا يسمى الحبل "
            "سببا حتى يتوصل به في صعود أو نزول."
        )
        payload = make_payload(
            root,
            {
                "definition": definition,
                "development": with_bullet(
                    "سبب",
                    "أصل الكلمة يرجع إلى الحبل والوصلة. " + definition
                    + " وقد جاء ذلك في الآية.",
                ),
            },
        )
        flags, warnings = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertIn("DEFINITION-ECHO", warnings)

    def test_hissi_ref_allowed_in_first_450_for_root_without_maqayis(self):
        root = "أفف"
        dev = with_bullet(
            root,
            "هذه مادة لا تنقاس على قياس مطرد؛ وقد بيّن أصلُ المادة حدثها الصوتي "
            "ومداره في النطق، كما نصّ عليه [اللسان] في مادته؛ ثم استقرّت في "
            "الاستعمال على التضجر والاستقذار، وجاءت في التنزيل في مقام الأدب مع الوالدين.",
        )
        payload = make_payload(
            root,
            {
                "origin_count": 0,
                "development": dev,
            },
        )
        flags, warnings = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)

    def test_hissi_ref_rejected_outside_first_movement(self):
        root = "أفف"
        prefix = "هذه مادة لا تنقاس على قياس مطرد، وصوّر أصلُها حدثاً صوتياً ومداره في النطق عند الاستقذار والضجر. "
        filler = "وقد جرى بيان ذلك في كلام العرب على وجه التفصيل والتمثيل والشرح والإيضاح والمقارنة بين المواضع المتعددة. " * 4
        dev = with_bullet(
            root, prefix + filler + "ثم نذكر [اللسان] في هذا الموضع المتأخر."
        )
        self.assertGreater(dev.index("[اللسان]"), 450)
        payload = make_payload(
            root,
            {
                "origin_count": 0,
                "development": dev,
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any("HISSI-REF-OUTSIDE-FIRST-MOVEMENT:اللسان" in f for f in flags),
            msg=flags,
        )

    def test_maqayis_window_extended_to_450(self):
        root = "سبب"
        prefix = (
            "أصل الكلمة يعود إلى الحبل والوصلة عند ابن فارس، وقد جاءت في التنزيل "
            "على وجوه من الحقيقة والمجاز."
        )
        pad = "ومن تمام البيان اللغوي التفصيلات المتصلة بأصل الباب ومداره في العربية. "
        dev_ok = with_bullet(root, prefix + pad * 3 + "[المقاييس]")
        self.assertGreater(dev_ok.index("[المقاييس]"), 250)
        self.assertLessEqual(dev_ok.index("[المقاييس]"), 450)
        payload = make_payload(root, {"development": dev_ok})
        flags, _ = gate_payload(payload, root)
        self.assertFalse(any("MAQAYIS-NOT-IN-OPENING" in f for f in flags), msg=flags)
        dev_bad = with_bullet(root, prefix + pad * 12 + "[المقاييس]")
        self.assertGreater(dev_bad.index("[المقاييس]"), 450)
        payload2 = make_payload(root, {"development": dev_bad})
        flags2, _ = gate_payload(payload2, root)
        self.assertTrue(
            any("MAQAYIS-NOT-IN-OPENING" in f for f in flags2), msg=flags2
        )

    def test_normalize_ar_used_for_origin_basis(self):
        self.assertEqual(normalize_ar("الأَصْلَانِ"), "الاصلان")


if __name__ == "__main__":
    unittest.main(verbosity=2)
