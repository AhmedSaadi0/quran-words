# هيكل المشروع والكود

نظرة عامة على مكوّنات المشروع ومسؤوليات كل مجلد.

```text
data/quran_words.db  ──►  Django + DRF  ──►  Next.js  ──►  المتصفح
      (Releases)            /api/*            واجهة RTL
```

- **قاعدة البيانات** تُنزّل من Releases وتُقرأ مباشرة.
- **الخلفية** تعرضها عبر REST API دون إعادة إنشاء الجداول (`managed=False`).
- **الواجهة** تستهلك الـAPI وتقدّم البحث وصفحات الجذور والكلمات والسور.
- **تطبيق Android** مستودع مستقل يقرأ بيانات الإصدارات نفسها.

---

## 📁 شجرة المشروع

```text
quran-words/
├── README.md                  # الصفحة الرئيسية
├── LICENSE
├── .gitattributes             # Git LFS لبقية ملفات data الكبيرة
├── data/
│   ├── quran_words.db         # من Releases (غير متتبع في Git)
│   ├── db-manifest.json       # بيانات إصدار قاعدة البيانات لتطبيق Android
│   ├── quranic_corpus_morphology.json
│   ├── quranic-corpus-morphology-0.4.txt
│   ├── arabic_roots.json
│   ├── arabic_roots.parquet
│   ├── sources/               # نصوص OpenITI (LFS)
│   ├── sources_json/          # JSON عبر LFS + README عادي
│   ├── roots/                 # أرشيف الجذور (LFS)
│   ├── sources.db             # معاجم SQLite (Releases)
│   ├── umda_index.json        # فهرس العمدة (LFS)
│   ├── audit/                 # تدقيق قديم (محلي)
│   ├── purity_audit/          # مراجعة قديمة (محلي)
│   ├── review/                # سجل المراجعة البشرية (متتبع)
│   ├── verify_all/            # تقارير التحقق المجمعة
│   └── verify_roots/          # تقارير التحقق لكل جذر
├── backend/                   # Django + DRF
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/                # الإعدادات والمسارات
│   ├── core/                  # أدوات مشتركة (تطبيع البحث...)
│   ├── quran/                 # السور والآيات
│   ├── words/                 # الكلمات ومواضعها
│   ├── morphology/            # التحليل الصرفي
│   ├── roots/                 # الجذور والملخصات
│   ├── derivatives/           # المشتقات
│   ├── sources/               # المصادر والتراخيص
│   ├── search/                # البحث الموحد
│   └── scripts/smoke_api.py
├── frontend/                  # Next.js 16 + Tailwind 4
│   ├── package.json
│   ├── vendor/                # حزم Next/swc/sharp المحلية
│   ├── src/
│   │   ├── app/               # المسارات (App Router)
│   │   │   ├── page.tsx       # الرئيسية
│   │   │   ├── search/        # البحث
│   │   │   ├── roots/[root]/  # صفحة الجذر
│   │   │   ├── words/[id]/    # صفحة الكلمة
│   │   │   ├── surahs/[id]/   # العرض المصحفي
│   │   │   ├── guide/         # أدلة الاستخدام
│   │   │   └── sources/       # صفحة المصادر
│   │   ├── components/        # مكونات الواجهة
│   │   └── lib/               # API، تطبيع، Markdown، أدوات
│   └── public/
├── scripts/                   # البناء والتحقق والترحيل
├── examples/                  # أمثلة SQL جاهزة
├── screenshots/               # لقطات تاريخية (غير مستخدمة في README)
└── docs/                      # هذا التوثيق
    ├── plans/                 # الخطط المنتهية
    └── olds/                  # نسخ منهجية تاريخية
```

