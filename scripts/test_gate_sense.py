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
    _definition_echo,
    _development_checks,
    _is_ayah_citation,
    _is_bullet_ayah_gap,
    _is_warning,
    detached_waw_flags,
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
    parse_ayah_ref,
    resolve_root,
    ro_connect,
    root_occurrences,
)

BASELINE_DEF = (
    "هذا تعريف سياقي تجريبي طويل بما يكفي لاجتياز حد الطول الأدنى في البوابة "
    "من غير أن يحتوي على أي أقواس مراجع أو عبارات ممنوعة."
)
BASELINE_DEV = (
    "أصلان متباينان: **الحبل والوصلة**، والقطع؛ وهذا المعنى من الأصل الأول: "
    "الحبل والوصلة الذي تجتمع عليه الفروع، ثم جاء استعمالها في الآية على المعنى المذكور."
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
        return f"- **{{{snippet}}}** [{row['name_ar']}: {row['ayah']}]"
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
    return prose + (("\n\n" + bullet) if bullet else "")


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

    def test_rejects_hadith_athar_and_tafsir_isnad_forms(self):
        cases = (
            "وفي الحديث: «الباغُونَ البُرَآءَ العَنَتَ» — أي طالبو الأبرياء الضرر [اللسان].",
            "حديث: «من أراد أن يقرأ القرآن غضاً فليقرأه» — أي على ترتيل [معجم لين].",
            "عن النبي: «من قال في الجمعة صه فقد لغا» — أي تكلم [المحكم].",
            "قال رسول الله صلى الله عليه وسلم: «الكلمة الطيبة صدقة» — قول.",
            "في الأثر: «خير الأمور أوسطها» — قول مأثور.",
            "عن ابن عباس: «اللغو ما لا خير فيه» — قول.",
            "قال مجاهد: «لغو اليمين» — قول.",
        )
        for old_example in cases:
            flags = quote_policy_flags(old_example, warnings=[])
            self.assertIn("EXAMPLE-HADITH-DISALLOWED", flags, msg=old_example)
            self.assertIn("EXAMPLE-HADITH-DISALLOWED", blocking(flags), msg=old_example)

    def test_accepts_poetry_with_hadith_word_meaning_speech(self):
        old_example = (
            "قول الشاعر: «حديثُ الركبِ يطوي الأرضَ طيّاً * وتحدوها المطيُّ بلا زمام» "
            "— أي خبر القوم في سيرهم."
        )
        flags = quote_policy_flags(old_example, warnings=[])
        self.assertNotIn("EXAMPLE-HADITH-DISALLOWED", flags, msg=old_example)


class DevelopmentPolicyTests(unittest.TestCase):
    def test_speculation_phrases_are_flagged(self):
        for term in (
            "في البادية",
            "في الصحراء",
            "كان البدوي",
            "تخيل",
            "على الأرجح",
            "ربما",
            "لعلهم",
        ):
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
        self.assertIn("TOO-MANY-AYAHS-IN-DEVELOPMENT", development_style_warnings(many))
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
        bullets = (
            "نص تمهيدي.\n\n"
            "- **{آية أولى}** [البقرة: 83]\n"
            "- **{آية ثانية}** [النساء: 154]"
        )
        self.assertNotIn("BARE-AYAH-LISTING", development_style_warnings(bullets))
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

    def test_cliche_closing_recap_warning(self):
        for ending in (
            " وقد استقر المعنى في هذا السياق على ذلك.",
            " وقد استقرّ اللفظ في هذا السياق على ذلك.",
            " ثم استقر في سياق الهمّ بالأمر والتشاور فيه.",
            " وبذلك يجتمع في هذا المعنى أصل الدفع والقيادة وفاعله ومصدره ومصيره.",
        ):
            payload = make_payload("سبب", {"development": BASELINE_DEV + ending})
            flags, warnings = gate_payload(payload, "سبب")
            self.assertIn("CLICHE-CLOSING-RECAP", warnings)
        for ending in (
            " وقد استقر المعنى في هذا السياق على ذلك.",
            " وقد استقرّ اللفظ في هذا السياق على ذلك.",
        ):
            payload = make_payload("سبب", {"development": BASELINE_DEV + ending})
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("EMPTY-TANZIL-CLOSER", blocking(flags))

    def test_empty_tanzil_closer_rejected(self):
        for ending in (
            " وقد جرى اللفظ في التنزيل على هذا المعنى.",
            " وعليه يجري الاستعمال في الآية.",
            " وعلى هذا الوجه تجري في التنزيل.",
            " ثم جرى الفعل في الآية على هذا الأصل.",
        ):
            payload = make_payload("سبب", {"development": BASELINE_DEV + ending})
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("EMPTY-TANZIL-CLOSER", blocking(flags), msg=ending)

    def test_examples_disallowed_in_development(self):
        for extra in (
            " ومن أمثاله «أمرٌ ما أتى بك».",
            " ومن أمثالهم في ذلك كلام.",
            " ومن شواهده في الباب.",
            " قول الشاعر في هذا المعنى.",
            " كما في «هذا كلام عربي طويل جدا».",
        ):
            payload = make_payload("سبب", {"development": BASELINE_DEV + extra})
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("EXAMPLE-IN-DEVELOPMENT", blocking(flags), msg=extra)

    def test_short_morphological_quote_allowed_in_development(self):
        payload = make_payload(
            "سبب",
            {"development": BASELINE_DEV + " ومنه «تَقَوَّلَ عليه» في الاستعمال."},
        )
        flags, _ = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertNotIn("EXAMPLE-IN-DEVELOPMENT", flags)

    def test_scholar_dump_warning_in_development(self):
        dev = (
            BASELINE_DEV + " قال ابن سيده كذا، وذكر الأزهري كذا، وروى ابن الأعرابي كذا."
        )
        payload = make_payload("سبب", {"development": dev})
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertIn("SCHOLAR-DUMP-IN-DEV", warnings)

    def test_ayah_purpose_overreach_rejected_in_definition_and_development(self):
        for overrides in (
            {"definition": BASELINE_DEF + " في مساق التعجيز."},
            {"development": BASELINE_DEV + " للتهديد."},
            {"development": BASELINE_DEV + " والمراد من الآية كذا."},
            {"definition": BASELINE_DEF + " وهذا يرجح إرادة المعنى."},
            {"development": BASELINE_DEV + " ويرجح معنى آخر."},
            {"definition": BASELINE_DEF + " والمعنيان صالحان في موضعه."},
            {"development": BASELINE_DEV + " مع حمله على المعنيين."},
            {"definition": BASELINE_DEF + " وهذا الأرجح في الآية."},
            {"development": BASELINE_DEV + " والمراد به في الآية كذا."},
        ):
            payload = make_payload("سبب", overrides)
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("AYAH-PURPOSE-OVERREACH", flags, msg=overrides)
            self.assertIn("AYAH-PURPOSE-OVERREACH", blocking(flags), msg=overrides)

    def test_ayah_purpose_overreach_ignores_quoted_witness(self):
        payload = make_payload(
            "سبب",
            {"definition": BASELINE_DEF + " ومن كلامهم «في مساق التعجيز»."},
        )
        flags, _ = gate_payload(payload, "سبب")
        self.assertNotIn("AYAH-PURPOSE-OVERREACH", flags, msg=flags)

    def test_detached_waw_rejected(self):
        for overrides in (
            {"definition": BASELINE_DEF + " ومنه **الحبل** و **الوصل**."},
            {"development": BASELINE_DEV + " ومنه **الحبل** و **الوصل**."},
            {"development": BASELINE_DEV + " و **الوصل** هنا."},
        ):
            payload = make_payload("سبب", overrides)
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("DETACHED-WAW", flags, msg=overrides)
            self.assertIn("DETACHED-WAW", blocking(flags), msg=overrides)
        for overrides in (
            {"definition": BASELINE_DEF + " ومنه **سِبَاعٌ**، **وَأَسْبُعٌ**."},
            {"definition": BASELINE_DEF + " ومنه **السَّبْعُ وَالسَّبْعَةُ**."},
        ):
            payload = make_payload("سبب", overrides)
            flags, _ = gate_payload(payload, "سبب")
            self.assertNotIn("DETACHED-WAW", flags, msg=overrides)
        self.assertTrue(
            detached_waw_flags("قول الشاعر: «شاهد شعري طويل هنا» — أي كذا و كذا.")
        )
        self.assertFalse(
            detached_waw_flags("قول الشاعر: «وشاهد شعري طويل هنا» — أي كذا.")
        )

    def test_origin_not_bolded_rejected_after_first_220(self):
        filler = (
            "ومن تمام البيان اللغوي التفصيلات المتصلة بأصل الباب ومداره في العربية. "
            * 4
        )
        dev = (
            "أصل المادة متعدد الوجوه ولهذا المعنى صلة بأصلها القديم. "
            + filler
            + "**الحبل والوصلة** ثم يجري المعنى في الاستعمال."
        )
        self.assertGreater(dev.index("**"), 220)
        payload = make_payload(
            "سبب",
            {
                "origin_no": 1,
                "origin_label": "الحبل والوصلة",
                "development": dev,
            },
        )
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("ORIGIN-NOT-BOLDED", flags)
        self.assertIn("ORIGIN-NOT-BOLDED", blocking(flags))
        good = make_payload(
            "سبب",
            {
                "origin_no": 1,
                "origin_label": "الحبل والوصلة",
                "development": "للمادة أصلان: **الحبل والوصلة**، والقطع؛ وهذا المعنى من الأصل الأول.",
            },
        )
        flags2, _ = gate_payload(good, "سبب")
        self.assertNotIn("ORIGIN-NOT-BOLDED", flags2)

    def test_inconsistent_origin_opening_warns(self):
        root = "سبب"
        base = make_payload(root)
        occ = base["senses"][0]["occurrences"]
        devs = [
            "أصلان متباينان: **الحبل والوصلة**، والقطع؛ وهذا المعنى من الأصل الأول، وهو الذي يجمع الحبل والوصل ويستعمل في باب التوسل.",
            "أصلان متباينان: **الوصل والاعتصام**، والقطع؛ وهذا المعنى من الأصل الأول، وهو الذي يجمع الحبل والوصل ويستعمل في باب التوسل.",
        ]
        senses = []
        for i, dev in enumerate(devs):
            senses.append(
                {
                    **base["senses"][0],
                    "sense_no": i + 1,
                    "origin_no": 1,
                    "origin_label": "الحبل والوصلة",
                    "development": dev,
                    "occurrences": occ[i::2],
                }
            )
        flags, warnings = gate_payload({**base, "senses": senses}, root)
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertIn("INCONSISTENT-ORIGIN-OPENING", warnings)

    def test_definition_echo_comma_colon_and_six_gram(self):
        self.assertTrue(
            _definition_echo(
                "هذا تعريف تجريبي يشتمل على شطر أول، وشطر ثان مطابق داخل التطور تماما هنا.",
                "أصل واحد ثم وشطر ثان مطابق داخل التطور تماما هنا في الكلام.",
            )
        )
        self.assertTrue(
            _definition_echo(
                "هذا تعريف تجريبي: وفيه عبارة مطولة تظهر بعد النقطتين في التطور.",
                "أصل واحد ثم وفيه عبارة مطولة تظهر بعد النقطتين في التطور.",
            )
        )
        self.assertTrue(
            _definition_echo(
                "كلمة، تدل، على، الشيء، المأخوذ، من مكانه، بسرعة.",
                "أصل واحد ثم كلمة تدل على الشيء المأخوذ من مكانه بسرعة في الكلام.",
            )
        )
        self.assertFalse(
            _definition_echo(
                "الرحمة رقة في القلب تقتضي الإحسان إلى المرحوم، وتكون في الخالق إنعاما.",
                "أصل واحد هو الرقة والعطف ثم اتسع في الاستعمال العربي.",
            )
        )

    def test_excessive_tashkeel_warning(self):
        heavy_def = "**الْكَلِمَةُ** " + "كَتَبَ " * 25
        payload = make_payload("سبب", {"definition": heavy_def})
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertIn("EXCESSIVE-TASHKEEL", warnings)
        heavy_dev = BASELINE_DEV + " " + "كَتَبَ " * 25
        payload2 = make_payload("سبب", {"development": heavy_dev})
        flags2, warnings2 = gate_payload(payload2, "سبب")
        self.assertEqual(blocking(flags2), [], msg=flags2)
        self.assertIn("EXCESSIVE-TASHKEEL", warnings2)

    def test_attached_bold_prefix_warning(self):
        for overrides in (
            {"definition": BASELINE_DEF + " و**الأصلُ** هنا."},
            {"development": BASELINE_DEV + " ب**الحبلِ** يُتوصَّل."},
        ):
            payload = make_payload("سبب", overrides)
            flags, warnings = gate_payload(payload, "سبب")
            self.assertEqual(blocking(flags), [], msg=flags)
            self.assertIn("ATTACHED-BOLD-PREFIX", warnings, msg=overrides)
        for overrides in (
            {"development": BASELINE_DEV + "، **والقَطْعُ** هنا."},
            {"definition": BASELINE_DEF + " ومنه «**تَخَوَّفَ**»."},
        ):
            payload = make_payload("سبب", overrides)
            flags, warnings = gate_payload(payload, "سبب")
            self.assertEqual(blocking(flags), [], msg=flags)
            self.assertNotIn("ATTACHED-BOLD-PREFIX", warnings, msg=overrides)

    def test_homograph_pair_unvocalized_warning(self):
        for text, expected in (
            (" ومنه **العقر والعقر** في الباب.", True),
            (" ومنه **العُقْرُ والعَقْرُ** في الباب.", False),
        ):
            payload = make_payload("سبب", {"definition": BASELINE_DEF + text})
            flags, warnings = gate_payload(payload, "سبب")
            self.assertEqual(blocking(flags), [], msg=(text, flags))
            self.assertEqual(
                "HOMOGRAPH-PAIR-UNVOCALIZED" in warnings, expected, msg=(text, warnings)
            )

    def test_homograph_pair_in_development(self):
        payload = make_payload(
            "سبب", {"development": BASELINE_DEV + " ومنه القَرْءُ والقُرْءُ."}
        )
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertNotIn("HOMOGRAPH-PAIR-UNVOCALIZED", warnings)
        payload2 = make_payload(
            "سبب", {"development": BASELINE_DEV + " ومنه القرء والقرء."}
        )
        flags2, warnings2 = gate_payload(payload2, "سبب")
        self.assertEqual(blocking(flags2), [], msg=flags2)
        self.assertIn("HOMOGRAPH-PAIR-UNVOCALIZED", warnings2)


class DevelopmentFormatTests(unittest.TestCase):
    def test_accepts_pure_prose(self):
        payload = make_payload("سبب")
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)

    def test_rejects_bullets_in_definition(self):
        definition = BASELINE_DEF + "\n" + default_bullet("سبب")
        payload = make_payload("سبب", {"definition": definition})
        flags, _ = gate_payload(payload, "سبب")
        self.assertIn("BULLET-LIST-definition", flags)

    def test_rejects_bullets_in_development(self):
        bullet = default_bullet("سبب")
        for dev in (
            BASELINE_DEV + "\n\n" + bullet,
            bullet + "\n\n" + BASELINE_DEV,
        ):
            payload = make_payload("سبب", {"development": dev})
            flags, _ = gate_payload(payload, "سبب")
            self.assertIn("BULLET-LIST-development", flags)
            self.assertIn("BULLET-LIST-development", blocking(flags))

    def test_inline_ayah_ref_in_same_sense_accepted(self):
        dev = BASELINE_DEV + " وفي قوله تعالى [التحرير والتنوير: الحج: 15] بيان."
        payload = make_payload("سبب", {"development": dev})
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertNotIn("AYAH-NOT-IN-SENSE:التحرير والتنوير: الحج: 15", flags)

    def test_inline_ayah_ref_outside_sense_rejected(self):
        dev = BASELINE_DEV + " وفي قوله تعالى [التحرير والتنوير: النور: 35] بيان."
        payload = make_payload("سبب", {"development": dev})
        flags, _ = gate_payload(payload, "سبب")
        self.assertTrue(any("AYAH-NOT-IN-SENSE:" in f for f in flags), msg=flags)

    def test_bare_ayah_ref_disallowed(self):
        payload = make_payload(
            "ضرب", {"development": BASELINE_DEV + " ومن شواهده [الأعراف: 54]."}
        )
        flags, _ = gate_payload(payload, "ضرب")
        self.assertIn("BARE-AYAH-REF-DISALLOWED", blocking(flags))
        payload2 = make_payload(
            "ضرب",
            {"development": BASELINE_DEV + " وفيه [التحرير والتنوير: البقرة: 26]."},
        )
        flags2, _ = gate_payload(payload2, "ضرب")
        self.assertNotIn("BARE-AYAH-REF-DISALLOWED", flags2, msg=flags2)
        self.assertEqual(blocking(flags2), [], msg=flags2)

    def test_accepts_poetry_with_bold_word_and_single_star_split(self):
        payload = make_payload(
            "سبب",
            {
                "old_example": (
                    "قول زهير: «ومن هاب **أَسْبَابَ** المنية يلقها * "
                    "ولو رام **أَسْبَابَ** السماء بسُلَّم» — أي أسباب الموت "
                    "وأسباب السماء [اللسان]"
                ),
                "example_refs": ["اللسان"],
            },
        )
        flags, warnings = gate_payload(payload, "سبب")
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertNotIn("EXAMPLE-NOT-IN-ARCHIVE", flags)
        self.assertNotIn("EXAMPLE-QUOTE-TOO-SHORT", flags)
        self.assertNotIn("NEEDS-EXAMPLE-REVIEW", warnings)

    def test_rejects_uthmani_symbols_and_allows_wasla_and_dagger_alef(self):
        dev = BASELINE_DEV + " ۞"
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
        tail = (
            "أصل الكلمة متعدد الوجوه ولهذا الوجه مسار طويل من الاستعمال العربي "
            + (
                "ومن تمام البيان اللغوي التفصيلات المتصلة بأصل الباب ومداره في العربية. "
                * 5
            )
            + "وهذا الوجه معرّب."
        )
        payload2 = make_payload(
            root,
            {"origin_no": None, "origin_label": None, "development": tail},
        )
        flags2, _ = gate_payload(payload2, root)
        self.assertIn("sense[1]:ORIGIN-NO-DECLARATION-MISSING", blocking(flags2))
        jamid = make_payload(
            root,
            {
                "origin_no": None,
                "origin_label": None,
                "development": (
                    "أصل المادة اسم جامد لا فعل قبله في العربية، ثم جرى في الاستعمال "
                    "العربي على وجهه المذكور في المعاجم."
                ),
            },
        )
        flags3, _ = gate_payload(jamid, root)
        self.assertNotIn("sense[1]:ORIGIN-NO-DECLARATION-MISSING", flags3)

    def test_exceptions_only_payload_accepted_when_full_coverage(self):
        root = "أفف"
        base = make_payload(root)
        occ = base["senses"][0]["occurrences"]
        exceptions = [
            {
                "word_ayah_id": o["word_ayah_id"],
                "reason": "other",
                "note": "استثناء تجريبي موثق",
            }
            for o in occ
        ]
        payload = {**base, "senses": [], "exceptions": exceptions}
        flags, _ = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)

        partial = {**payload, "exceptions": exceptions[:-1]}
        flags2, _ = gate_payload(partial, root)
        self.assertIn("SENSES-EMPTY", blocking(flags2))

    def test_origin_contrast_with_negation_not_mismatch(self):
        root = "سبب"
        dev = (
            "أصلان متباينان: **الحبل والوصلة**، والقطع؛ وهذا المعنى من الأصل الثاني، "
            "لا من الأصل الأول: القطع الذي يقطع الوصلة، ثم جاء استعماله في الآية على "
            "المعنى المذكور."
        )
        self.assertGreaterEqual(len(dev), 100)
        payload = make_payload(
            root,
            {
                "origin_no": 2,
                "origin_label": "القطع",
                "development": dev,
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)

    def test_old_example_without_refs_rejected(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "old_example": (
                    "قول زهير: «ومن هاب أسباب المنية يلقها * ولو رام أسباب السماء "
                    "بسُلَّم» — أي من خاف أسباب الموت نالته."
                ),
                "example_refs": [],
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertIn("EMPTY-EXAMPLE-REFS", blocking(flags))

    def test_sanitization_flags_in_texts_not_metadata_date(self):
        root = "سبب"
        clean = make_payload(root)
        self.assertEqual(clean["generated_at"], "2026-12-16")
        flags, _ = gate_payload(clean, root)
        self.assertNotIn("PAGENUM-IN-PROSE", blocking(flags))
        self.assertNotIn("BARE-CITATION", blocking(flags))
        for extra, expected in (
            (" ويُنظر 12:34 في الكلام.", "BARE-CITATION"),
            (" ويُنظر في الصفحة 1234 من الكتاب.", "PAGENUM-IN-PROSE"),
        ):
            payload = make_payload(root, {"definition": BASELINE_DEF + extra})
            flags, _ = gate_payload(payload, root)
            self.assertIn(expected, blocking(flags), msg=extra)

    def test_origin_attribution_mismatch_flagged(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "origin_no": 1,
                "origin_label": "الحبل والوصلة",
                "development": with_bullet(
                    "سبب",
                    "أصل الكلمة متعدد؛ **الحبل والوصلة** وهذه الدلالة من الأصل الثاني "
                    "عند ابن فارس، وجاءت في الآية على المعنى المذكور من الحبل والوصلة.",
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
                    "أصل الكلمة يعود إلى **الحبل والوصلة** عند ابن فارس، وربما تخيل "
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

    def test_gate_rejects_hadith_example_end_to_end(self):
        root = "سبب"
        payload = make_payload(
            root,
            {
                "old_example": (
                    "وفي الحديث: «الباغُونَ البُرَآءَ العَنَتَ» — أي طالبو الأبرياء الضرر."
                ),
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertIn("EXAMPLE-HADITH-DISALLOWED", flags)
        self.assertIn("EXAMPLE-HADITH-DISALLOWED", blocking(flags))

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
                    "أصلان متباينان: **الحبل والوصلة**، والقطع؛ وهذا المعنى من الأصل الأول: "
                    + definition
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

    def test_hissi_ref_allowed_anywhere_in_development(self):
        root = "أفف"
        prefix = "هذه مادة لا تنقاس على قياس مطرد، وصوّر أصلُها حدثاً صوتياً ومداره في النطق عند الاستقذار والضجر. "
        filler = (
            "وقد جرى بيان ذلك في كلام العرب على وجه التفصيل والتمثيل والشرح والإيضاح والمقارنة بين المواضع المتعددة. "
            * 4
        )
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
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertFalse(any("HISSI-REF-OUTSIDE-FIRST-MOVEMENT" in f for f in flags))
        self.assertFalse(any("FABRICATED-ARCHIVE-REF" in f for f in flags))

    def test_maqayis_and_balagha_allowed_anywhere(self):
        root = "سبب"
        pad = "ومن تمام البيان اللغوي التفصيلات المتصلة بأصل الباب ومداره في العربية. "
        for source in ("المقاييس", "أساس البلاغة"):
            dev = BASELINE_DEV + pad * 10 + f"[{source}]"
            self.assertGreater(dev.index(f"[{source}]"), 450)
            payload = make_payload(root, {"development": dev})
            flags, _ = gate_payload(payload, root)
            self.assertEqual(blocking(flags), [], msg=(source, flags))
            self.assertFalse(any("MAQAYIS-NOT-IN-OPENING" in f for f in flags))
            self.assertFalse(
                any("HISSI-REF-OUTSIDE-FIRST-MOVEMENT" in f for f in flags)
            )

    def test_fabricated_archive_source_rejected_in_development(self):
        root = "أفف"
        dev = (
            "هذه مادة لا تنقاس على قياس مطرد، وقد جاءت في الاستعمال على وجهها المذكور "
            "من غير أن تُرد إلى أصل واحد، ونُقلت في [الفروق] في موضع متأخر من البيان."
        )
        payload = make_payload(root, {"origin_count": 0, "development": dev})
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any("FABRICATED-ARCHIVE-REF:الفروق" in f for f in flags), msg=flags
        )

    def test_rejects_typo_book_name_in_refs(self):
        root = "سبب"
        bad_def = BASELINE_DEF + " [الصحاج]"
        dev = (
            "للمادة عند ابن فارس أصلٌ واحدٌ: **الحبل والوصلة**، وهذا المعنى من الأصل "
            "الأول، وقد جاء في الاستعمال العربي على الوجه المذكور. [الصحاج]"
        )
        payload = make_payload(
            root,
            {
                "definition": bad_def,
                "definition_refs": ["الصحاج"],
                "old_example": (
                    "قول الشاعر: «حبلٌ واصلٌ بيننا * لا ينفصم» — أي عهد موصول. [الصحاج]"
                ),
                "example_refs": ["الصحاج"],
                "development": dev,
            },
        )
        flags, _ = gate_payload(payload, root)
        self.assertTrue(
            any("BAD-BOOK-NAME" in f and "الصحاج" in f for f in flags), msg=flags
        )
        self.assertTrue(
            any("BAD-DEVELOPMENT-REF" in f and "الصحاج" in f for f in flags),
            msg=flags,
        )

    def test_origin_grammar_case_warning_is_non_blocking(self):
        root = "سبب"
        cases = (
            "للمادة عند ابن فارس أصلٌ واحدٌ يدل على **خُرُوجُ** الشيء، ثم جرى في "
            "كلام العرب على المعنى المذكور في هذا الموضع من البيان.",
            "للمادة عند ابن فارس أصلٌ واحدٌ: **ضَمِّ** شيءٍ إلى شيءٍ، ثم جرى في "
            "كلام العرب على المعنى المذكور في هذا الموضع من البيان.",
        )
        for dev in cases:
            payload = make_payload(root, {"development": dev})
            flags, warnings = gate_payload(payload, root)
            self.assertIn("ORIGIN-GRAMMAR-CASE", warnings, msg=dev)
            self.assertNotIn("ORIGIN-GRAMMAR-CASE", blocking(flags), msg=dev)

    def test_maqayis_origin_quote_must_match_archive(self):
        good_dev = (
            "قال ابن فارس في أصل **الخروج**: «الخروج عن الطاعة» [المقاييس]، "
            "ثم فسقت الرطبة عن قشرها أي خرجت، فانتقل اللفظ إلى الخروج عن الأمر."
        )
        payload = make_payload("فسق", {"development": good_dev})
        flags, _ = gate_payload(payload, "فسق")
        self.assertNotIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", flags)

        bad_dev = good_dev.replace("الخروج عن الطاعة", "الخروج عن العبادة")
        payload = make_payload("فسق", {"development": bad_dev})
        flags, _ = gate_payload(payload, "فسق")
        self.assertIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", flags)
        self.assertIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", blocking(flags))

    def test_maqayis_quote_accepted_in_later_ibn_faris_sentence(self):
        filler = "ثم جرى اللفظ في كلام العرب على مجاوزة الأمر والعدول عنه. " * 10
        good_dev = (
            "للمادة عند ابن فارس أصل واحد: **الخروج** [المقاييس]. "
            + filler
            + "وقد غلب هذا التوظيف حتى صدّر ابن فارس المادة بقوله «الخروج عن الطاعة» [المقاييس]."
        )
        self.assertGreater(good_dev.index("«الخروج عن الطاعة»"), 450)
        payload = make_payload("فسق", {"development": good_dev})
        flags, _ = gate_payload(payload, "فسق")
        self.assertNotIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", flags)

        bad_dev = good_dev.replace("الخروج عن الطاعة", "الخروج عن العبادة")
        payload = make_payload("فسق", {"development": bad_dev})
        flags, _ = gate_payload(payload, "فسق")
        self.assertIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", flags)

    def test_short_morph_quote_after_citation_not_origin_quote(self):
        dev = (
            "للمادة عند ابن فارس أصل واحد: **الخروج** [المقاييس]. "
            "وهذا المعنى من الأصل، ثم جاءت صيغة **التخوف** «تَخَوَّنَ» بالنون من التنقص."
        )
        payload = make_payload("فسق", {"development": dev})
        flags, _ = gate_payload(payload, "فسق")
        self.assertNotIn("ORIGIN-QUOTE-NOT-IN-MAQAYIS", flags)

    def test_self_echo_in_dev_warns_on_repeated_phrase_not_clean_text(self):
        root = "فسق"
        dup_dev = (
            "للمادة عند ابن فارس أصل واحد: **الخروج** [المقاييس]، "
            "يقال فسقت الرطبة عن قشرها إذا خرجت. ثم قيل في الاستعمال مجازي "
            "أصله خروج الرطبة عن قشرها."
        )
        payload = make_payload(root, {"development": dup_dev})
        flags, warnings = gate_payload(payload, root)
        self.assertIn("SELF-ECHO-IN-DEV", warnings)
        self.assertNotIn("SELF-ECHO-IN-DEV", blocking(flags))

        clean_dev = (
            "للمادة عند ابن فارس أصل واحد: **الخروج** [المقاييس]، "
            "يقال فسقت الرطبة عن قشرها إذا خرجت، وفسقت الركاب عن قصد السبيل "
            "إذا حادت وجارت، ثم أُجري اللفظ على مجاوزة الأمر فقيل فسق عن أمر "
            "ربه أي خرج عنه."
        )
        payload = make_payload(root, {"development": clean_dev})
        flags, warnings = gate_payload(payload, root)
        self.assertNotIn("SELF-ECHO-IN-DEV", warnings)

    def test_unattributed_ancient_poet_rejected(self):
        old_example = (
            "قول شاعر قديم: «ائتِ غلاماً كالفَنِيقِ ناشئاً * أَبلَجَ **فِسِّيقًا** "
            "كذوباً خاطئاً» — أي غلاماً بالغاً في الفسق [العين]."
        )
        payload = make_payload(
            "فسق", {"old_example": old_example, "example_refs": ["العين"]}
        )
        flags, _ = gate_payload(payload, "فسق")
        self.assertIn("UNATTRIBUTED-ANCIENT-POET:شاعر قديم", flags)
        self.assertIn("UNATTRIBUTED-ANCIENT-POET:شاعر قديم", blocking(flags))

    def test_too_many_senses_warns_review(self):
        root = "سبب"
        base = make_payload(root)
        occ = base["senses"][0]["occurrences"]
        self.assertGreaterEqual(len(occ), 7)
        senses = []
        for i in range(7):
            chunk = occ[i::7]
            senses.append(
                {
                    **base["senses"][0],
                    "sense_no": i + 1,
                    "occurrences": chunk,
                }
            )
        payload = {**base, "senses": senses}
        flags, warnings = gate_payload(payload, root)
        self.assertEqual(blocking(flags), [], msg=flags)
        self.assertIn("TOO-MANY-SENSES-REVIEW", warnings)
        self.assertEqual(
            len({o["word_ayah_id"] for s in senses for o in s["occurrences"]}), len(occ)
        )

    def test_origin_info_prefers_numbered_origins_over_negated_dual(self):
        hissi = (
            "- **الأصل المادي العام (أربعة أصول متباينة):** فالعدُّ أصلٌ، "
            "والكفاية أصلٌ؛ بخلاف مجرد الظن والشرف فهما فرعان لا أصلان مستقلان."
        )
        info = origin_info(hissi)
        self.assertEqual(info["basis"], "hissi_explicit")
        self.assertEqual(info["count"], 4)

    def test_normalize_ar_used_for_origin_basis(self):
        self.assertEqual(normalize_ar("الأَصْلَانِ"), "الاصلان")


class CitationParsingTests(unittest.TestCase):
    def test_parse_ayah_ref_decimal_digits(self):
        by_norm = {
            normalize_ar("البقرة"): {"id": 2, "name": "البقرة", "ayah_count": 286}
        }
        parsed = parse_ayah_ref("البقرة: 5", by_norm)
        self.assertEqual(parsed["ayah"], 5)
        parsed = parse_ayah_ref("التحرير والتنوير: البقرة: ٥", by_norm)
        self.assertEqual(parsed["source"], "التحرير والتنوير")
        self.assertEqual(parsed["ayah"], 5)
        self.assertIsNone(parse_ayah_ref("البقرة: ²", by_norm))

    def test_ayah_citation_detection(self):
        self.assertTrue(_is_ayah_citation("البقرة: 83"))
        self.assertTrue(_is_ayah_citation("التحرير والتنوير: الحج: 15"))
        self.assertFalse(_is_ayah_citation("البقرة: ²"))
        self.assertFalse(_is_ayah_citation("a:b:5"))

    def test_bullet_ayah_gap_whitespace(self):
        self.assertTrue(_is_bullet_ayah_gap(" ** [البقرة: 83] \n\n - ** "))
        self.assertFalse(_is_bullet_ayah_gap("** [البقرة: 83] - **"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
