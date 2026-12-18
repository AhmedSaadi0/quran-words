# قاعدة البيانات

قاعدة SQLite واحدة تُوزّع من **Releases** وليست داخل Git:

<https://github.com/AhmedSaadi0/quran-words/releases>

نزّل `quran_words.db.zip` وفكّه إلى `data/quran_words.db`. يقرأها Django مباشرة كـ `managed=False` عبر `backend/config/settings.py:68`.

> النسخة المحلية الحالية: **207.26 MiB** (217,325,568 بايت). إصدار قاعدة البيانات v5 المنشور: **219.5 MiB** غير مضغوط و**48.9 MiB** مضغوط.
>
> `data/sources.db` (71 MB، 7 معاجم و11,674 مدخلًا) غير متتبع في Git؛ يُوزّع من **Releases** ويُستخدم لإعادة بناء أرشيف الجذور. أما `data/roots/` و`data/sources/` و`data/sources_json/` فمتتبعة عبر Git LFS.

---

## 📋 المخطط

### `surahs` - السور
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | رقم السورة 1-114 |
| name_ar | TEXT | الاسم بالعربية |
| name_en | TEXT | الاسم بالإنجليزية |
| ayah_count | INTEGER | عدد الآيات |
| revelation_type | TEXT | مكية / مدنية |
| juz_start | INTEGER | بداية الجزء |

### `ayat` - الآيات
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف فريد |
| surah | INTEGER | رقم السورة |
| ayah | INTEGER | رقم الآية |
| text_uthmani | TEXT | النص بالرسم العثماني |
| text_imlaei | TEXT | النص الإملائي |
| text_uthmani_plain | TEXT | الرسم العثماني بدون تشكيل |
| word_count | INTEGER | عدد الكلمات |
| juz | INTEGER | الجزء (1-30) |
| hizb | INTEGER | الحزب (1-60) |
| rub_el_hizb | INTEGER | ربع الحزب (1-240) |
| page_number | INTEGER | صفحة المصحف (1-604) |
| manzil_number | INTEGER | المنزل (1-7) |
| ruku_number | INTEGER | الركوع (1-558) |
| sajdah_number | INTEGER | رقم السجدة إن وجدت |

### `words` - الكلمات الفريدة
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| text | TEXT | الكلمة بالتشكيل |
| text_clean | TEXT | بدون تشكيل |
| translation | TEXT | الترجمة الإنجليزية |
| transliteration | TEXT | الترقيم اللاتيني |
| position_in_ayah | INTEGER | موقع الكلمة في الآية |
| text_plain | TEXT | نص مبسط للبحث |

### `word_ayah` - تموضع الكلمات
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| word_id | INTEGER | FK -> words |
| ayah_id | INTEGER | FK -> ayat |
| position | INTEGER | الترتيب في الآية |
| location | TEXT | `سورة:آية:كلمة` (QAC) |

### `roots` - الجذور (مدققة)
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| root | TEXT | الجذر عربي (مثل `كتب`) |
| masadir_count | INTEGER | عدد المصادر المرتبطة |
| derivatives_count | INTEGER | عدد المشتقات المرتبطة |
| occurrences_count | INTEGER | عدد مواضع الجذر |

### `lemmas` - الأصول
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| lemma_ar | TEXT | الأصل بالعربية |
| lemma_bw | TEXT | Buckwalter |

### `word_morphology` - التحليل الصرفي لكل موضع
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| word_ayah_id | INTEGER | FK -> word_ayah |
| pos | TEXT | `N, V, ADJ, P, PN...` |
| form | TEXT | الوزن `I-XV` |
| aspect | TEXT | `PERF/IMPF` |
| mood | TEXT | `JUS/SUB` |
| voice | TEXT | `ACT/PASS` |
| person | TEXT | الشخص |
| gender | TEXT | الجنس |
| number | TEXT | العدد |
| grammatical_case | TEXT | `NOM/ACC/GEN` |
| state | TEXT | `DEF/INDEF` |
| derivation | TEXT | `VN` (مصدر) / `PCPL` (اسم فاعل/مفعول) |
| special | TEXT | سمات خاصة |
| root_id | INTEGER | FK -> roots |
| lemma_id | INTEGER | FK -> lemmas |
| segments | TEXT | JSON للمقاطع |