> المتتبع عبر Git LFS: `data/roots/`، `data/sources/`، `data/sources_json/*.json`، `data/umda_index.json`، إضافة إلى المدخلات الصرفية الكبيرة. `data/review/` و`data/sources_json/README.md` ملفات نصية عادية. أما `data/sources.db` فيُوزّع من Releases، و`data/sources_raw/` و`data/audit/` و`data/purity_audit/` أرشيف محلي غير متتبع.

---

## 🧩 الخلفية — مكوّنات Django

| المكوّن | المسؤولية |
|---------|-----------|
| `config/` | مشروع Django: الإعدادات، `urls.py`، CORS، وقاعدة البيانات |
| `core/` | تطبيق مشترك: أدوات تطبيع العربية والتشكيل وأدوات الاستعلام |
| `quran/` | السور (`surahs`) والآيات (`ayat`) |
| `words/` | الكلمات (`words`)، مواضعها (`word_ayah`)، وتفاصيل الكلمة |
| `morphology/` | التحليل الصرفي لكل موضع (`word_morphology`) |
| `roots/` | الجذور، المعاني، والملخصات الجذرية 3.0 |
| `derivatives/` | المصادر (`masadir`) والمشتقات (`derivatives`) |
| `sources/` | جدول المصادر والتراخيص |
| `search/` | البحث الموحد بالجذر أو المصدر أو الكلمة |

> التفاصيل الكاملة ونقاط API: [`backend/README.md`](../backend/README.md) و[`backend/AGENT.md`](../backend/AGENT.md).

---

## 🎨 الواجهة — Next.js

| المسار | الصفحة |
|--------|--------|
| `/` | البحث الموحد وبطاقات الإحصائيات وشبكة الجذور |
| `/search` | نتائج البحث |
| `/roots/[root]` | تفاصيل الجذر: المعاني، المصادر، المشتقات، الملخص الذكي |
| `/words/[id]` | الكلمة: التحليل الصرفي وكل مواضعها |
| `/surahs/[id]` | عرض مصحفي مع تحليل عند المرور |
| `/guide/morphology` | دليل الرموز الصرفية |
| `/sources` | المصادر والتراخيص |

| المجلد | المسؤولية |
|--------|-----------|
| `src/app/` | المسارات والتخطيط العام (RTL، الخط، الثيم) |
| `src/components/` | البطاقات، البحث، العرض المصحفي، الملخص الذكي، التلميحات |
| `src/lib/` | `api.ts`، `normalize.ts`، `morphology.ts`، `markdown`، بيانات القرآن الوصفية |

> التفاصيل: [`frontend/AGENT.md`](../frontend/AGENT.md).

---

## 🛠️ السكربتات

| النطاق | أمثلة |
|--------|-------|
| بناء القاعدة | `build_db.py`، `build_morphology.py`، `build_masadir_derivatives.py` |
| الملخصات الجذرية | `build_root_ai_summary.py`، `collect_root_sources.py`، `digest_root.py` |
| التحقق والبوابة | `verify_roots_final.py`، `gate_root.py`، `test_gate_regressions.py` |
| الترحيل | `migrate_root_summary_drop_legacy.py` |
| المصادر | `fetch_shamela.py`، `clean_source.py`، `build_umda_index.py` |

خطوات بناء القاعدة من الصفر موثقة في [`DATABASE.md`](DATABASE.md)، ومعايير الجودة في [`ROOT_SUMMARY_METHODOLOGY_v3.0.md`](done/ROOT_SUMMARY_METHODOLOGY_v3.0.md).

---

## 📚 مراجع الكود

- [`AGENT.md`](../AGENT.md) — نظرة شاملة على المشروع ومساراته.
- [`backend/AGENT.md`](../backend/AGENT.md) — الخادم، الطرازات، والـAPI.
- [`frontend/AGENT.md`](../frontend/AGENT.md) — الواجهة، الصفحات، والمكونات.
- [`docs/plans/done/IMPLEMENTATION_PLAN.md`](plans/done/IMPLEMENTATION_PLAN.md) — عقد API الأصلي وقرارات التنفيذ.
