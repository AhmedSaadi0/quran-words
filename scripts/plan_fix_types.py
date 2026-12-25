#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""مخطِّط أنواع الإصلاح: يطبِّق لكل جذرٍ غير جاهزٍ وسمَ الإصلاح المناسب (3.0).

المخرجات:
  data/audit/fix_types.csv : root, root_id, occurrences, track, label, scope, modifiers, flags

نظام الوسوم (§10 من docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md):
  <base>/<TRACK>[<n>][+<modifier>...]
  base  : هوية النموذج المدقِّق عند بدء العمل (تُمرَّر بـ --base-model)
  TRACK : T إصلاح موجّه | R إعادة كتابة | B إعادة بناء | E تحرير قسم | A أرشيف
  modifiers: MC أصول متعددة | CL تطهير الحسي | NA شوائب لاتينية | X7 تصدير §7 | STD قسم بالجملة القياسية

الأقسام النشطة وحدها: hissi, tatawwur, furuq. لا يقرأ summary_ar ولا الأقسام المعطَّلة.
لا يكتب في قاعدة البيانات ولا في الأرشيف.
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import gate_root  # noqa: E402
from safe_paths import (  # noqa: E402
    TMP_BASES,
    safe_input_path,
    safe_output_dir,
    safe_output_path,
)

N = gate_root.normalize_ar
TXT = gate_root.SECTIONS

STD = "لا تتوفر مادة مستقلة لهذا القسم في المصادر المعتمدة"

BASE_MODEL = "v3-methodology/3.0"

TRACK_CODE = {
    "targeted": "T",
    "rewrite": "R",
    "rebuild": "B",
    "empty-section": "E",
    "archive": "A",
}
TRACK_AR = {
    "targeted": "إصلاح موجّه",
    "rewrite": "إعادة كتابة",
    "rebuild": "إعادة بناء",
    "empty-section": "تحرير قسم",
    "archive": "استكمال أرشيف",
}
# نمطُ نصّ المقاييس: أصولٌ متباينة ⇒ يلزم بروتوكول الأصول المتعددة (§9)
MULTI_ORIGIN_RE = re.compile(
    r"(أصلانِ|أصلان|أصلين|أصلَيْن|أصلَين|أصول\s+ثلاثة|أصول\s+أربعة"
    r"|ثلاثة\s+أصول|أربعة\s+أصول|أصلٌ?\s*آخ|أصلًا?\s+متباين|أصلانِ\s+متقارب)"
)

MOD_AR = {
    "MC": "أصلان فأكثر ⇒ بروتوكول الأصول المتعددة (إعادة تكتل المتن)",
    "CL": "تطهير الحسي من الألفاظ الطارئة أو المصادر المحظورة",
    "NA": "شوائبُ لاتينية/فنية في المتن تُفرَّغ بالمصلِّح الآلي",
    "X7": "تصدير السطر الأول مخالفًا للقاعدة 7",
    "STD": "قسم بالجملة القياسية مع وجود مادة في الأرشيف",
}
MOD_ORDER = ["MC", "CL", "NA", "X7", "STD"]


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def maqayis_text(root):
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if not p.exists():
        cands = list((BASE / "data" / "roots").rglob(root + ".json"))
        p = cands[0] if cands else None
    if not p:
        return ""
    try:
        doc = json.load(open(p, encoding="utf-8-sig"))
    except Exception:
        return ""
    maq = (doc.get("sources") or {}).get("maqayis")
    if isinstance(maq, list):
        entries = maq
    elif isinstance(maq, dict):
        entries = maq.get("entries") or []
    else:
        entries = []
    return " ".join(
        re.sub(r"\s+", " ", (e.get("text") or ""))
        for e in entries
        if isinstance(e, dict)
    )


def nonarabic(text):
    """هل في متن الجذر محارفُ غيرُ عربية (لاتينية/فنية)؟"""
    return bool(gate_root.find_nonarabic(text or ""))


def multi_origin(root):
    """هل ينصّ المقاييس على أكثر من أصلٍ متباين؟ (§9 Multi-Core)"""
    return bool(MULTI_ORIGIN_RE.search(maqayis_text(root)))


