# خريطة توزع البيانات (مرجع شامل)

> الأرشيف الأساسي (`data/sources/`، `data/sources_json/`، `data/roots/`) متتبع عبر **Git LFS**. أما `data/sources_raw/` فأرشيف محلي، و`data/sources.db` يُوزّع من **Releases**. الببليوغرافيا المعتمدة في [`SOURCES_AND_LICENSES.md`](SOURCES_AND_LICENSES.md).

## 1. `data/sources/` — النصوص التراثية الخام (7 ملفات `.txt`)

| الملف | الكتاب |
|---|---|
| `0395AbuHilalCaskari.FuruqLughawiyya.JK006960-ara1.txt` | الفروق اللغوية / العسكري (OpenITI، مجهولة الطبعة) |
| `0395IbnFarisQazwini.MucjamMaqayis.JK008008-ara1.txt` | مقاييس اللغة / ابن فارس (هارون/الجيل) |
| `0478IbnMuhammadDamghani.QamusQuran.ShamAY0034085-ara1.txt` | قاموس القرآن / الدامغاني (**ناقص: 8 مداخل**) |
| `0597IbnJawzi.NuzhatAcyun.JK007134-ara1.txt` | نزهة الأعين / ابن الجوزي (الرسالة 1984) |
| `0756IbnYusufSaminHalabi.CumdatHuffaz.Sham19Y0017829-ara1.txt` | عمدة الحفاظ / السمين الحلبي (بلا ترويسة) |
| `0817MajdDinFiruzabadi.BasairDhawiTamyiz.Shamela0009856-ara1.txt` | بصائر ذوي التمييز / الفيروزآبادي (النجار/المجلس الأعلى) |
| `0911Suyuti.MuctarakAqran.Shamela0001417-ara1.txt` | معترك الأقران / السيوطي (العلمية) |

التسمية: `سنة-وفاة-المؤلف.الكتاب.مكتبة-ورقم` — `JK`=الجامع الكبير، `Shamela`=الشاملة.

## 2. `data/sources_raw/` — مسحوبات الشاملة (صفحات خام)

| المجلد | الكتاب | الصفحات | الحالة |
|---|---|---|---|
| `shamela_9776/` | التحرير والتنوير (موزع **حسب الجذر**: 1643 ملف `<جذر>.json` بجلب موجه بالآية) | — | جاهز أصلًا |
| `furuq_salim_10414/` | الفروق (سليم) | 293 | مكتمل |
| `nuzha_6334/` | النزهة | 565 | مكتمل |
| `umda_17829/` | العمدة | 1752 | مكتمل |
| `basair_9856/` | البصائر | 2796 | مكتمل |
| `mutarak_1417/` | المعترك | 1547 | مكتمل |
| `maqayis_21710/` | المقاييس (هارون) | 2694 | مكتمل |
| `qamus_7283/` | القاموس المحيط | 1333 | مكتمل |
| `khasais_9986/` | الخصائص | 1357 | مكتمل |
| `hawi_1736/` | الحاوي (تكميلي) | 582 | مكتمل |

كل صفحة: `[PAGE-ID x PRINT y]` + فقرات. الجالب: `scripts/fetch_shamela.py`.

## 3. `data/sources_json/` — النسخ المستقرة (`{id,title,text}` + تفاصيلها في [`README.md`](../data/sources_json/README.md))

* `*_JK006960 / *_JK008008 / *_JK007134 / *_Sham19Y0017829 / *_0009856 / *_0001417 / *_0034085`: تنظيف ملفات (1) — احتياطي.
* `furuq_salim_10414 / nuzha_6334`: عناوين/أبواب من مسحوبات (2).
* `umda_17829 / basair_9856 / mutarak_1417 / qamus_7283 / khasais_9986 / hawi_1736`: صفحة-صفحة مع رقم المطبوع.
* `maqayis_21710`: مواد جذرية (`رج`/`رب`...) مع رقم الصفحة.
* `MANIFEST.json`: سجل المطابقة قديم/جديد.

## 4. أماكن أخرى بأسماء غير واضحة

* **`data/evidence_batch<N>/`**: حزم أدلة الجذور (كل جذر ملف `<جذر>.json` فيه مقتطفات المعاجم + الآيات) — مدخلات كتابة الملخصات.
* **`data/quran_words.db`**: القاعدة الرسمية (جداول `roots`, `derivatives`, `masadir`, `ayat`, `root_ai_summary`...).
* **`data/root_*.jsonl/csv`**: مخرجات/نسخ احتياطية قديمة للملخصات (تاريخية، لا تُستخدم).
* **`data/arabic_roots.*` + `quranic_corpus_morphology.*`**: مصادر صرفية خام مستوردة.
* **`/tmp/opencode/`**: مساحة عمل مؤقتة — `w38_<جذر>.json` (ملفات الجذور قبل الحقن)، `scan_*.json` (نتائج المسح)، وسكربتات `build_*/fix_*/check_*` (أدوات جلسة واحدة، تُهمل بعد الحقن).
* **`scripts/`**: `scan_furuq.py` (المسح)، `gate_root.py` (البوابة)، `fetch_shamela.py` (الجلب)، `clean_*.py` (التنظيف).
