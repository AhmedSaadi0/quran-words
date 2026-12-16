# خطة: طبقة «المعنى السياقي» للجذور وربطها بآيات القرآن

> الحالة: نسخة 2 — معدَّلة بعد التدقيق الاستباقي (Pre-Implementation Audit) على القاعدة والسكربتات.

---

## 1. السياق والهدف

- **المشكلة:** حقول `root_ai_summary` (`hissi` / `tatawwur` / `furuq`) تصف الجذر ككل، وهي ثرية لكن طويلة ومتشعّبة. لمعرفة معنى كلمة في **آية محددة** يجب قراءة كثير من `hissi` واستنتاج الفرع المناسب يدوياً. مثال `سبب`: `{فَلْيَمْدُدْ بِسَبَبٍ إِلَى السَّمَاءِ}` [الحج: 15] = الحبل/الوصلة، و`{فَأَتْبَعَ سَبَبًا}` [الكهف: 85] = الطريق/المنهج، و`{وَلَا تَسُبُّوا}` [الأنعام: 108] من أصل القطع/الشتم.
- **الهدف:** إضافة طبقة **«المعنى السياقي»** على مستوى (الجذر × المعنى): كل معنى له تعريف ومثال عربي قديم وتطور، ويرتبط بجميع مواضع الآيات التي ورد فيها الجذر بذلك المعنى.
- **قيد صارم:** يبقى `root_ai_summary` وكل ما فيه **كما هو دون أي تعديل**؛ الطبقة الجديدة تقرأ منه فقط.

---

## 2. نتائج التدقيق الاستباقي (أدلة واقعية)

### 2.1 نموذج البيانات والإحداثيات

| الفحص | النتيجة الفعلية |
|---|---|
| `word_morphology` | `id` PK، و`word_ayah_id INTEGER NOT NULL UNIQUE` → **77,429 صفاً لـ 77,429 `word_ayah_id` مختلف، 0 تكرار** |
| `word_ayah` | PK `id`، و`UNIQUE(word_id, ayah_id, position)`؛ **77,429 صفاً، 77,429 `location` فريدة، 0 فراغات** |
| صيغة `location` | `سورة:آية:موضع_الكلمة` (مثال: `22:15:12` لـ «بسبب»، وليس `22:15:4`)؛ لا تتضمن أجزاء المورفيم |
| الكلمات المركّبة | صف واحد فقط في كل القاعدة له أكثر من جذر في `segments`: `word_ayah_id=40930` (`20:94:2` «يَبْنَؤُمَّ»)، وفيه جذران `bny` و`Amm` لكن `root_id=96` (بنى) فقط |
| جذور بلا مواضع | **0** جذراً في `roots` أو `root_ai_summary` بلا صف في `word_morphology` |
| الأعلام (PN) | 3,911 موضعاً: **3,016** لها `root_id` (26 جذراً: أله 2704، شطن 80، قرأ 68، جنن 51...) و**895** بلا `root_id` (موسى 136، جهنم 77، فرعون 74، إبراهيم 69...) |
| جذور كل مواضعها PN | `صبا` (3)، `مجس` (1)، `زقم` (3)، `حقف` (1)، `نسر` (1) |
| الجذور الخمسة التجريبية | `سبب` 11 موضعاً، `رحم` 339، `قول` 1,722، `أخذ` 273، `ضرب` 58؛ **0 أعلام، 0 lemma فارغ** فيها جميعاً |

**النتيجة:** المرجع الأساسي في الحزم والحمولات والربط هو `word_ayah_id` (لا بديل عنه)؛ و`location` للعرض والتوثيق فقط. الكلمات المركّبة ذات الجذر الثاني في `segments` خارج نطاق هذه الطبقة (حدّ معروف).

### 2.2 أحجام النصوص وعدد الأصول

