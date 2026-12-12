# التثبيت والتشغيل

دليل تشغيل المشروع كاملًا: قاعدة البيانات، خادم Django، وواجهة Next.js.

> للتعرف على بنية المشروع انظر [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md)، ولتفاصيل API انظر [`backend/README.md`](../backend/README.md).

---

## ⚙️ المتطلبات

| المكوّن | الإصدار | ملاحظة |
|---------|---------|--------|
| **Git + Git LFS** | حديث | لسحب بقية ملفات `data/` الكبيرة؛ قاعدة البيانات من **Releases** |
| **Python** | `>=3.12` (يفضّل `3.13`) | للـ backend وسكربتات البناء |
| **Node.js** | `>=20.9` | للـ frontend (Next 16.3 يتطلب 20.9+) |
| **npm / pnpm / yarn** | `npm >=10` | `npm install` هو الموصى به هنا |
| **SQLite** | `>=3.35` | القاعدة جاهزة، لا تحتاج تثبيتًا إضافيًا |

> تحقق سريع:
> ```bash
> python3 --version  # فحص بايثون
> node --version  # فحص نود
> npm --version  # فحص npm
> git lfs version  # فحص LFS
> ```

---

## 📥 الاستنساخ وتنزيل قاعدة البيانات

> **مهم:** استخدم `--depth 1` لتجنب تحميل كامل السجل (يوفّر ~800 MB من `.git` history). بقية ملفات `data/` الكبيرة تُسحب عبر `Git LFS`، أما قاعدة البيانات فتُنزّل من **Releases**.

```bash
git clone --depth 1 https://github.com/AhmedSaadi0/quran-words.git  # استنساخ سريع
cd quran-words  # دخول المشروع

git lfs pull  # سحب ~185 MB من بيانات الأدلة (roots/sources)

# نزّل quran_words.db.zip من صفحة Releases ثم:
unzip quran_words.db.zip -d data/  # فك القاعدة داخل data/

ls -lh data/quran_words.db  # تحقق DB
ls -lh data/arabic_roots.json  # تحقق المعجم
```

> **بيانات الأدلة:** `git lfs pull` يجلب `data/roots/` و`data/sources/` و`data/sources_json/*.json` و`data/umda_index.json` (~185 MB). أما `data/sources.db` فيُوزّع منفصلًا من **Releases**، وهو مطلوب فقط لإعادة بناء أرشيف الجذور.

> **قاعدة البيانات:** صفحة الإصدارات: <https://github.com/AhmedSaadi0/quran-words/releases>. نزّل أحدث `quran_words.db.zip` وضعه في `data/`.

> **لتحديث لاحقاً بعد --depth 1:**
> ```bash
> git pull --depth 1  # تحديث سريع
> git lfs pull  # سحب بقية بيانات data
> ```

---

## 🚀 البدء السريع — بدون بناء

استخدم القاعدة الجاهزة مباشرة (لا حاجة لإعادة البناء):

```bash
sqlite3 data/quran_words.db  # فتح القاعدة
sqlite> SELECT * FROM masadir WHERE root='كتب' LIMIT 5;  # مثال مصادر
sqlite> SELECT * FROM derivatives WHERE root='علم' AND is_quranic=1;  # مثال مشتقات
sqlite> .quit  # خروج

python3 -c "
import sqlite3  # استيراد
conn = sqlite3.connect('data/quran_words.db')  # اتصال
print(conn.execute(\"SELECT masdar_plain FROM masadir WHERE root='رحم' LIMIT 3\").fetchall())  # استعلام سريع
"
```

```python
import sqlite3  # استيراد
conn = sqlite3.connect("data/quran_words.db")  # اتصال
conn.execute("SELECT masdar_plain FROM masadir WHERE root='رحم'").fetchall()  # استعلام
```

---

## 🖥️ تشغيل الخلفية — Django + DRF

الخلفية تقرأ `data/quran_words.db` مباشرة كـ `managed=False` (لا إعادة إنشاء) عبر `backend/config/settings.py:68`.

### 1) إنشاء البيئة الافتراضية

```bash
python3 -m venv backend/.venv  # إنشاء البيئة

source backend/.venv/bin/activate  # تفعيل البيئة
```

### 2) تثبيت المتطلبات

```bash
pip install --upgrade pip  # ترقية pip
pip install -r backend/requirements.txt  # تثبيت المتطلبات
```

### 3) تهيئة قاعدة البيانات (جداول auth فقط)

```bash
python backend/manage.py migrate --run-syncdb  # تهيئة الجداول
```

> `backend/config/settings.py:68` يشير إلى `BASE_DIR.parent / "data" / "quran_words.db"` مع `timeout: 20`.
> `CORS_ALLOW_ALL_ORIGINS = True` و `ALLOWED_HOSTS = ["*"]` للتطوير (قيّده في الإنتاج).

### 4) تشغيل الخادم

```bash
python backend/manage.py runserver 0.0.0.0:8000 --noreload  # تشغيل الخادم
```

افتح في المتصفح أو عبر `curl`:

```bash
curl http://127.0.0.1:8000/api/stats/ | jq  # إحصائيات

curl "http://127.0.0.1:8000/api/search/?q=%D9%83%D8%AA%D8%A8" | jq  # بحث
curl "http://127.0.0.1:8000/api/masadir/?root=%D9%83%D8%AA%D8%A8" | jq  # مصادر
curl "http://127.0.0.1:8000/api/words/1/detail/" | jq  # تفاصيل كلمة
```

المتصفح: `http://127.0.0.1:8000/api/` — واجهة DRF القابلة للتصفح.

### 5) الإنتاج (اختياري)