### `root_meanings` - معاني الجذور الكلاسيكية
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| root_id | INTEGER | FK |
| definition | TEXT | المعنى |
| book_name | TEXT | `لسان العرب، تاج العروس، المفردات...` (8 كتب) |
| source_url | TEXT | hawramani.com |

### `root_glosses` - المعنى المختصر
| العمود | النوع | الوصف |
|--------|-------|-------|
| root_id | INTEGER | FK |
| gloss_ar | TEXT | مختصر عربي |
| gloss_en | TEXT | مختصر إنجليزي |
| ar_source | TEXT | مصدر المختصر العربي |
| en_source | TEXT | مصدر المختصر الإنجليزي |

### `root_ai_summary` - ملخصات الجذور 3.0
| العمود | النوع | الوصف |
|--------|-------|-------|
| root_id | INTEGER | FK -> roots |
| hissi | TEXT | المعنى الحسي |
| tatawwur | TEXT | التطور القرآني |
| furuq | TEXT | الفروق الدقيقة |
| hissi_refs | TEXT (JSON) | مراجع المعنى الحسي |
| tatawwur_refs | TEXT (JSON) | مراجع التطور |
| furuq_refs | TEXT (JSON) | مراجع الفروق |
| model | TEXT | النموذج المستخدم |
| generated_at | TEXT | تاريخ التوليد |

> القواعد الكاملة والمعايير في [`ROOT_SUMMARY_METHODOLOGY_v3.0.md`](done/ROOT_SUMMARY_METHODOLOGY_v3.0.md).

### `root_senses` - المعاني السياقية للجذور
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف المعنى |
| root_id | INTEGER | FK -> roots |
| sense_no | INTEGER | ترتيب المعنى داخل الجذر |
| label | TEXT | اسم مختصر للمعنى السياقي |
| definition | TEXT | التعريف الشامل للسياق (Markdown) |
| old_example | TEXT | مثال عربي قديم موثق (قد يكون NULL) |
| development | TEXT | عدد الأصول ومسار التطور (Markdown) |
| definition_refs / example_refs / development_refs | TEXT (JSON) | مراجع كل كتلة (تطابق 1:1 لأقواس المتن) |
| origin_count / origin_no / origin_label | INTEGER / INTEGER / TEXT | عدد الأصول ورقمها ووصفها من `hissi` |
| origin_basis | TEXT | `hissi_explicit` / `hissi_other` / `audited_inference` |
| model / generated_at | TEXT | توثيق التوليد والتدقيق |

> المنهجية الكاملة في [`CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md`](current/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md) و[`CONTEXTUAL_MEANING_PLAN.md`](plans/done/CONTEXTUAL_MEANING_PLAN.md).

### `root_sense_ayat` - ربط المعاني السياقية بمواضع الآيات
| العمود | النوع | الوصف |
|--------|-------|-------|
| sense_id | INTEGER | FK -> root_senses |
| word_ayah_id | INTEGER UNIQUE | FK -> word_ayah (موضع الكلمة؛ المفتاح القانوني) |
| ayah_id | INTEGER | FK -> ayat (لتجميع الآيات) |

### `root_sense_exceptions` - المواضع غير المُسنَدة لمعنى
| العمود | النوع | الوصف |
|--------|-------|-------|
| word_ayah_id | INTEGER PK | FK -> word_ayah |
| root_id | INTEGER | FK -> roots |
| reason | TEXT | `proper_name` / `loanword` / `morphology_anomaly` / `other` |
| note | TEXT | تعليل إلزامي |
| model / generated_at | TEXT | توثيق المدقق |

### `masadir` - المصادر
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| root_id | INTEGER | FK -> roots |
| root | TEXT | الجذر نصاً |
| form | TEXT | الوزن `I-XV` |
| lemma_id | INTEGER | إن ارتبط بـ lemma منصوص |
| masdar_ar | TEXT | المصدر بالتشكيل |
| masdar_plain | TEXT | بدون تشكيل |
| pattern | TEXT | الوزن (`فَعَالة، تفعيل، افتعال...`) |
| is_attested | BOOLEAN | 1 إذا ورد كـ `VN` في القرآن |
| source | TEXT | `quran_vn` / `camel+pattern` / `pattern` |
| confidence | REAL | 0-1 |

