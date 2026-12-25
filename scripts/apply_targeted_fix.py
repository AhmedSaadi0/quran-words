#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تطبيق إصلاح موجّه على جذر واحد (منهجية 3.0 §10).

الاستعمال:
    python3 scripts/apply_targeted_fix.py <root> <patch.json> [--dry-run] [--note TEXT] [--keep-model] [--model M]

ملف الرقعة (JSON) يقبل المفاتيح الاختيارية التالية فقط:
    hissi_first_line        استبدال أول سطر غير فارغ في الحسي (الإصلاح الأكثر شيوعًا)
    hissi | tatawwur | furuq
                            استبدال كامل لقسم نشط
    remove_template_phrases صحيح/خطأ: حذف عبارات القوالب المعروفة من النصوص (افتراضي خطأ)
    note                    ملاحظة تدقيق تُسجَّل في الأرشيف وسجل التغيير

الحراسات:
  1) لا يكتب إلا بعد نجاح البوابة الصارمة (لا راية مانعة) وفحص القوالب.
  2) يعيد حساب *_refs النشطة من الأقواس في النص، فلا تبقى مراجع قديمة.
  3) UPDATE في معاملة واحدة على الأعمدة النشطة وحدها، وrowcount==1 وإلا rollback.
  4) النموذج يُحدَّد بـ --model أو يبقى كما هو مع --keep-model.
  5) يسجّل كل تطبيق في data/audit/changelog.jsonl وفي أرشيف الجذر.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
CHANGELOG = BASE / "data" / "audit" / "changelog.jsonl"
DRYRUN = BASE / "data" / "audit" / "dryrun"
sys.path.insert(0, str(BASE / "scripts"))
import gate_root  # noqa: E402
from safe_paths import TMP_BASES, safe_input_path  # noqa: E402

TXT = gate_root.SECTIONS
REF = list(gate_root.REF_OF.values())
REF_OF = gate_root.REF_OF
PATCH_KEYS = set(TXT) | {"hissi_first_line", "remove_template_phrases", "note"}
DEFAULT_MODEL = "v3-methodology/3.0"
FIX_LABEL_TAIL = re.compile(r"^[TRBEA](?:\d+)?(?:\+(?:MC|CL|NA|X7|STD))*$")
N = gate_root.normalize_ar


def canon(payload):
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def refs_from(text):
    seen = []
    for m in re.findall(r"\[(.*?)\]", text or ""):
        m = m.strip()
        if m and m not in seen:
            seen.append(m)
    return seen


def current_payload(con, root):
    row = con.execute(
        "SELECT r.root, r.occurrences_count, s.* "
        "FROM root_ai_summary s JOIN roots r ON r.id=s.root_id WHERE r.root=?",
        (root,),
    ).fetchone()
    if not row:
        return None, None
    d = {k: (row[k] or "") for k in TXT}
    for k in REF:
        try:
            d[k] = json.loads(row[k]) if row[k] else []
        except Exception:
            d[k] = []
    return d, row


def remove_phrases(text):
    out = text or ""
    phrases = list(gate_root.TEMPLATE_PHRASES) + [gate_root.KALIMA_PHRASE]
    for phrase in phrases:
        # إزالة العبارة مع فاصلها العربي المجاور إن وُجد.
        out = re.sub(r"[،؛]?\s*" + re.escape(phrase) + r"\s*[،؛]?", " ", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def apply_patch(payload, patch):
    d = {k: payload[k] for k in TXT}
    refs = {k: list(payload[k]) for k in REF}
    changed = []

    if "hissi" in patch:
        d["hissi"] = patch["hissi"]
        changed.append("hissi")
    if "hissi_first_line" in patch:
        lines = (d["hissi"] or "").splitlines()
        idx = next((i for i, ln in enumerate(lines) if ln.strip()), None)
        if idx is None:
            raise ValueError("hissi فارغ: لا يمكن استبدال السطر الأول")
        lines[idx] = patch["hissi_first_line"].strip()
        d["hissi"] = "\n".join(lines)
        changed.append("hissi_first_line")
    for key in ("tatawwur", "furuq"):
        if key in patch:
            d[key] = patch[key]
            changed.append(key)

    if patch.get("remove_template_phrases"):
        for key in TXT:
            d[key] = remove_phrases(d[key])
        changed.append("remove_template_phrases")

    for key in TXT:
        refs[REF_OF[key]] = refs_from(d[key])
    return {**d, **refs}, changed


def record_audit(root, note, model):
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0] if cands else None
    if not p:
        print("WARN archive not found, audit not recorded", flush=True)
        return
    try:
        doc = json.load(open(p, encoding="utf-8-sig"))
        doc["methodology"] = "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md/3.0"
        doc["audited_under"] = "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md/3.0"
        doc["audited_at"] = date.today().isoformat()
        doc["audit_model"] = model
        tail = (model or "").rsplit("/", 1)[-1]
        if tail != model and FIX_LABEL_TAIL.match(tail):
            doc["audit_fix_type"] = tail
        doc["audit_note"] = note or "إصلاح موجّه آلي؛ بانتظار مراجعة بشرية وتوقيع §10."
        doc["review_status"] = "pending-human-signoff"
        json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("AUDIT-RECORDED %s" % p, flush=True)
    except Exception as e:  # noqa: BLE001
        print("WARN audit record failed: %s" % e, flush=True)


