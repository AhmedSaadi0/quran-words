# Quran Words — قاعدة بيانات كلمات القرآن الكريم

<p align="center">
  <a href="https://github.com/AhmedSaadi0/quran-words"><img src="https://img.shields.io/github/repo-size/AhmedSaadi0/quran-words?label=%D8%AD%D8%AC%D9%85%20%D8%A7%D9%84%D9%83%D9%88%D8%AF&color=0e75b6" alt="repo size"></a>
  <a href="https://github.com/AhmedSaadi0/quran-words/releases"><img src="https://img.shields.io/badge/DB-v5-blue" alt="database"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license"></a>
  <a href="https://www.python.org"><img src="https://img.shields.io/badge/python-%3E%3D3.12-3776AB" alt="python"></a>
  <a href="https://nextjs.org"><img src="https://img.shields.io/badge/next.js-16-black" alt="nextjs"></a>
</p>

قاعدة بيانات احترافية ومتكاملة لجميع كلمات القرآن الكريم — من النص العثماني إلى التحليل الصرفي الدقيق، مروراً بالجذور والمصادر والمشتقات والمعاني من المعاجم الكلاسيكية.

> الهدف: أن تكتب `SELECT` واحداً لتحصل على الكلمة + جذرها + مصدرها + كل مشتقاتها + معناها من لسان العرب.

> 📦 **قاعدة البيانات** تُنزّل من [**Releases**](https://github.com/AhmedSaadi0/quran-words/releases) وليست داخل Git. التعليمات الكاملة في [التثبيت والتشغيل](docs/INSTALL.md).

---

## 🔗 روابط سريعة

| | الرابط |
|---|---|
| 📱 **التطبيق على Google Play** | <https://play.google.com/store/apps/details?id=com.quranwords> |
| 🤖 **مستودع تطبيق Android** | <https://github.com/AhmedSaadi0/quran-words-android> |
| 💾 **قاعدة البيانات (Releases)** | <https://github.com/AhmedSaadi0/quran-words/releases> |
| 📜 **منهجية الملخصات الجذرية 3.0 (مؤرشفة)** | <https://github.com/AhmedSaadi0/quran-words/blob/main/docs/done/ROOT_SUMMARY_METHODOLOGY_v3.0.md> |
| 🧭 **منهجية المعنى السياقي 1.0** | <https://github.com/AhmedSaadi0/quran-words/blob/main/docs/current/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md> |

---

## 📊 إحصائيات

| العدد | الوصف |
|-------|-------|
| 114 | سورة |
| 6,236 | آية |
| 77,429 | موضع كلمة (مع التكرار) |
| 21,295 | كلمة فريدة (بالتشكيل) |
| 1,642 | جذر لغوي مدقق (QAC) |
| 9,966 | مدخل معجمي للمعاني العربية |

---

## 📚 التوثيق

| الصفحة | المحتوى |
|--------|---------|
| [التثبيت والتشغيل](docs/INSTALL.md) | المتطلبات، تنزيل القاعدة، Django، Next.js، استكشاف الأخطاء |
| [هيكل المشروع والكود](docs/PROJECT_STRUCTURE.md) | شجرة المجلدات وتطبيقات الخادم والواجهة |
| [قاعدة البيانات](docs/DATABASE.md) | المخطط، البناء من الصفر، وأمثلة SQL |
| [API](backend/README.md) | نقاط النهاية وأمثلة curl |
| [منهجية المعنى السياقي 1.0](docs/current/CONTEXTUAL_SENSE_METHODOLOGY_v1.0.md) | طبقة المعنى السياقي: النموذج والصيغة والبوابة |
| [المنهجية 3.0 (مؤرشفة)](docs/done/ROOT_SUMMARY_METHODOLOGY_v3.0.md) | نموذج البيانات وقواعد الصياغة وبوابات الجودة |
| [المصادر والتراخيص](docs/SOURCES_AND_LICENSES.md) | الببليوغرافيا الكاملة وتراخيص البيانات |
| [خريطة المصادر](docs/SOURCES_MAP.md) | توزّع النصوص الخام في المستودع |
| [خطة الموقع (مؤرشفة)](docs/done/WEBSITE_PLAN.md) | تصور الموقع والاستضافة |
| [الخطط](docs/plans/) | الخطط الجارية والمنتهية |
| [فهرس التوثيق الكامل](docs/README.md) | كل صفحات التوثيق مصنفة |

---

## 🤝 المساهمة والترخيص

المساهمات مرحّب بها عبر Pull Requests. الكود بترخيص **MIT** ([LICENSE](LICENSE))، والبيانات بتراخيص مصادرها الموثقة في [المصادر والتراخيص](docs/SOURCES_AND_LICENSES.md).