| الفحص | النتيجة الفعلية |
|---|---|
| `ibn_ashur_tafsir` عموماً | 6,236 آية، 42,257,709 حرفاً، المتوسط 6,776، الأقصى 58,527 |
| `سبب` (10 آيات) | مجموع 79,290 حرفاً، متوسط 7,929، أقصى 15,573 |
| `رحم` (313 آية) | مجموع 2,317,083، متوسط 7,403، أقصى 46,023 |
| `قول` (1,383 آية) | مجموع 9,825,938، متوسط 7,105، أقصى 58,527، وسيط 5,955؛ 84 سورة، 265 آية فيها أكثر من موضع للجذر، أقصى 5 مواضع في الآية |
| أقصى تكرار لجذر في آية | 10 مواضع (`بيت` في 24:61) |
| `hissi` طولاً | 567–7,895 حرفاً (المتوسط 3,584)؛ عدد البنود الكلي 15,387 |
| عدد الأصول في أول سطر `hissi` | **1,342 جذراً** صريحاً (950 «أصل واحد» + 392 صيغة تعدد)؛ **300 جذراً بلا عدد في السطر الأول**، منها **292 بلا أي عبارة عدد في كامل `hissi`** (مثل: أبق، أثث، أدد، أزف، جبت) |
| تغطية المصادر في الأرشيف | 255 جذراً بلا «المفردات»، 1,355 بلا «فروق»، 1,236 حقل `ibn_ashur` في الأرشيف فارغ (لكن جدول `ibn_ashur_tafsir` كامل للآيات كلها) |

**النتيجة:** تمرير التفسير كاملاً مستحيل (قول وحده ~9.8M حرف) → لازم **اقتطاع ذكي**؛ وعدد الأصول لا يمكن فرضه من `hissi` على 300 جذراً → لازم حالة `audited_inference`؛ والمفردات/الفروق غير متوفرتين لشرائح كبيرة → لا إلزام بذكرهما.

### 2.3 صيغة المراجع الحالية في `root_ai_summary`

- القاعدة الفعلية في `gate_root.py` (`check_refs_integrity`): كل قوس `[...]` في المتن يجب أن يطابق حرفياً (بعد التطبيع) عنصراً في مصفوفة المراجع، والعكس.
- التعايش الحالي: `[التحرير والتنوير: عبس: 31]` ← عنصر واحد `"التحرير والتنوير: عبس: 31"`، و`[عبس: 31]` ← عنصر `"عبس: 31"`. **لا تُفصل المصدر عن الآية في عنصرين**.
- إعادة استخدام `gate_rules.py` (`normalize_ar`, `strip_d`, `MULTI_CORE_PAT`, `SOURCE_HINTS`) مباشرة.

---

## 3. القرارات المعتمدة (بعد التدقيق)

| القرار | الاختيار |
|---|---|
| النطاق | تجربة 5 جذور (`سبب`, `رحم`, `قول`, `أخذ`, `ضرب`) ثم التوسع للأعلى تكراراً على دفعات |
| مستوى الربط | `word_ayah_id` (UNIQUE) مع `ayah_id` للتجميع؛ `location` للعرض فقط |
| شكل التخزين | **أعمدة منفصلة** (`definition` / `old_example` / `development` + `*_refs`)؛ **أُلغي** قرار التحويل إلى `meaning_md` لأن دمج الأعمدة لا يوفّر مساحة تُذكر؛ الحجم يُضبط بحدود الأحرف وقياس فعلي |
| `root_ai_summary` | بلا أي تعديل؛ بصمة SHA-256 قبل/بعد كل دفعة |
| الحالات الشاذة | جدول `root_sense_exceptions` للمواضع التي لا يصح إسنادها لمعنى (علم أعجمي/معرّب/خطأ صرفي) بدل تلفيق معنى |
| عدد الأصول | عمود `origin_basis` يميّز الاستخراج الصريح من الاستنتاج المدقَّق |
| API والواجهة | خارج النطاق الآن |

---

## 4. هيكل قاعدة البيانات (المُعدَّل)

> جميع السكربتات الجديدة تفتح الاتصال بـ `PRAGMA foreign_keys = ON;` (الافتراضي 0 في SQLite)، والكتابة بـ `BEGIN IMMEDIATE`.

### 4.1 `root_senses`

```sql
CREATE TABLE root_senses (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id          INTEGER NOT NULL REFERENCES roots(id),
    sense_no         INTEGER NOT NULL,
    label            TEXT NOT NULL,
    definition       TEXT NOT NULL,
    old_example      TEXT,
    development      TEXT NOT NULL,
    definition_refs  TEXT NOT NULL,          -- JSON array
    example_refs     TEXT,                   -- JSON array أو NULL
    development_refs TEXT NOT NULL,          -- JSON array
    origin_count     INTEGER NOT NULL,
    origin_no        INTEGER,                -- رقم الأصل في ترتيب hissi (1..origin_count)
    origin_label     TEXT,
    origin_basis     TEXT NOT NULL DEFAULT 'hissi_explicit'
                     CHECK (origin_basis IN ('hissi_explicit','hissi_other','audited_inference')),
    model            TEXT NOT NULL,
    generated_at     TEXT NOT NULL,
    UNIQUE(root_id, sense_no)
);
```

