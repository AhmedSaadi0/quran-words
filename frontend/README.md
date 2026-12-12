# الواجهة — Next.js 16

واجهة عربية RTL لتصفح الجذور والكلمات والسور، مبنية بـ **Next.js 16 + Tailwind 4** وتستهلك Django API.

## التشغيل

```bash
npm install
npm run dev
```

افتح `http://localhost:3000`. تحتاج خادم Django على `http://localhost:8000` (أو اضبط `NEXT_PUBLIC_API_URL` في `.env.local`).

```bash
npm run build   # بناء الإنتاج
npm start       # تشغيل الإنتاج
npm run lint    # فحص الكود
```

## التوثيق

- [التثبيت والتشغيل الكامل](../docs/INSTALL.md)
- [هيكل المشروع والمسارات](../docs/PROJECT_STRUCTURE.md)
- [دليل الواجهة](AGENT.md)
