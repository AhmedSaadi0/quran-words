#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تدقيق جودة ملخصات الجذور (1642) وفق منهجية 3.0 وبوابتها.

يصنّف كل جذر إلى مسار إصلاح واحد على الأقسام النشطة الثلاثة وحدها
(`hissi`, `tatawwur`, `furuq`):
  ready          : genuine + بوابة صارمة PASS (توقيع بشري فقط)
  empty-section  : genuine + جملة قياسية غير مبررة في أحد الأقسام الثلاثة
  archive        : genuine + أرشيف مفقود
  targeted       : جسم متين + قالب/سطر أول/§7 (إصلاح موجّه)
  rewrite        : جسم متوسط + إعادة بناء الحسي
  rebuild        : جسم ضعيف + إعادة بناء كاملة

المخرجات في data/audit/:
  roots_quality.csv  : صف لكل جذر مع كل الرايات والتصنيف والموجة.
  batches_wave1.csv  : دفعات الموجة الأولى (10 جذور/دفعة، والجاهز للتحقق فقط).
  summary.json       : إحصاءات التصنيف والموجات والتغطية وفجوات الأرشيف.

لا يكتب في قاعدة البيانات ولا في الأرشيف.
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "scripts"))
import gate_root  # noqa: E402
from safe_paths import (  # noqa: E402
    TMP_BASES,
    safe_output_dir,
    safe_output_path,
)

N = gate_root.normalize_ar
TXT = gate_root.SECTIONS
REF = list(gate_root.REF_OF.values())
# §7: المحتوى الإلزامي في 3.0 (تبقى مفاتيح الأقسام المعطَّلة أرشيفًا صامتًا).
ACTIVE_ARCHIVE_KEYS = [
    "root_meanings",
    "maqayis",
    "furuq",
    "ayat",
    "ibn_ashur",
    "stats",
]
LEGACY_ARCHIVE_KEYS = [
    "umda",
    "basair",
    "nuzha",
    "damghani",
    "masadir",
    "derivatives",
    "leeds",
]
ARCHIVE_KEYS = ACTIVE_ARCHIVE_KEYS + LEGACY_ARCHIVE_KEYS
LEXICAL_KEYS = ("root_meanings", "maqayis", "furuq")
KALIMA = N("كلمة تدل على")
BOILER_MOTION = N("حركة فيزيائية مشاهدة ملموسة")
BOILER_OCCURRENCE = N("وقوعه العيني في موضعه")
TRACK_ORDER = {
    "empty-section": 0,
    "archive": 1,
    "targeted": 2,
    "rewrite": 3,
    "rebuild": 4,
    "ready": 5,
}
WAVE_LABELS = {
    1: "الموجة 1: الجذور الجوهرية وكل المحتوى الأصيل",
    2: "الموجة 2: تكرار 50–99",
    3: "الموجة 3: تكرار 10–49",
    4: "الموجة 4: تكرار 2–9",
    5: "الموجة 5: تكرار 1",
}


MATERIAL_KEYS = (
    "entries",
    "pages",
    "text",
    "definition",
    "definition_cleaned",
    "title",
    "index_entry",
    "content",
    "form_ar",
    "form",
    "count",
    "surah",
    "ayah",
    "book_name",
)


def has_material(value):
    """وجود مادة فعلية داخل أي شكل من أشكال الأرشيف (لا مجرد مفتاح فارغ)."""
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, list):
        return any(has_material(v) for v in value)
    if isinstance(value, dict):
        if not value:
            return False
        for k in MATERIAL_KEYS:
            if k in value and has_material(value[k]):
                return True
        return any(has_material(v) for v in value.values())
    return False


def archive_path(root):
    p = BASE / "data" / "roots" / root[0] / (root + ".json")
    if p.exists():
        return p
    cands = list((BASE / "data" / "roots").rglob(root + ".json"))
    return cands[0] if cands else None


def archive_info(root):
    p = archive_path(root)
    info = {
        "path": str(p) if p else "",
        "status": "missing",
        "source_count": 0,
        "has": {k: False for k in ARCHIVE_KEYS},
        "missing_keys": list(ACTIVE_ARCHIVE_KEYS),
    }
    if not p:
        return info
    try:
        doc = json.load(open(p, encoding="utf-8-sig"))
    except Exception:
        info["status"] = "invalid"
        return info
    sources = gate_root._archive_sources(doc)
    has = {k: has_material(sources.get(k)) for k in ARCHIVE_KEYS}
    count = sum(has[k] for k in ACTIVE_ARCHIVE_KEYS)
    lexical = any(has[k] for k in LEXICAL_KEYS)
    if not lexical:
        status = "placeholder"
    elif has["ayat"] and (has["root_meanings"] or has["maqayis"]) and count >= 4:
        status = "ok"
    else:
        status = "partial"
    info.update(
        status=status,
        source_count=count,
        has=has,
        missing_keys=[k for k in ACTIVE_ARCHIVE_KEYS if not has[k]],
    )
    return info