- `UNIQUE(root_id, sense_no)` يغطي استعلام `root_id` فلا حاجة لفهرس إضافي عليه.
- **`origin_basis`:**
  - `hissi_explicit`: عدد الأصول منصوص في أول سطر `hissi` (1,342 جذراً) — البوابة ترفض أي اختلاف.
  - `hissi_other`: العدد منصوص لاحقاً في `hissi` (8 جذور) — راية تحذير غير مانعة.
  - `audited_inference`: `hissi` لا ينص عدداً (292 جذراً) — يكتب المولّد العدد في `development` وفق دراسة `hissi`/`المقاييس`، ويعتمده المدقق البشري، مع راية `ORIGIN-COUNT-INFERRED` غير مانعة.

### 4.2 `root_sense_ayat`

```sql
CREATE TABLE root_sense_ayat (
    sense_id     INTEGER NOT NULL REFERENCES root_senses(id) ON DELETE CASCADE,
    word_ayah_id INTEGER NOT NULL UNIQUE REFERENCES word_ayah(id) ON DELETE CASCADE,
    ayah_id      INTEGER NOT NULL REFERENCES ayat(id),
    PRIMARY KEY (sense_id, word_ayah_id)
);
CREATE INDEX idx_sense_ayat_ayah ON root_sense_ayat(ayah_id);
```

- `PRIMARY KEY(sense_id, word_ayah_id)` يخدم الاستعلام بالمعنى، و`UNIQUE(word_ayah_id)` يخدم الاستعلام عند النقر على كلمة في الواجهة لاحقاً، وفهرس `ayah_id` يخدم تجميع آيات الآية/السورة.
- `ON DELETE CASCADE` يعمل فقط مع `PRAGMA foreign_keys=ON` في كل اتصال.

### 4.3 `root_sense_exceptions` (جديد — بديل عن تلفيق المعنى)

```sql
CREATE TABLE root_sense_exceptions (
    word_ayah_id INTEGER PRIMARY KEY REFERENCES word_ayah(id) ON DELETE CASCADE,
    root_id      INTEGER NOT NULL REFERENCES roots(id),
    reason       TEXT NOT NULL CHECK (reason IN ('proper_name','loanword','morphology_anomaly','other')),
    note         TEXT NOT NULL,
    model        TEXT NOT NULL,
    generated_at TEXT NOT NULL
);
CREATE INDEX idx_sense_exc_root ON root_sense_exceptions(root_id);
```

- **قاعدة التغطية:** لكل جذر: (المواضع المرتبطة بمعنى) ∪ (مواضع `root_sense_exceptions` التي `root_id` نفسه) = **كل** مواضع `word_morphology` للجذر، **بلا تقاطع** وبلا نقص أو تكرار.
- لا يدخل `exceptions` إلا بدليل ومراجعة بشرية: علمٌ أعجمي/معرَّب لا يرد له أصل في `hissi` (مثل بعض الأعلام التي يحملها الجذر لاتفاق الحروف)، أو خطأ صرفي موثق في `word_morphology`، مع `note` إلزامي يوضح السبب. لا يُستخدم للتهرب من صعوبة التصنيف.
- الجذور الخمسة التجريبية فيها 0 أعلام، فلا يُتوقع أي استثناء فيها.

### 4.4 خريطة الربط

| الجدول | يرتبط بـ | الغرض |
|---|---|---|
| `root_senses.root_id` | `roots.id` | الجذر |
| `root_sense_ayat.word_ayah_id` | `word_ayah.id` | الموضع الدقيق للكلمة (المفتاح القانوني) |
| `root_sense_ayat.ayah_id` | `ayat.id` | الآية |
| `root_sense_exceptions.word_ayah_id` | `word_ayah.id` | المواضع غير المُسنَدة لمعنى |
| `root_sense_exceptions.root_id` | `roots.id` | جذر الموضع |
| *(قراءة فقط)* | `word_morphology.root_id` | حصر المواضع وتغطيتها |
| *(قراءة فقط)* | `root_ai_summary` | التعريف والمثال والتطور |
| *(قراءة فقط)* | `ibn_ashur_tafsir` (`surah`,`ayah`) | التفسير (المصدر الفعلي؛ الأرشيف ناقص فيه) |
| *(قراءة فقط)* | `root_meanings`/أرشيف `data/roots/` | المفردات والأمثلة |

### 4.5 الاستعلام المرجعي

