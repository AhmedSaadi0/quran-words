# مجلد المراجعة البشرية

هذا المجلد يستقبل بطاقات الجذور التي فشلت في البوابة أو تحتاج نظرًا بشريًا. وجود بطاقة هنا **لا يعني** قبولًا ولا رفضًا؛ إنه تفريغ حالة للمراجعة.

## القواعد

1. لا تُكتب في قاعدة البيانات من هذا المجلد. التثبيت يتم فقط عبر:
   - `scripts/apply_audited_payload.py` لحمولة كاملة مدققة، أو
   - `build/dsf41/apply_batch.py` لدفعة في معاملة واحدة، أو
   - `scripts/apply_targeted_fix.py` لرقعة موجّهة.
2. كل بطاقة تُحفظ باسم `<الجذر>.json` وتحتوي الحمولة النشطة الستة (`hissi`, `tatawwur`, `furuq` + `*_refs`) والرايات والبيانات الوصفية، مع `payload_sha256` و`gate_version`.
3. الحمولة المقبولة يجب أن تمر:
   ```bash
   python3 scripts/gate_root.py <payload.json> <root> --strict --no-review
   ```
4. النموذج يبقى `DS4.1F/M-V3.0-beta` حتى توقيع بشري موثق وفق §9. لا ترقية جماعية إلى `3.0` نهائي قبل التوقيع. الدفعات التجريبية تُثبّت بهوية `beta`، ويُسجّل `review_status=pending-human-signoff` في أرشيف الجذر.

## المجلد المجمّد

`data/review_frozen_2026-11-10/` يحتوي 864 بطاقة قديمة جُمّدت في المرحلة 0. هذه بطاقات تاريخية لا تُستخدم كقرارات مراجعة، ولا تُعاد إلى `data/review/` آليًا.

## دورة العمل

```text
مرشح (dryrun أو payload)
  → بوابة صارمة
  → PASS: تثبيت beta + سجل changelog + review_status=pending
  → FAIL: بطاقة في data/review/ + رايات محددة
  → مراجعة بشرية
  → توقيع §10 وترقية النموذج عند الاعتماد
```

## أدوات مساعدة

```bash
# حفظ بطاقة فاشلة
python3 scripts/save_for_review.py <payload.json> <root>

# تشغيل رقعة موجّهة دون كتابة
python3 scripts/apply_targeted_fix.py <root> <patch.json> --dry-run

# تدقيق الجذر الحالي
python3 scripts/gate_root.py <payload.json> <root> --strict --no-review
```
