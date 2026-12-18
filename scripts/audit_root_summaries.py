#!/usr/bin/env python3
"""تدقيق نقاوة ملخصات الجذور (model-agnostic) مقابل منهجية 3.0 §5/§9/§10.

يجمع بين:
  (أ) البوابة الفعلية scripts/gate_root.py (كما هي، دون تعديل).
  (ب) كاشف القوالب البرمجية الذي لا تطبّقه البوابة الحالية:
      - KALIMA: افتتاح السطر الأول بعبارة المقاييس المنسوخة «كلمة تدل على» (§5).
      - BOILER: حشو §6 GENERIC-BOILERPLATE (وقوعه العيني/حركة فيزيائية/...).

التصنيف النهائي (بغض النظر عن model):
  clean            : يمر بالبوابة + لا قالب.
  template_opener  : عبارة «كلمة تدل على» دون حشو §6 (إعادة صياغة السطر الأول).
  template_heavy   : حشو §6 القالبي (إعادة بناء كاملة).
ويُضاف عمود gate_pass/ gate_flags لكل جذر.

المخرجات في data/purity_audit/: audit_all.csv, nonconforming.csv, summary.json
"""
import csv
import json
import os
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import gate_root  # البوابة الفعلية دون تعديل

N = gate_root.normalize_ar
SECT = gate_root.SECTIONS
REF = list(gate_root.REF_OF.values())
TXT = SECT

# جذوع/بدايات عبارات §6 GENERIC-BOILERPLATE (مطابقة بالبداية لتحمّل تغيّر الذيل)
BOILER_STEMS = [N(x) for x in [
    "أثر حسي مشاهد",
    "حركة فيزيائية مشاهدة ملموسة",
    "موضعه المشاهد المذكور",
    "وقوعه العيني في موضعه",
    "كل ما جرى على هذا الوقوع العيني",
    "كل ما ثبت في موضعه فهو بهذا",   # يغطي «...بهذا المعنى» و«...بهذا الأصل»
]]
KALIMA = N("كلمة تدل على")


def payload(row):
    d = {k: (row[k] or "") for k in TXT}
    for k in REF:
        try:
            d[k] = json.loads(row[k]) if row[k] else []
        except Exception:
            d[k] = []
    return d


def first_line(hissi):
    lines = [ln for ln in (hissi or "").splitlines() if ln.strip()]
    return lines[0].strip() if lines else ""


def signals(d):
    fl = first_line(d["hissi"])
    nfl = N(fl)
    kalima = KALIMA in nfl
    boiler = any(s in nfl for s in BOILER_STEMS)
    return kalima, boiler, fl


def run_gate(d, root):
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
            p = f.name
        try:
            flags = gate_root.gate(p, root)
        finally:
            os.unlink(p)
        return (not gate_root.blocking_flags(flags)), flags
    except Exception as e:  # خطأ تشغيلي = مراجعة
        return False, ["AUDIT-ERROR:%s" % type(e).__name__]


def classify(gate_pass, kalima, boiler):
    if boiler:
        return "template_heavy"
    if kalima:
        return "template_opener"
    if not gate_pass:
        return "gate_only_fail"
    return "clean"


def main():
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT r.id AS root_id, r.root, r.occurrences_count, s.* "
        "FROM root_ai_summary s JOIN roots r ON r.id = s.root_id "
        "ORDER BY r.occurrences_count DESC, r.root"
    ).fetchall()

    outdir = BASE / "data" / "purity_audit"
    outdir.mkdir(parents=True, exist_ok=True)

    records = []
    cls_count = Counter()
    flag_count = Counter()
    model_purity = Counter()
    gate_pass_n = 0
    len_over_5000 = 0
    len_over_8000 = 0

    for i, row in enumerate(rows, 1):
        d = payload(row)
        kalima, boiler, fl = signals(d)
        gate_pass, flags = run_gate(d, row["root"])
        cls = classify(gate_pass, kalima, boiler)
        lens = {k: len(d[k]) for k in TXT}
        max_sec = max(lens[k] for k in SECT)
        if max_sec > 5000:
            len_over_5000 += 1
        if max_sec > 8000:
            len_over_8000 += 1
        if gate_pass:
            gate_pass_n += 1
        for fg in flags:
            flag_count[fg.split(":")[0]] += 1
        cls_count[cls] += 1
        model_purity[(row["model"], cls)] += 1
        records.append({
            "root": row["root"],
            "root_id": row["root_id"],
            "model": row["model"],
            "occurrences_count": row["occurrences_count"],
            "purity_class": cls,
            "gate_pass": int(gate_pass),
            "gate_flags": "|".join(flags),
            "kalima": int(kalima),
            "boiler": int(boiler),
            "len_hissi": lens["hissi"],
            "len_tatawwur": lens["tatawwur"],
            "len_furuq": lens["furuq"],
            "len_max_section": max_sec,
            "first_line": fl[:200],
        })
        if i % 200 == 0:
            print("...processed %d/%d" % (i, len(rows)), flush=True)

    # audit_all.csv
    cols = ["root", "root_id", "model", "occurrences_count", "purity_class", "gate_pass",
            "gate_flags", "kalima", "boiler", "len_hissi", "len_tatawwur", "len_furuq",
            "len_max_section", "first_line"]
    with open(outdir / "audit_all.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(records)

    # nonconforming.csv (كل ما ليس clean)
    bad = [r for r in records if r["purity_class"] != "clean"]
    with open(outdir / "nonconforming.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(bad)

    summary = {
        "total_roots": len(rows),
        "gate_pass": gate_pass_n,
        "gate_fail": len(rows) - gate_pass_n,
        "purity_class_counts": dict(cls_count),
        "clean": cls_count.get("clean", 0),
        "nonconforming": len(bad),
        "gate_flag_breakdown": dict(flag_count.most_common()),
        "model_x_purity": {"%s || %s" % (m, c): n for (m, c), n in model_purity.most_common()},
        "len_over_5000": len_over_5000,
        "len_over_8000": len_over_8000,
        "clean_roots": [r["root"] for r in records if r["purity_class"] == "clean"],
    }
    with open(outdir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n==== PURITY AUDIT SUMMARY ====", flush=True)
    print(json.dumps({k: v for k, v in summary.items() if k != "clean_roots"}, ensure_ascii=False, indent=2), flush=True)
    print("\nCLEAN ROOTS:", ", ".join(summary["clean_roots"]), flush=True)
    print("\nReports:", str(outdir), flush=True)


if __name__ == "__main__":
    main()