```sql
-- معنى الكلمة عند النقر عليها (واجهة مستقبلاً):
SELECT s.id, s.sense_no, s.label, s.definition, s.old_example, s.development
FROM root_sense_ayat l JOIN root_senses s ON s.id = l.sense_id
WHERE l.word_ayah_id = ?;

-- كل آيات معنى من جذر «سبب»:
SELECT s.sense_no, s.label, a.surah, a.ayah, a.text_imlaei
FROM root_senses s
JOIN roots r ON r.id = s.root_id
JOIN root_sense_ayat l ON l.sense_id = s.id
JOIN ayat a ON a.id = l.ayah_id
WHERE r.root = 'سبب'
ORDER BY s.sense_no, a.surah, a.ayah;
```

---

## 5. الصيغة الثابتة لتلخيص المعنى السياقي (المُعدَّلة)

لكل صف `root_senses` ثلاث كتل، بحدود أحرف ملزمة:

| الكتلة | الحد | المصادر المسموحة في `*_refs` |
|---|---|---|
| `definition` | 80–1,500 حرف، نثر Markdown بلا قوائم | **حصراً** مصادر `hissi_refs` للجذر نفسه (الكتب التي يستشهد بها `hissi`؛ يشمل `الفروق` إن ورد في `hissi_refs`) + يتطلب وجود مادة في الأرشيف |
| `old_example` | 0–800 حرف، يجوز NULL | كتب `hissi_refs` فقط، مع وجود الشاهد في الأرشيف |
| `development` | 100–2,000 حرف، نثر Markdown بلا قوائم | `المفردات`، `الفروق`، `المقاييس` (فقط للجملة الأولى التي تسند عدد الأصول/تعيينه)، والآيات بصيغة `[التحرير والتنوير: السورة: الآية]` و/أو `[السورة: الآية]` |

### 5.1 قواعد ثابتة

1. **`definition`:** فقرة عربية معاصرة تحدد معنى الجذر في هذا السياق، مشتقة من فرع `hissi` المقابل + الأرشيف، مع بيان الحدّ والاحتراز من المعنى المجاور إن وُجد.
2. **`old_example`:**
   - **الشاهد داخل علامتي تنصيص «...»**، ويجوز خارج التنصيص نسبةٌ للشاعر/المصدر وشرحٌ موجز للغريب (مثل: `قول زهير: «ومن هاب أسباب المنية يلقها * ولو رام أسباب السماء بسُلَّم» — أي لو طلب الصعود بمرقاة [اللسان]`).
   - البوابة تتحقق **من النص داخل «...» فقط** بعد تطبيع (إزالة التشكيل والتطويل وعلامات الترقيم وتوحيد المسافات): يجب أن يوجد في نصوص أرشيف الجذر أو في `hissi`. إن كان الشاهد بيتاً بهمشيتين يفصل بينهما `*` تُفحص كل همشية (≥8 أحرف مطبّعة)؛ إن لم يوجد أي قوس «» تفشل الحمولة `EXAMPLE-NOT-QUOTED`.
   - إن لم يوجد شاهد في المصادر: `NULL` بصمت (بلا عبارات نفي).
3. **`development`:**
   - يبدأ إلزامياً بجملة صريحة بعدد الأصول وأي أصل تعود إليه الدلالة، مثل: «**الأصلان متباينان** عند ابن فارس؛ وهذه الدلالة من الأصل الأول: الحبل والوصلة [المقاييس]».
   - ثم مسار التطور إلى استعمال الآيات المرتبطة بهذا المعنى بالاستناد إلى المفردات والتحرير والتنوير والفروق.
   - **قاعدة الآيات:** أي `[سورة: آية]` أو `[التحرير والتنوير: سورة: آية]` في `development` يجب أن تكون آيةً من **المواضع المرتبطة بهذا المعنى نفسه** (وليس أي آية للجذر).
   - **الغياب:** إن لم تتوفر `المفردات` للجذر (255 أرشيفاً) أو `الفروق` (1,355 أرشيفاً) تُحذف الاستشهادات بها بصمت ولا يُذكر نفيها؛ يبقى `development` صحيحاً بالاستناد إلى `المقاييس`/التحرير والتنوير/`hissi` المتاح.
4. **تناظر المراجع (`REFS-PARITY`):** كل قوس `[...]` في كل كتلة يطابق عنصراً واحداً في `*_refs` والعكس، بنفس تطبيع `gate_root.py`:
   - `[التحرير والتنوير: الحج: 15]` ← `"التحرير والتنوير: الحج: 15"` (عنصر واحد، **لا** عنصرين `"التحرير والتنوير"` + `"الحج: 15"`).
   - `[الحج: 15]` ← `"الحج: 15"`.
   - لا يُقبل مصدر في `*_refs` بلا مادة فعلية في الأرشيف (`FABRICATED-ARCHIVE-REF`) على نمط `gate_root.py`.