### `derivatives` - المشتقات
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| root_id | INTEGER | FK |
| root | TEXT | الجذر |
| pattern | TEXT | الوزن (`فاعل، مفعول، فعّال...`) |
| derivative_type | TEXT | `اسم فاعل، اسم مفعول، صفة مشبهة...` |
| form_ar | TEXT | الصيغة بالتشكيل |
| form_plain | TEXT | بدون تشكيل |
| pos | TEXT | `N/ADJ` |
| is_quranic | BOOLEAN | هل ورد في القرآن؟ |
| camel_valid | BOOLEAN | هل صحّحه CAMeL؟ |
| example_word_id | INTEGER | FK -> words (إن قرآني) |
| source | TEXT | `camel+pattern` / `quran+pattern` |

### `word_masdar` - ربط الموضع بالمصدر
| العمود | النوع | الوصف |
|--------|-------|-------|
| word_ayah_id | INTEGER | FK -> word_ayah |
| masdar_id | INTEGER | FK -> masadir |

### `word_sources` - ربط الكلمة بالمصدر الرقمي
| العمود | النوع | الوصف |
|--------|-------|-------|
| id | INTEGER | معرف |
| word_id | INTEGER | FK -> words |
| source_id | INTEGER | FK -> sources |

### `ibn_ashur_tafsir` - التحرير والتنوير مهيكلًا بالآيات
| العمود | النوع | الوصف |
|--------|-------|-------|
| surah | INTEGER | رقم السورة |
| ayah | INTEGER | رقم الآية |
| text | TEXT | نص التفسير |
| chars | INTEGER | عدد الأحرف |
| source | TEXT | معرّف المصدر (`tafsir_api:ar-tafseer-tahrir-al-tanwir`) |

### `sources` - المصادر الببليوغرافية الرقمية
> الأعمدة: `id`، `name`، `description`، `url`.

| id | name | url |
|----|------|-----|
| 1 | Quran.com API | api.quran.com |
| 2 | Quranic Arabic Corpus v0.4 | corpus.quran.com |
| 3 | Arabic Lexicon (Hawramani) | arabiclexicon.hawramani.com |
| 4 | CAMeL Tools + CALIMA-Star | github.com/CAMeL-Lab/CAMeL_Tools |
| 5 | Quran.com — ayat divisions | api.quran.com/api/v4/verses |

> الجدول أعلاه يسجل **المصادر الرقمية**. أما الكتب التراثية وطبعاتها فموثقة في [`SOURCES_AND_LICENSES.md`](SOURCES_AND_LICENSES.md).

### أعداد الصفوف الحالية

| الجدول | العدد |
|--------|------:|
| `surahs` | 114 |
| `ayat` | 6,236 |
| `words` | 21,295 |
| `word_ayah` | 77,429 |
| `roots` | 1,642 |
| `lemmas` | 4,832 |
| `word_morphology` | 77,429 |
| `root_meanings` | 9,966 |
| `root_glosses` | 1,642 |
| `root_ai_summary` | 1,642 |
| `root_senses` | 21 (تجربة 5 جذور) |
| `root_sense_ayat` | 2,403 (تجربة 5 جذور) |
| `root_sense_exceptions` | 0 |
| `masadir` | 5,273 |
| `derivatives` | 20,127 |
| `word_masdar` | 66,436 |
| `word_sources` | 42,590 |
| `ibn_ashur_tafsir` | 6,236 |
| `sources` | 5 |

---

## 🏗️ بناء القاعدة من الصفر (3 مراحل)

> تخطَّ هذا القسم إن كنت تستخدم `data/quran_words.db` الجاهزة من **Releases**. للبناء الكامل تحتاج ~**50 MB** إضافية لـ CAMeL + ~**250 MB** بيانات خام.

```bash
python --version  # فحص بايثون
pip install --user camel-tools pyarrow  # تثبيت CAMeL
camel_data -i morphology-db-msa-r13  # تحميل CAMeL

python scripts/download_quran.py  # تحميل القرآن
python scripts/fetch_corpus.py  # جلب QAC
python scripts/fetch_arabic_roots.py  # جلب الجذور

python scripts/build_db.py  # بناء أساسي
python scripts/build_morphology.py  # بناء صرفي

python scripts/build_masadir_derivatives.py  # بناء مصادر

python scripts/build_root_glosses.py  # بناء ملخص
python scripts/build_plain_columns.py  # أعمدة مبسطة
```