def main():
    ap = argparse.ArgumentParser(description="تخطيط وسوم الإصلاح")
    ap.add_argument("--out", default=str(BASE / "data" / "audit"), help="مجلد المخرجات")
    ap.add_argument(
        "--audit-csv", default="", help="CSV التدقيق (المصدر الوحيد لتصنيف المسار)"
    )
    ap.add_argument(
        "--base-model", default=BASE_MODEL, help="هوية النموذج المدقِّق في الوسم"
    )
    args = ap.parse_args()
    try:
        out = safe_output_dir(args.out, bases=TMP_BASES)
    except ValueError as exc:
        print("REFUSED output path: %s" % exc, flush=True)
        return 2
    out.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(f"file:{BASE / 'data' / 'quran_words.db'}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT r.root, r.id AS root_id, r.occurrences_count, s.* "
        "FROM root_ai_summary s JOIN roots r ON r.id = s.root_id "
        "ORDER BY r.occurrences_count DESC, r.root"
    ).fetchall()

    # المصدر الوحيد لتصنيف المسار: CSV التدقيق (§ audit_root_quality.py)
    audit_csv_arg = args.audit_csv or str(out / "roots_quality.csv")
    try:
        audit_csv = safe_input_path(audit_csv_arg, bases=TMP_BASES)
    except ValueError as exc:
        print(
            "ERROR: لا يوجد %s — شغّل audit_root_quality.py أولًا (%s)"
            % (audit_csv_arg, exc),
            flush=True,
        )
        return 2
    audit = {}
    with open(audit_csv, encoding="utf-8-sig") as fh:
        for rec in csv.DictReader(fh):
            audit[rec["root"]] = rec

    records = []
    for row in rows:
        model = row["model"] or ""
        if "3.0" in model:
            continue  # مُدقَّق بالفعل
        rec = audit.get(row["root"])
        if rec is None:
            continue
        track = rec["track"]
        if track == "ready":
            continue  # مُدقَّق وجاهز — لا إصلاح عليه
        flags = [f for f in (rec["gate_flags"] or "").split(";") if f]
        flset = {f.split(":")[0] for f in flags}
        d = {k: (row[k] or "") for k in TXT}
        body = "\n".join([ln for ln in d["hissi"].split("\n") if ln.strip()][1:])

        code = TRACK_CODE.get(track, "?")
        label = (
            "%s/%s" % (args.base_model, code)
            if code != "?"
            else "%s/?" % args.base_model
        )

        mods = []
        if multi_origin(row["root"]):
            mods.append("MC")
        if flset & {"HISSI-IMPURITY", "HISSI-BANNED-SOURCES"}:
            mods.append("CL")
        if nonarabic(" ".join((row[k] or "") for k in TXT)):
            mods.append("NA")
        if flset & {
            "SEC7-ABSTRACTION",
            "MISSING-DIFFERENTIAL-FIRST-LINE",
            "HISSI-ISTIARA",
            "TITLE-DUPLICATION",
        }:
            mods.append("X7")
        if flset & {
            "STD-SENTENCE-UNJUSTIFIED",
            "STD-SENTENCE-NO-ARCHIVE",
            "EMPTY-SECTION",
        }:
            mods.append("STD")
        if mods:
            mods = sorted(
                set(mods), key=lambda m: MOD_ORDER.index(m) if m in MOD_ORDER else 99
            )
            label += "+" + "+".join(mods)

        scope = []
        if code in ("T", "R", "B"):
            scope.append("hissi")
        if code in ("R", "B"):
            scope.append("tatawwur")
            scope.append("furuq")
        if "MC" in mods:
            scope.append("hissi.body-cluster")
        if "CL" in mods:
            scope.append("hissi.impurity")
        if "X7" in mods:
            scope.append("hissi.L1-sec7")
        if "STD" in mods:
            scope.append("section.std")
        if code == "E":
            scope.append("furuq")
        if code == "A":
            scope.append("archive")

        records.append(
            {
                "root": row["root"],
                "root_id": row["root_id"],
                "occurrences": row["occurrences_count"],
                "track": track,
                "track_ar": TRACK_AR.get(track, track),
                "label": label,
                "scope": "+".join(dict.fromkeys(scope)),
                "modifiers": "+".join(mods),
                "hissi_body_len": len(body),
                "body_strength": rec["strength"],
                "flags": ";".join(flags),
            }
        )

    path = safe_output_path(out / "fix_types.csv", bases=TMP_BASES)
    fields = [
        "root",
        "root_id",
        "occurrences",
        "track",
        "track_ar",
        "label",
        "scope",
        "modifiers",
        "hissi_body_len",
        "body_strength",
        "flags",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(records)

    by_label = defaultdict(lambda: [0, 0])
    by_track = Counter()
    for r in records:
        by_label[r["label"]][0] += 1
        by_label[r["label"]][1] += r["occurrences"]
        by_track[r["track"]] += 1

    print("WROTE %s" % path)
    print("ROOT COUNT %d" % len(records))
    print("--- by label ---")
    for lab in sorted(by_label, key=lambda k: (-by_label[k][1], k)):
        n, o = by_label[lab]
        print("  %-34s %4d roots  %6d occ" % (lab, n, o))
    print("--- by track ---")
    for t, n in by_track.most_common():
        print("  %-14s %4d" % (t, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