5. `label`: 2–6 كلمات، بلا تشكيل كامل، بلا قوائم أو نقاط.
6. خلو النصوص من المحارف اللاتينية/الفنية وعبارات النفي والحشو (إعادة استخدام فحوص `scan_artifacts.py` و`gate_root.py`).

### 5.2 مثال توضيحي مُصحَّح لجذر `سبب`

المواضع الحقيقية (من `word_ayah`): `2991` (2:166:12)، `18027` (6:108:2)، `18033` (6:108:8)، `38819` (18:84:10)، `38821` (18:85:2)، `38874` (18:89:3)، `38898` (18:92:3)، `42850` (22:15:12)، `58352` (38:10:10)، `60709` (40:36:9)، `60710` (40:37:1). التوزيع أدناه توضيحي يُثبَّت نهائياً بعد قراءة الآيات وتفسير ابن عاشور:

```json
{
  "root": "سبب",
  "model": "<هوية-النموذج>/CS-1.0",
  "generated_at": "YYYY-MM-DD",
  "senses": [
    {
      "sense_no": 1,
      "label": "الحبل والوصلة والذريعة",
      "origin_count": 2,
      "origin_no": 1,
      "origin_label": "الحبل والوصلة",
      "origin_basis": "hissi_explicit",
      "definition": "السبب في هذا السياق هو الحبل الممدود الذي يُتوصّل به، ثم كلُّ ما يُتوصّل به إلى شيء من طريق أو ذريعة أو قرابة ... [الصحاح] [اللسان]",
      "old_example": "قول زهير: «ومن هاب أسباب المنية يلقها * ولو رام أسباب السماء بسُلَّم» — أي لو طلب الصعود بمرقاة [اللسان]",
      "development": "الأصلان متباينان عند ابن فارس؛ وهذه الدلالة من الأصل الأول: الحبل والوصلة [المقاييس]. ثم صار السبب كلَّ ما يُتوصَّل به ... وفي {فَلْيَمْدُدْ بِسَبَبٍ إِلَى السَّمَاءِ} [الحج: 15] على الحقيقة الحسية، وفي {فَأَتْبَعَ سَبَبًا} [الكهف: 85] بمعنى منهج الطريق [التحرير والتنوير: الحج: 15] [المفردات]",
      "definition_refs": ["الصحاح", "اللسان"],
      "example_refs": ["اللسان"],
      "development_refs": ["المقاييس", "المفردات", "التحرير والتنوير: الحج: 15", "الحج: 15", "الكهف: 85"],
      "occurrences": [
        {"word_ayah_id": 42850, "location": "22:15:12"},
        {"word_ayah_id": 38821, "location": "18:85:2"},
        {"word_ayah_id": 38874, "location": "18:89:3"},
        {"word_ayah_id": 38898, "location": "18:92:3"}
      ]
    },
    {
      "sense_no": 2,
      "label": "القطع والشتيمة",
      "origin_count": 2,
      "origin_no": 2,
      "origin_label": "القطع",
      "origin_basis": "hissi_explicit",
      "definition": "...",
      "old_example": "...",
      "development": "...",
      "definition_refs": ["..."],
      "example_refs": ["..."],
      "development_refs": ["..."],
      "occurrences": [
        {"word_ayah_id": 18027, "location": "6:108:2"},
        {"word_ayah_id": 18033, "location": "6:108:8"}
      ]
    }
  ]
}
```

*(`occurrences` في الحمولة يُكتب بـ `word_ayah_id`؛ `location` حقل عرض اختياري يتحقق منه التطبيق مقابل الجدول.)*

---

## 6. خط الإنتاج والأدوات (المُعدَّل)