```bash
pip install gunicorn  # تثبيت gunicorn
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60  # تشغيل إنتاجي
backend/.venv/bin/gunicorn config.wsgi:application --chdir backend --bind 0.0.0.0:8000  # إنتاج من الجذر
```

### 6) الاختبار

```bash
backend/.venv/bin/python backend/scripts/smoke_api.py --base http://127.0.0.1:8000/api  # اختبار API

# اختبار مقارنة
backend/.venv/bin/python backend/scripts/smoke_api.py --base http://127.0.0.1:8765/api \
    --save /tmp/opencode/after --compare /tmp/opencode/baseline
```

> **ملاحظة جانغو 6.1:** يتطلب `Python 3.12+`، ويفضّل `3.13` (`docs/plans/done/IMPLEMENTATION_PLAN.md`).

---

## 🌐 تشغيل الواجهة — Next.js

الواجهة مبنية بـ **Next.js 16 + Tailwind 4 + RTL كامل + خط Amiri** (`frontend/src/app/layout.tsx`).

### 1) التثبيت

```bash
cd frontend  # دخول الواجهة

npm install  # تثبيت الحزم

ls node_modules/.bin/next  # تحقق التثبيت
```

> **ملاحظة `vendor/`:** مجلد `frontend/vendor/` يحوي `next-16.3.2.tgz` و `swc` و `sharp` tarballs لتجاوز الشبكة البطيئة. على شبكة جيدة يمكنك حذف `vendor/` وإرجاع `"next": "16.3.2"` في `package.json`.

### 2) إعداد متغير البيئة (اختياري)

الواجهة تتصل بالخلفية عبر `frontend/src/lib/api.ts:6`:

```ts
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
```

```bash
echo 'NEXT_PUBLIC_API_URL=http://localhost:8000/api' > .env.local  # إعداد محلي
echo 'NEXT_PUBLIC_API_URL=https://api.example.com/api' > .env.local  # إعداد إنتاجي
```

### 3) تشغيل خادم التطوير

```bash
npm run dev  # تشغيل مطور
```

افتح `http://localhost:3000` — يجب أن ترى:
* شريط بحث كبير (`ابحث بجذر: كتب / بمصدر: كتابة / بكلمة: عَلِيم`)
* 6 بطاقات إحصائيات من `/api/stats/`
* شبكة جذور (20/صفحة)

### 4) أوامر إضافية

```bash
npm run build  # بناء الإنتاج
npm start  # تشغيل الإنتاج
npm run lint  # فحص الكود
```

> **ملاحظة Next 16:** `params` و `searchParams` هما `Promise` → `await props.params` في `page.tsx`.

---

## 🔗 التشغيل المتكامل — الخلفية + الواجهة

تحتاج نافذتين (terminal):

```bash
source backend/.venv/bin/activate  # تفعيل البيئة
python backend/manage.py runserver 0.0.0.0:8000 --noreload  # تشغيل الخادم

cd frontend  # دخول الواجهة
npm run dev  # تشغيل مطور
```

| الخدمة | الرابط الافتراضي | الصحة |
|--------|------------------|-------|
| **Django API** | `http://localhost:8000/api/` | `curl http://localhost:8000/api/stats/` |
| **Next.js Web** | `http://localhost:3000` | افتح المتصفح وابحث عن `كتب` |
| **DRF Browsable** | `http://localhost:8000/api/roots/?search=كتب` | واجهة تصفح JSON |

**تجربة سريعة متكاملة:**

1. افتح `http://localhost:3000`
2. ابحث عن `كتب` → سترى جذور/مصادر/كلمات من `GET /api/search/?q=كتب`
3. ادخل صفحة جذر `/roots/كتب` → تبويبات المعاني/المصادر/المشتقات
4. ادخل صفحة كلمة `/words/1` → تحليل صرفي + كل مواضعها
5. ادخل صفحة سورة `/surahs/1` → عرض مصحفي مع `hover` للتحليل

> إن فشل الاتصال، تأكد أن `NEXT_PUBLIC_API_URL` يشير إلى المنفذ الصحيح وأن الباكند يعمل على `8000`.

---

## ❓ استكشاف الأخطاء

| المشكلة | الحل |
|---------|------|
| `data/quran_words.db` غير موجود أو حجمه 134 byte | نزّل `quran_words.db.zip` من [Releases](https://github.com/AhmedSaadi0/quran-words/releases) وفكّه داخل `data/` |
| `port 8000 already in use` | `lsof -i :8000` ثم `kill` أو غيّر المنفذ `runserver 0.0.0.0:8001` وحدّث `NEXT_PUBLIC_API_URL` |
| `port 3000 already in use` | `lsof -i :3000` أو `npm run dev -- -p 3001` |
| `ModuleNotFoundError: No module named 'rest_framework'` | تأكد من تفعيل `.venv` و `pip install -r backend/requirements.txt` داخلها |
| `next: not found` بعد `npm install` | احذف `node_modules` و `package-lock.json` ثم `npm install` مجدداً (يقرأ `vendor/next-16.3.2.tgz`) |
| `autoreload` ينهار / `RuntimeError` | استخدم `--noreload` كما في [`backend/README.md`](../backend/README.md) |
| `CORS error` في المتصفح | تأكد أن الباكند يعمل وأن `CORS_ALLOW_ALL_ORIGINS=True` في `backend/config/settings.py:75` |
| `404 /api/...` | تأكد أن الطلب يبدأ بـ `/api/` (مُعرّف في `backend/config/urls.py:16`) |
| `npm install` بطيء جداً | طبيعي مع `vendor/` — `frontend/.npmrc:1` يضبط `fetch-timeout=600000` |
| `git clone` بطيء / كبير | استخدم `git clone --depth 1` كما في [الاستنساخ](#-الاستنساخ-وتنزيل-قاعدة-البيانات) |