def append_changelog(entry):
    CHANGELOG.parent.mkdir(parents=True, exist_ok=True)
    with open(CHANGELOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description="تطبيق إصلاح موجّه على جذر واحد")
    ap.add_argument("root")
    ap.add_argument("patch")
    ap.add_argument("--dry-run", action="store_true", help="لا يكتب في القاعدة")
    ap.add_argument("--note", default="", help="ملاحظة إضافية للتدقيق")
    ap.add_argument("--keep-model", action="store_true", help="لا يغيّر model الحالي")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="هوية النموذج المدقِّق")
    args = ap.parse_args()

    patch_path = safe_input_path(args.patch, bases=TMP_BASES)
    with open(patch_path, encoding="utf-8-sig") as fh:
        patch = json.load(fh)
    if not isinstance(patch, dict):
        print("REFUSED patch must be a JSON object", flush=True)
        return 2
    extra = set(patch) - PATCH_KEYS
    if extra:
        print("REFUSED unknown patch keys: %s" % sorted(extra), flush=True)
        return 2

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    payload, row = current_payload(con, args.root)
    if not payload:
        print("REFUSED no such root: %s" % args.root, flush=True)
        return 2

    before_flags = gate_root.gate_payload(payload, args.root, strict=True)
    try:
        candidate, changed = apply_patch(payload, patch)
    except ValueError as e:
        print("REFUSED %s" % e, flush=True)
        return 2
    if not changed:
        print("REFUSED patch changes nothing", flush=True)
        return 2

    flags = gate_root.gate_payload(candidate, args.root, strict=True)
    warnings = gate_root.warning_flags(flags)
    blocking = gate_root.blocking_flags(flags)
    print(
        "ROOT %s id=%s occ=%s" % (args.root, row["root_id"], row["occurrences_count"]),
        flush=True,
    )
    print("CHANGED %s" % ",".join(changed), flush=True)
    print("BEFORE %s" % (before_flags or ["PASS"]), flush=True)
    print("AFTER  %s" % (flags or ["PASS"]), flush=True)

    if blocking:
        DRYRUN.mkdir(parents=True, exist_ok=True)
        fail_path = DRYRUN / (args.root + ".failed.json")
        json.dump(
            candidate,
            open(fail_path, "w", encoding="utf-8"),
            ensure_ascii=False,
            indent=1,
        )
        print("REFUSED gate FAIL; candidate saved %s" % fail_path, flush=True)
        return 1

    DRYRUN.mkdir(parents=True, exist_ok=True)
    candidate_path = DRYRUN / (args.root + ".json")
    json.dump(
        candidate,
        open(candidate_path, "w", encoding="utf-8"),
        ensure_ascii=False,
        indent=1,
    )
    print("CANDIDATE %s" % candidate_path, flush=True)
    if warnings:
        print("WARN (non-blocking) %s" % warnings, flush=True)

    if args.dry_run:
        print("DRY-RUN PASS; database unchanged", flush=True)
        return 0

    model = row["model"] if args.keep_model else args.model
    gen_at = date.today().isoformat()
    note = patch.get("note") or args.note

    con.execute("BEGIN")
    cur = con.execute(
        "UPDATE root_ai_summary SET hissi=?, tatawwur=?, furuq=?, "
        "hissi_refs=?, tatawwur_refs=?, furuq_refs=?, "
        "model=?, generated_at=? WHERE root_id=?",
        (
            candidate["hissi"],
            candidate["tatawwur"],
            candidate["furuq"],
            json.dumps(candidate["hissi_refs"], ensure_ascii=False),
            json.dumps(candidate["tatawwur_refs"], ensure_ascii=False),
            json.dumps(candidate["furuq_refs"], ensure_ascii=False),
            model,
            gen_at,
            row["root_id"],
        ),
    )
    if cur.rowcount != 1:
        con.rollback()
        print("REFUSED rowcount != 1, rolled back", flush=True)
        return 1
    con.commit()

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "action": "targeted-fix",
        "root": args.root,
        "root_id": row["root_id"],
        "occurrences": row["occurrences_count"],
        "patch": str(patch_path),
        "changed": changed,
        "note": note,
        "model_before": row["model"],
        "model_after": model,
        "gate_flags_before": before_flags,
        "gate_flags_after": flags,
        "before_sha256": canon(payload),
        "after_sha256": canon(candidate),
    }
    append_changelog(entry)
    record_audit(args.root, note, model)
    print("APPLIED %s model=%s date=%s" % (args.root, model, gen_at), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