### 6.1 مراحل الجذر
- **للجذور ≤10 مواضع (1,075 جذراً):** حزمة واحدة ← مسودة معاني وتوزيع ← بوابة ← تثبيت.
- **للجذور الكبيرة (>50 موضعاً، 200 جذر):** ثلاث مراحل:
  1. **جرد المعاني (`inventory`):** من `hissi` + المفردات + الفروق + عيّنة من الآيات/التفسير (لا كل الآيات). يُثبَّت `sense_no` و`label` و`origin_*`.
  2. **توزيع المواضع (Staging):** تقسيم إلى أجزاء `parts/part-NN.json` بحدود **آية كاملة** (لا تُقسَّم آية بين جزأين)؛ كل جزء 20–40 آية أو ≤40 موضعاً، مع `word_ayah_id` + `location` + `sense_no` + حالة `draft/reviewed`؛ يمكن استئنافه جزءاً بجزء.
  3. **الدمج والصياغة:** `merge_sense_parts.py` يتحقق من: لا تكرار `word_ayah_id`، اتحاد الأجزاء = كل مواضع الجذر، كل آية غير مقسّمة، كل `sense_no` موجود في `inventory`؛ ثم يُنتج `payload.json` للبوابة والتطبيق. نصوص `definition/old_example/development` تُكتب بعد اكتمال التوزيع (وتُخزَّن داخل `inventory`).
- أمثلة من القاعدة: `قول` = 1,383 آية / 1,722 موضعاً / 84 سورة، أقصى 5 مواضع في الآية → ~35–70 جزءاً بهذا الحجم. أقصى تكرار لجذر في آية واحدة في القاعدة 10 (`بيت` 24:61) → لا يزال يحتمله جزء واحد.

### 6.2 اقتطاع تفسير ابن عاشور (Windowing)
- **مصدر التفسير هو جدول `ibn_ashur_tafsir`** (6,236 آية كاملة)، وليس حقل `ibn_ashur` في الأرشيف (فارغ في 1,236 جذراً).
- لكل آية في الحزمة يُبنى **مقتطف** لا النص الكامل:
  - بعد التطبيع، يُبحث عن صيغ الجذر/الـ lemma/الكلمة في نص التفسير؛ إن وُجد أخذت نافذة ±400 حرف حول أول موضعين (سقف 1,200 حرف).
  - إن لم يوجد أخذ أول 800 حرف.
  - يُسجَّل في الحزمة `tafsir_excerpt` و`tafsir_method` و`tafsir_chars`.
- الأرقام: `قول` وحده 9.83M حرفاً (وسيط 5,955/آية) → مستحيل تمريره كاملاً؛ النوافذ تقلّص الحزمة إلى ~30–48k حرف للجزء الواحد (30 آية × ≤1,200). `سبب` (10 آيات، 79,290 حرفاً) يصبح ≤12k حرفاً.

### 6.3 البوابة `gate_sense.py` (مفحوصة على ضوء السكربتات)
- **المخطط:** الحقول المطلوبة كاملة، `sense_no` متسلسل 1..n بلا فجوات/تكرار، `origin_basis` صحيح.
- **التغطية:** (مسنَد بمعنى ∪ `root_sense_exceptions`) = كل مواضع `word_morphology` للجذر؛ بلا تقاطع، بلا نقص، بلا موضع لجذر آخر.
- **الأصول:** قارن العدد المصرَّح به في أول سطر `hissi` (بعد `normalize_ar`): 1,342 جذراً → مطلب مطابقة مانع؛ 8 جذور يظهر العدد لاحقاً → تحذير `ORIGIN-COUNT-NOT-FIRST-LINE` مع التحقق من مطابقة العدد المستخرج؛ 292 جذراً → `origin_basis='audited_inference'` + تحذير `ORIGIN-COUNT-INFERRED` غير مانع + اشتراط تسجيل التدقيق البشري.
- **الحدود:** `definition` 80–1,500، `old_example` ≤800، `development` 100–2,000؛ نثر بلا بنود `-`.
- **المراجع:** 1:1 لكل كتلة (`REFS-PARITY`)، والمصادر المسموحة لكل كتلة كما في §5، و`FABRICATED-ARCHIVE-REF` لكل مصدر مستشهد به.
- **الآيات:** لكل `[سورة: آية]` صحة الاسم والرقم (إعادة استخدام منطق `SURAH_NORM`/`SURAH_AYAH_COUNT` في `gate_root.py`) **و** أن الآية من مواضع المعنى نفسه في `root_sense_ayat`.
- **الشاهد:** تنصيص «...» + وجوده في أرشيف الجذر أو `hissi` بعد تطبيع يتجاهل الترقيم؛ بيت الشعر يُفحص شطراً شطراً.
- **النقاء:** لا لاتيني/فني، لا عبارات نفي (`NEGATIVE_FILLER_PAT`)، لا قوالب.
- **الحماية:** بصمة `root_ai_summary` قبل/بعد التطبيق مطابقة.
- **`apply_sense_payload.py`:** معاملة واحدة `BEGIN IMMEDIATE`، حذف وإعادة إدخال صفوف الجذر (senses/ayat/exceptions) مع `PRAGMA foreign_keys=ON`، `rowcount` متحقق، أرشفة الحمولة في `data/senses/<الحرف>/<الجذر>.json`، و**لا يكتب في `root_ai_summary` إطلاقاً**.

