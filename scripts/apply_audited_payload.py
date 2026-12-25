#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تثبيت بطاقة مدققة بشريًا (منهجية 3.0 §10):
    apply_audited_payload.py <payload.json> <root_id> [--model <هوية-النموذج>] [--date YYYY-MM-DD] [--note ...]

الموديل (§2/§10): يُحدَّد بهويته عند بدء العمل بـ --model، ولا قائمة سماح له؛ وإن لم يُمرَّر
أُخذ آخر نموذج سُجِّلت به ترقية في القاعدة، وإلا فـ v3-methodology/3.0.
حراسات قبل الكتابة (ترفض عند أي إخفاق):
  1) مفاتيح الحمولة النشطة الستة exactly (hissi/tatawwur/furuq + *_refs).
  2) البوابة gate_root.gate_payload(..., strict=True) = PASS بلا راية مانعة.
  3) كاشف القوالب: السطر الأول للحسي خالٍ من «كلمة تدل على» وحشو §4/§5.
  4) UPDATE في معاملة واحدة على الأعمدة النشطة وحدها، root_id ثابت، rowcount==1 وإلا rollback.
بعد التثبيت: يسجّل التدقيق في أرشيف الجذر (audited_under/audited_at/audit_note/audit_fix_scope)
تحقيقًا لـ§10. لا يعدّل gate_root.py ولا أي سكربت إنتاج آخر.
"""

import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
sys.path.insert(0, str(BASE / "scripts"))
import gate_root
from safe_paths import TMP_BASES, safe_input_path  # noqa: E402

# §10: لا قائمة سماح لقيم model. تُحدَّد هوية النموذج عند بدء العمل بـ --model؛
# وإن لم تُمرَّر، يُستخدم آخر نموذج سُجِّلت به ترقية في القاعدة (§2).
# ذيل الوسم في §10 — «<المسار>[<رقم>][+<مُعدِّل>...]» — يُستخدم للتوسيم فقط، لا للمنع.
FIX_LABEL_TAIL = re.compile(r"^[TRBEA](?:\d+)?(?:\+(?:MC|CL|NA|X7|STD))*$")
KEYS = {
    "hissi",
    "tatawwur",
    "furuq",
    "hissi_refs",
    "tatawwur_refs",
    "furuq_refs",
}
N = gate_root.normalize_ar
BOILER = [
    N(x)
    for x in [
        "أثر حسي مشاهد",
        "حركة فيزيائية مشاهدة ملموسة",
        "موضعه المشاهد المذكور",
        "وقوعه العيني في موضعه",
        "كل ما جرى على هذا الوقوع العيني",
        "كل ما ثبت في موضعه فهو بهذا",
    ]
]


def last_model_used():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    row = con.execute(
        "SELECT model FROM root_ai_summary WHERE model IS NOT NULL AND TRIM(model) != '' "
        "ORDER BY generated_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    con.close()
    return row[0] if row and row[0] else "v3-methodology/3.0"


def template_flags(hissi):
    lines = [ln for ln in (hissi or "").splitlines() if ln.strip()]
    fl = lines[0] if lines else ""
    nfl = N(fl)
    f = []
    if N("كلمة تدل على") in nfl:
        f.append("TEMPLATE-KALIMA")
    if any(b in nfl for b in BOILER):
        f.append("TEMPLATE-BOILERPLATE")
    return f


def resolve_root(con, root_arg):
    if str(root_arg).isdigit():
        row = con.execute(
            "SELECT id, root FROM roots WHERE id=?", (int(root_arg),)
        ).fetchone()
    else:
        row = con.execute(
            "SELECT id, root FROM roots WHERE root=?", (root_arg,)
        ).fetchone()
    return (row[0], row[1]) if row else (None, None)


def apply_payload(
    con, payload, root_arg, model, gen_at, note="", scope="", begin=True, verbose=True
):
    """يطبّق حمولة واحدة على اتصال قائم. يعيد (ok, flags, root).

    عند begin=False يفترض المتصل أنه فتح معاملة (BEGIN IMMEDIATE) وهو المسؤول
    عن commit/rollback؛ وهذا ما يستخدمه apply_batch لضمان ذرّية الدفعة.
    """
    if set(payload) != KEYS:
        if verbose:
            print("REFUSED keys mismatch: %s" % sorted(set(payload) ^ KEYS), flush=True)
        return False, ["KEYS"], None
    root_id, root = resolve_root(con, root_arg)
    if not root_id:
        if verbose:
            print("REFUSED no such root/root_id: %s" % root_arg, flush=True)
        return False, ["NO-SUCH-ROOT"], None
    flags = gate_root.gate_payload(
        payload, root, strict=True, model=model, require_audit=True
    )
    warnings = gate_root.warning_flags(flags)
    blocking = gate_root.blocking_flags(flags)
    if verbose and warnings:
        print("WARN %s" % warnings, flush=True)
    if blocking:
        if verbose:
            print("REFUSED gate FAIL: %s" % blocking, flush=True)
        return False, blocking, root
    tf = template_flags(payload["hissi"])
    if tf:
        if verbose:
            print("REFUSED template detected: %s" % tf, flush=True)
        return False, tf, root
    if begin:
        con.execute("BEGIN")
    cur = con.execute(
        "UPDATE root_ai_summary SET hissi=?, tatawwur=?, furuq=?, "
        "hissi_refs=?, tatawwur_refs=?, furuq_refs=?, "
        "model=?, generated_at=? WHERE root_id=?",
        (
            payload["hissi"],
            payload["tatawwur"],
            payload["furuq"],
            json.dumps(payload["hissi_refs"], ensure_ascii=False),
            json.dumps(payload["tatawwur_refs"], ensure_ascii=False),
            json.dumps(payload["furuq_refs"], ensure_ascii=False),
            model,
            gen_at,
            root_id,
        ),
    )
    if cur.rowcount != 1:
        if begin:
            con.rollback()
        if verbose:
            print("REFUSED rowcount != 1, rolled back", flush=True)
        return False, ["ROWCOUNT"], root
    if begin:
        con.commit()
    return True, flags, root


def record_audit(root, model, gen_at, note="", scope="", archive_base=None):
    """يسجّل بيانات §10 في أرشيف الجذر. لا يمسّ القاعدة."""
    base = Path(archive_base) if archive_base else BASE / "data" / "roots"
    p = base / root[0] / (root + ".json")
    if not p.exists():
        cands = list(base.rglob(root + ".json"))
        p = cands[0] if cands else None
    if not p:
        print("WARN archive not found, audit not recorded", flush=True)
        return False
    try:
        d = json.load(open(p, encoding="utf-8-sig"))
        beta = "beta" in (model or "").lower()
        d["methodology"] = "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md/3.0"
        d["audited_under"] = "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md/3.0"
        d["audited_at"] = gen_at
        d["audit_model"] = model
        d["audit_note"] = note or (
            "تدقيق آلي DSF4.1؛ بانتظار توقيع بشري (§9)."
            if beta
            else "تدقيق آلي DSF4.1 (§10)."
        )
        d["audit_fix_scope"] = scope or "active-3.0"
        if beta:
            d["review_status"] = "pending-human-signoff"
        else:
            d.setdefault("review_status", "audited")
        if "/" in (model or ""):
            tail = model.rsplit("/", 1)[-1]
            if FIX_LABEL_TAIL.match(tail):
                d["audit_fix_type"] = tail
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("AUDIT-RECORDED %s" % p, flush=True)
        return True
    except Exception as e:
        print("WARN audit record failed: %s" % e, flush=True)
        return False


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: apply_audited_payload.py <payload.json> <root_id> [--model M] [--date D] [--note N]",
            flush=True,
        )
        return 2
    payload_path, root_arg = sys.argv[1], sys.argv[2]
    model = None
    gen_at = date.today().isoformat()
    note = ""
    scope = ""
    for i, a in enumerate(sys.argv):
        if a == "--model" and i + 1 < len(sys.argv):
            model = sys.argv[i + 1]
        if a == "--date" and i + 1 < len(sys.argv):
            gen_at = sys.argv[i + 1]
        if a == "--note" and i + 1 < len(sys.argv):
            note = sys.argv[i + 1]
        if a == "--scope" and i + 1 < len(sys.argv):
            scope = sys.argv[i + 1]
    if model is None:
        model = last_model_used()
        print(
            "MODEL-NOT-SPECIFIED: using last recorded audit model: %s" % model,
            flush=True,
        )
    payload_path = safe_input_path(payload_path, bases=TMP_BASES)
    with open(payload_path, encoding="utf-8-sig") as fh:
        payload = json.load(fh)
    if set(payload) != KEYS:
        print("REFUSED keys mismatch: %s" % sorted(set(payload) ^ KEYS), flush=True)
        return 2
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    ok, flags, root = apply_payload(
        con, payload, root_arg, model, gen_at, note, scope, begin=True, verbose=True
    )
    con.close()
    if not ok:
        return 1
    print("APPLIED root=%s model=%s date=%s" % (root, model, gen_at), flush=True)
    record_audit(root, model, gen_at, note, scope)
    return 0


if __name__ == "__main__":
    sys.exit(main())