def paragraphs(text):
    return [p for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]


def heads(text):
    return len(re.findall(r"^- \*\*", text or "", re.M))


def cites(text):
    return len(re.findall(r"\[[^\]]+\]", text or ""))


# محارف مسموحة خارج العربية (أرقام وترقيم وعلامات) — ما عداه شائبةٌ (§10)
_ALLOWED_OUTSIDE = set(
    " \t\n\r،؛؟!«»()[]{}:;.,-–—_=+*&%$#@/\\|\"'`~^<>…﴿﴾ٰ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"
)


def non_arabic_artifacts(text):
    """محارفُ غيرِ عربية (لاتينية أو صينية أو غيرها) في المتن — شائبةٌ تُمنع."""
    found = {}
    for ch in text or "":
        if ch in _ALLOWED_OUTSIDE or ch.isdigit():
            continue
        if "\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f":
            continue
        if "\ufb50" <= ch <= "\ufdff" or "\ufe70" <= ch <= "\ufeff":
            continue
        found[ch] = found.get(ch, 0) + 1
    return found


def strength(hissi):
    """قوة الجسم المادي للحسي: strong / medium / weak (نفس عتبات الخطة)."""
    length, h, c = len(hissi or ""), heads(hissi), cites(hissi)
    if length >= 600 and h >= 4 and c >= 5:
        return "strong"
    if length >= 400 and h >= 2 and c >= 2:
        return "medium"
    return "weak"


def is_old_rich(row):
    """المحتوى الأصيل القديم: «كلمة تدل» بلا حشو الحركة/الوقوع."""
    blob = N(" ".join((row[k] or "") for k in TXT))
    return (
        KALIMA in blob and BOILER_MOTION not in blob and BOILER_OCCURRENCE not in blob
    )


def payload(row):
    d = {k: (row[k] or "") for k in TXT}
    for k in REF:
        try:
            d[k] = json.loads(row[k]) if row[k] else []
        except Exception:
            d[k] = []
    return d


def classify(row, flags, arch):
    root = row["root"]
    model = row["model"] or ""
    old = is_old_rich(row)
    # §2/§10: لا قائمة سماح مغلقة لقيم model — أي هوية تحمل «3.0» تُعد تدقيقًا 3.0.
    is_v3 = "3.0" in model
    genuine = is_v3 or old or root == "أبب"
    st = strength(row["hissi"])

    if not genuine:
        track = {"strong": "targeted", "medium": "rewrite", "weak": "rebuild"}[st]
        return track, "template-" + st, False, st

    if arch["status"] == "missing":
        track = "archive"
    elif old and not is_v3:
        # المحتوى الأصيل القديم يحتاج إصلاح سطر أول/قالب، لا إعادة بناء.
        track = "targeted"
    elif any(
        f.startswith(("EMPTY-SECTION", "STD-SENTENCE-UNJUSTIFIED")) for f in flags
    ):
        track = "empty-section"
    elif any(f.startswith("SEC7-ABSTRACTION") for f in flags):
        track = "targeted"
    else:
        track = "ready"
    return track, "genuine", True, st


def wave_of(row, genuine, threshold=100):
    if genuine:
        return 1
    occ = row["occurrences_count"]
    if occ >= threshold:
        return 1
    if occ >= 50:
        return 2
    if occ >= 10:
        return 3
    if occ >= 2:
        return 4
    return 5


def build_notes(track, arch, flags, sec7_review):
    notes = []
    if arch["status"] != "ok":
        notes.append("ARCHIVE-" + arch["status"].upper())
        if arch["missing_keys"]:
            notes.append("ARCHIVE-MISSING-KEYS:" + ",".join(arch["missing_keys"]))
    if track == "targeted" and any(f.startswith("SEC7-ABSTRACTION") for f in flags):
        notes.append("SEC7-FIX")
    for f in flags:
        if f.startswith("FABRICATED-ARCHIVE-REF"):
            notes.append(f.replace(": ", ":"))
        if f.startswith("NONARABIC"):
            notes.append(f.replace(": ", ":"))
    if sec7_review:
        notes.extend(sec7_review)
    return ";".join(dict.fromkeys(notes))