> **ملاحظة الحجم:** `camel-tools` نفسها 0.12MB لكنها تتطلب `scikit-learn`/`camel-kenlm` (~12MB) + قاعدة `calima-msa-r13` (~40MB). `torch` (526MB) مطلوب فقط لنموذج `BERT` السياقي وغير لازم لهذا السكربت.

> **Git LFS:** بعد البناء، بقية ملفات `data/` الكبيرة تُتعقّب عبر `data/** filter=lfs` في `.gitattributes`. قاعدة البيانات `quran_words.db` تُرفع كـ asset في **Releases** ولا تُضاف إلى Git.

---

## 🔍 أمثلة على الاستعلامات

### أساسي
```sql
SELECT a.ayah, wa.position, w.text, wm.pos, r.root, wm.form  -- فاتحة مع تحليل
FROM word_ayah wa
JOIN words w ON wa.word_id=w.id
JOIN ayat a ON wa.ayah_id=a.id
LEFT JOIN word_morphology wm ON wm.word_ayah_id=wa.id
LEFT JOIN roots r ON r.id=wm.root_id
WHERE a.surah=1 ORDER BY a.ayah, wa.position;

SELECT rm.book_name, rm.definition FROM roots r  -- معنى جذر
JOIN root_meanings rm ON rm.root_id=r.id WHERE r.root='رحم' LIMIT 3;
```

### مصادر ومشتقات
```sql
SELECT masdar_ar, pattern, form, is_attested, source  -- مصادر كتب
FROM masadir WHERE root='كتب' ORDER BY is_attested DESC, confidence DESC;

SELECT form_ar, derivative_type, pattern FROM derivatives  -- مشتقات علم
WHERE root='علم' AND is_quranic=1;

SELECT w.text, r.root, m.masdar_plain, m.pattern  -- كلمات مع مصادر
FROM word_ayah wa
JOIN words w ON wa.word_id=w.id
JOIN word_morphology wm ON wm.word_ayah_id=wa.id
JOIN roots r ON r.id=wm.root_id
JOIN masadir m ON m.root_id=r.id
WHERE wa.ayah_id=1 GROUP BY wa.id LIMIT 5;

SELECT DISTINCT a.surah, a.ayah, a.text_uthmani  -- آيات بمصدر رحمة
FROM masadir m
JOIN word_masdar wmd ON wmd.masdar_id=m.id
JOIN word_ayah wa ON wa.id=wmd.word_ayah_id
JOIN ayat a ON a.id=wa.ayah_id
WHERE m.masdar_plain='رحمة' LIMIT 5;
```

### ملخصات الجذور 3.0
```sql
SELECT r.root, s.hissi, s.hissi_refs  -- المعنى الحسي ومراجعه
FROM roots r
JOIN root_ai_summary s ON s.root_id=r.id WHERE r.root='حبط';

SELECT r.root, s.tatawwur, s.furuq  -- التطور والفروق
FROM roots r
JOIN root_ai_summary s ON s.root_id=r.id WHERE r.root='خبت';
```

المزيد في [`examples/queries.sql`](../examples/queries.sql) و [`examples/masadir_queries.sql`](../examples/masadir_queries.sql).

---

## 🛠️ قرار التصميم: لماذا CAMeL وليس Farasa؟

| المعيار | Farasa | CAMeL Tools (اختيارنا) |
|---------|--------|------------------------|
| دقة على الرسم العثماني | متوسطة (مدرب على MSA) | عالية (CALIMA-Star يغطي الكلاسيكية) |
| توليد المصدر | يصنّف فقط | يولّد + يحقّق بالأوزان |
| توليد المشتقات | لا | نعم (`فاعل، مفعول...`) |
| الترخيص | بحثي مقيد | MIT مفتوح |
| الحجم | Java/Docker + API | `pip install` + 40MB DB |

تم الاحتفاظ بـ QAC كـ ground truth وعدم استبدال جذوره بأي محلل آلي.

---

## ✅ التحقق من السلامة

```bash
# سلامة SQLite
sqlite3 data/quran_words.db "PRAGMA integrity_check;"

# التحقق من الجذور والملخصات
python scripts/verify_roots_final.py
```

التفاصيل الكاملة لمعايير القبول في [`ROOT_SUMMARY_METHODOLOGY_v3.0.md`](done/ROOT_SUMMARY_METHODOLOGY_v3.0.md) §5.