### 6.4 سير العمل الدفعي
1. تجربة 5 جذور: `سبب` (11)، `رحم` (339)، `قول` (1,722)، `أخذ` (273)، `ضرب` (58).
2. لكل جذر: حزمة ← جرد ← توزيع (Staging للكبير) ← دمج ← بوابة ← مراجعة بشرية ← تثبيت.
3. قياس الحجم بعد التجربة: التقدير ~5,000 معنى × 1,200 حرف ≈ 12MB (الحد الأقصى النظري 15,387 بند `hissi` ≈ 37MB + ربط 50k صف ≈ 2MB + فهارس)؛ إن جاوز النمو 50MB تُشدَّد حدود الأحرف (لا يُحوَّل إلى `meaning_md` لأنه لا يوفّر مساحة).
4. التوسع بدفعات 3–5 جذور (أو جذر واحد للكبيرة) حسب `data/roots_ranked.csv`.

---

## 7. الأدوات والملفات

**جديدة:**
- `docs/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md` (المعتمدة: الصيغة، البوابة، الاستثناءات، Staging)
- `docs/plans/CONTEXTUAL_MEANING_PLAN.md` (هذا الملف)
- `scripts/migrate_root_senses.py` (الجداول الثلاثة + الفهارس + نسخة احتياطية + بصمة `root_ai_summary`)
- `scripts/build_sense_bundle.py` (حزمة الجذر + اقتطاع تفسير ابن عاشور + المواضع بـ `word_ayah_id`)
- `scripts/merge_sense_parts.py` (دمج أجزاء Staging والتحقق منها)
- `scripts/gate_sense.py` (البوابة أعلاه، يستورد `gate_rules.py`)
- `scripts/apply_sense_payload.py` (تطبيق ذرّي + أرشفة + حماية البصمة)
- `scripts/audit_senses.py` (التغطية، الفجوات، الحجم، الاستثناءات)
- `scripts/build_sense_queue.py` (ترتيب الدفعات من `data/roots_ranked.csv`)

**معدَّلة:**
- `docs/DATABASE.md` (الجداول الثلاثة + الأعداد + استعلامات)
- `data/db-manifest.json` (رقم الإصدار وملاحظات الإصدار عند النشر)
- `README.md` / `docs/README.md` (الإحصائيات عند الاكتمال)

**غير معدَّلة إطلاقاً:**
- `root_ai_summary` وجميع الجداول القائمة.

**أصول البيانات:**
- `data/sense_work/<الجذر>/inventory.json` و`parts/part-NN.json` (عمل غير متتبع)
- `data/senses/<الحرف>/<الجذر>.json` (الحمولات المقبولة)
- `data/review/senses/<الجذر>.json` (المرفوضات)

---

## 8. خطوات التنفيذ (Checklist)

- [ ] 1. كتابة `docs/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md` وفق §5–§6.
- [ ] 2. نسخة احتياطية من `data/quran_words.db` + تسجيل بصمة `root_ai_summary` في `data/backups/`.
- [ ] 3. `scripts/migrate_root_senses.py`: إنشاء `root_senses` و`root_sense_ayat` و`root_sense_exceptions` وفهارسها (idempotent).
- [ ] 4. `scripts/build_sense_bundle.py` على `سبب` (حزمة + مقتطفات تفسير بنوافذ).
- [ ] 5. توليد جرد `سبب` والمواضع وتوزيعها، ثم `definition/old_example/development`.
- [ ] 6. `scripts/gate_sense.py` + `scripts/apply_sense_payload.py` واختبارهما على `سبب`، والتحقق من بصمة `root_ai_summary` والحجم.
- [ ] 7. `scripts/merge_sense_parts.py` اختبار Staging على `قول` (أجزاء بحدود الآية) والتحقق من التغطية الكاملة.
- [ ] 8. تجربة باقي الجذور الخمسة (رحم، قول، أخذ، ضرب) + قياس الحجم.
- [ ] 9. `scripts/audit_senses.py` + `scripts/build_sense_queue.py` وبدء الدفعات الأكبر.
- [ ] 10. تحديث التوثيق وإصدار القاعدة الجديد.

---

## 9. التحقق (Verification)