def assign_batches(records):
    """دفعات 10 جذور للموجة الأولى: البنية أولًا ثم الإصلاح الموجّه بالأولوية."""
    wave1 = [r for r in records if r["wave"] == 1]
    repair = [r for r in wave1 if r["track"] != "ready"]
    ready = [r for r in wave1 if r["track"] == "ready"]
    repair.sort(
        key=lambda r: (TRACK_ORDER.get(r["track"], 9), -r["occurrences"], r["root"])
    )
    ready.sort(key=lambda r: (-r["occurrences"], r["root"]))

    batch = 1
    for i in range(0, len(repair), 10):
        for seq, rec in enumerate(repair[i : i + 10], 1):
            rec["batch"] = batch
            rec["sequence"] = seq
            rec["work_type"] = "repair"
        batch += 1
    for seq, rec in enumerate(ready, 1):
        rec["batch"] = 0
        rec["sequence"] = seq
        rec["work_type"] = "verify"
    return wave1, batch - 1


def main():
    ap = argparse.ArgumentParser(
        description="تدقيق جودة ملخصات الجذور وبناء موجات الإصلاح"
    )
    ap.add_argument("--out", default=str(BASE / "data" / "audit"), help="مجلد المخرجات")
    ap.add_argument(
        "--wave1-threshold",
        type=int,
        default=100,
        help="حد التكرار لدخول الموجة 1 (الافتراضي 100)",
    )
    args = ap.parse_args()
    out = safe_output_dir(args.out, bases=TMP_BASES)
    out.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT r.root, r.id AS root_id, r.occurrences_count, s.* "
        "FROM root_ai_summary s JOIN roots r ON r.id = s.root_id "
        "ORDER BY r.occurrences_count DESC, r.root"
    ).fetchall()

    records = []
    track_counts = Counter()
    wave_counts = Counter()
    gate_counts = Counter()
    archive_counts = Counter()
    content_counts = Counter()
    track_roots = defaultdict(list)
    archive_gaps = []
    fabricated = []
    sec7_review_roots = []
    nonarabic_roots = []

    for rank, row in enumerate(rows, 1):
        d = payload(row)
        try:
            flags = gate_root.gate_payload(d, row["root"], strict=True)
        except Exception as e:  # noqa: BLE001 - التدقيق لا يسقط على جذر واحد
            flags = ["AUDIT-ERROR:%s" % type(e).__name__]
        blocking = gate_root.blocking_flags(flags)
        arch = archive_info(row["root"])
        sec7_review = gate_root.sec7_review_flags(d["hissi"])
        # §10: محارفُ غيرِ عربية في المتن شائبةٌ تُرفع للمراجعة
        arts = non_arabic_artifacts(" ".join((row[k] or "") for k in TXT))
        if arts:
            flags = list(flags) + ["NONARABIC:" + "".join(sorted(arts))]
        track, content_class, genuine, st = classify(row, flags, arch)
        wave = wave_of(row, genuine, args.wave1_threshold)
        rec = {
            "rank": rank,
            "root": row["root"],
            "root_id": row["root_id"],
            "occurrences": row["occurrences_count"],
            "model": row["model"] or "",
            "content_class": content_class,
            "strength": st,
            "gate_pass": not blocking,
            "gate_flags": ";".join(flags),
            "template_flags": ";".join(gate_root.check_template_phrases(d)),
            "review_flags": ";".join(sec7_review),
            "archive_status": arch["status"],
            "archive_sources": arch["source_count"],
            "has_root_meanings": int(arch["has"]["root_meanings"]),
            "has_maqayis": int(arch["has"]["maqayis"]),
            "has_ibn_ashur": int(arch["has"]["ibn_ashur"]),
            "has_furuq": int(arch["has"]["furuq"]),
            "track": track,
            "wave": wave,
            "batch": "",
            "sequence": "",
            "work_type": "",
            "priority": row["occurrences_count"],
            "notes": build_notes(track, arch, flags, sec7_review),
            "archive_path": arch["path"],
        }
        records.append(rec)
        track_counts[track] += 1
        wave_counts[wave] += 1
        content_counts[content_class] += 1
        archive_counts[arch["status"]] += 1
        track_roots[track].append(row["root"])
        for f in flags:
            gate_counts[f.split(":")[0]] += 1
        if non_arabic_artifacts(" ".join((row[k] or "") for k in TXT)):
            nonarabic_roots.append(row["root"])
        if arch["status"] != "ok":
            archive_gaps.append(
                {
                    "root": row["root"],
                    "status": arch["status"],
                    "missing_keys": arch["missing_keys"],
                    "track": track,
                }
            )
        for f in flags:
            if f.startswith("FABRICATED-ARCHIVE-REF"):
                fabricated.append({"root": row["root"], "flag": f})
        if sec7_review:
            sec7_review_roots.append({"root": row["root"], "flags": sec7_review})

    wave1, batch_count = assign_batches(records)

    # ── roots_quality.csv ──────────────────────────────────────────────
    quality_path = safe_output_path(out / "roots_quality.csv", bases=TMP_BASES)
    qfields = [
        "rank",
        "root",
        "root_id",
        "occurrences",
        "model",
        "content_class",
        "strength",
        "gate_pass",
        "gate_flags",
        "template_flags",
        "review_flags",
        "archive_status",
        "archive_sources",
        "has_root_meanings",
        "has_maqayis",
        "has_ibn_ashur",
        "has_furuq",
        "track",
        "wave",
        "batch",
        "sequence",
        "work_type",
        "priority",
        "notes",
        "archive_path",
    ]
    with open(quality_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=qfields, extrasaction="ignore")
        w.writeheader()
        w.writerows(records)

    # ── batches_wave1.csv ──────────────────────────────────────────────
    batch_path = safe_output_path(out / "batches_wave1.csv", bases=TMP_BASES)
    bfields = [
        "batch",
        "sequence",
        "root",
        "root_id",
        "occurrences",
        "track",
        "work_type",
        "content_class",
        "strength",
        "archive_status",
        "gate_flags",
        "notes",
        "archive_path",
    ]
    wave1_sorted = sorted(wave1, key=lambda r: (r["batch"], r["sequence"]))
    with open(batch_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=bfields, extrasaction="ignore")
        w.writeheader()
        w.writerows(wave1_sorted)

    total_occ = sum(r["occurrences"] for r in records)
    wave_stats = []
    for wave in range(1, 6):
        sel = [r for r in records if r["wave"] == wave]
        occ = sum(r["occurrences"] for r in sel)
        wave_stats.append(
            {
                "wave": wave,
                "label": WAVE_LABELS[wave],
                "roots": len(sel),
                "occurrences": occ,
                "coverage_pct": round(100 * occ / total_occ, 2) if total_occ else 0,
                "tracks": dict(Counter(r["track"] for r in sel)),
            }
        )
    cumulative = 0
    for item in wave_stats:
        cumulative += item["occurrences"]
        item["cumulative_pct"] = (
            round(100 * cumulative / total_occ, 2) if total_occ else 0
        )

    repair_wave1 = [r for r in wave1 if r["work_type"] == "repair"]
    verify_wave1 = [r for r in wave1 if r["work_type"] == "verify"]
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "db": str(BASE / "data" / "quran_words.db"),
        "methodology": "docs/ROOT_SUMMARY_METHODOLOGY_v3.0.md",
        "gate": "scripts/gate_root.py (strict)",
        "total_roots": len(records),
        "total_occurrences": total_occ,
        "content_class": dict(content_counts),
        "tracks": dict(track_counts),
        "track_roots": {k: sorted(v) for k, v in track_roots.items()},
        "waves": wave_stats,
        "wave1": {
            "roots": len(wave1),
            "repair_roots": len(repair_wave1),
            "verify_roots": len(verify_wave1),
            "batches": batch_count,
            "batch_size": 10,
            "coverage_pct": wave_stats[0]["coverage_pct"],
            "cumulative_pct": wave_stats[0]["cumulative_pct"],
        },
        "gate_flags": dict(gate_counts),
        "archive_status": dict(archive_counts),
        "archive_gaps": archive_gaps,
        "fabricated_archive_refs": fabricated,
        "sec7_review": sec7_review_roots,
        "nonarabic_roots": sorted(nonarabic_roots),
        "ready_roots": sorted(track_roots["ready"]),
        "empty_section_roots": sorted(track_roots["empty-section"]),
        "archive_track_roots": sorted(track_roots["archive"]),
    }
    summary_path = safe_output_path(out / "summary.json", bases=TMP_BASES)
    with open(summary_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print("WROTE %s" % quality_path)
    print("WROTE %s" % batch_path)
    print("WROTE %s" % summary_path)
    print("TOTAL %d roots / %d occurrences" % (len(records), total_occ))
    print("TRACKS %s" % dict(track_counts))
    print(
        "WAVE1 %d roots (%d repair + %d verify), %d batches, coverage %.2f%%"
        % (
            len(wave1),
            len(repair_wave1),
            len(verify_wave1),
            batch_count,
            wave_stats[0]["coverage_pct"],
        )
    )
    for item in wave_stats:
        print(
            "WAVE %d: %4d roots, %6d occ, %.2f%% (cumulative %.2f%%)"
            % (
                item["wave"],
                item["roots"],
                item["occurrences"],
                item["coverage_pct"],
                item["cumulative_pct"],
            )
        )
    print("ARCHIVE %s" % dict(archive_counts))
    print("GATE %s" % dict(gate_counts))
    print(
        "NONARABIC roots: %d %s" % (len(nonarabic_roots), sorted(nonarabic_roots)[:12])
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