```sql
-- 1) التغطية مع الاستثناءات: لكل جذر total = assigned + exceptions، بلا تكرار
SELECT r.root, COUNT(*) AS total,
       (SELECT COUNT(*) FROM root_sense_ayat l JOIN root_senses s ON s.id=l.sense_id WHERE s.root_id=r.id) AS assigned,
       (SELECT COUNT(*) FROM root_sense_exceptions e WHERE e.root_id=r.id) AS excluded
FROM word_morphology m JOIN roots r ON r.id=m.root_id
GROUP BY r.id
HAVING total <> assigned + excluded;

-- 2) لا موضع في senses و exceptions معاً
SELECT COUNT(*) FROM root_sense_ayat l JOIN root_senses s ON s.id=l.sense_id
JOIN root_sense_exceptions e ON e.word_ayah_id=l.word_ayah_id WHERE e.root_id<>s.root_id;

-- 3) كل معنى له مواضع
SELECT s.id FROM root_senses s LEFT JOIN root_sense_ayat l ON l.sense_id=s.id
GROUP BY s.id HAVING COUNT(l.word_ayah_id)=0;

-- 4) اتساق الجذر بين الربط والصرف
SELECT COUNT(*) FROM root_sense_ayat l JOIN root_senses s ON s.id=l.sense_id
JOIN word_morphology m ON m.word_ayah_id=l.word_ayah_id WHERE m.root_id<>s.root_id;

-- 5) حدود الطول
SELECT r.root, s.sense_no FROM root_senses s JOIN roots r ON r.id=s.root_id
WHERE LENGTH(s.definition) NOT BETWEEN 80 AND 1500
   OR LENGTH(s.development) NOT BETWEEN 100 AND 2000
   OR LENGTH(COALESCE(s.old_example,'')) > 800;

-- 6) توزيع origin_basis
SELECT origin_basis, COUNT(*) FROM root_senses GROUP BY origin_basis;
```

- فحص بصمة `root_ai_summary` قبل/بعد كل دفعة = مطابقة.
- `PRAGMA foreign_key_check;` = فارغ بعد كل تطبيق.
- `gate_sense.py` = PASS لكل حمولة.
- `data/senses/...` أرشيف مطابق للحمولات المطبَّقة.
- مقارنة حجم الملف قبل/بعد الخمسة جذور.

---

## 10. المخاطر والحدود المعروفة

- **27,462 كلمة بلا `root_id`** (حروف، ضمائر، أسماء إشارة...) خارج نطاق الطبقة بطبيعتها.
- **300 جذراً (18.3%) بلا عدد أصول صريح في `hissi`** (292 منها بلا أي عبارة عدد): تُعالج بـ `origin_basis='audited_inference'` وراية تحذير ومراجعة بشرية؛ لا تُعدَّل `root_ai_summary`.
- **أرشيف ناقص:** 255 جذراً بلا المفردات و1,355 بلا الفروق؛ تُحذف الاستشهادات الغائبة بصمت.
- **التفسير:** نصوص `ibn_ashur_tafsir` ضخمة (حتى 58,527 حرفاً للآية) → نوافذ اقتطاع إلزامية؛ وفقدان سياق خارج النافذة خطر يُخفَّف بمراجعة بشرية.
- **الكلمات المركّبة:** موضع واحد `يَبْنَؤُمَّ` (20:94:2) له جذران في `segments` و`root_id` واحد (بنى)؛ الجذر الثاني `أمم` غير ممثَّل في `word_morphology` لهذا الموضع، خارج النطاق.
- **الأعلام:** 3,016 موضع PN له `root_id` (26 جذراً) معظمها أسماء ذات أصل عربي/معجمي، و895 بلا `root_id` (أنبياء وأعلام أعجمية) خارج النطاق؛ أي علم لا ينسقه أصل من `hissi` يُدرج في `root_sense_exceptions` بدليل.
- **أخطاء الصرف:** لا تُجبر البوابة على تلفيق معنى؛ `morphology_anomaly` في `exceptions` مع ملاحظة ومراجعة بشرية.
- **حجم القاعدة:** يُضبط بحدود الأحرف وقياس فعلي؛ لا تُتخذ عتبة 50MB كمبرر لتغيير شكل التخزين.

---

## 11. خارج النطاق (مؤجَّل)

- ربط الطبقة بـ API Django (`backend/roots/models.py` + serializers/views) والواجهة في Next.js: مؤجَّل حتى اكتمال المحتوى.
- ربط الجذور الثانوية داخل الكلمات المركّبة (`segments`) كطبقة مستقلة.
- الكلمات التي `root_id IS NULL`.
