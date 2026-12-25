#!/usr/bin/env python3
"""ترتيب أولويات الجذور: التردد القرآني × الصعوبة المعاصرة.

الدرجة المركبة = 60% تردد (log) + 40% صعوبة (DI/5)
DI: 5 عقدية/ملتبسة (العشرة التجريبية + الألهيات) · 4 ذات فروق/شرعية · 3 عامة · 1 سهلة نحوية.

الاستعمال:
  python3 scripts/rank_roots.py [--out data/roots_ranked.csv] [--top 500]
"""

import argparse
import csv
import json
import math
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
sys.path.insert(0, str(BASE / "scripts"))
from safe_paths import TMP_BASES, safe_output_path  # noqa: E402

PILOT = ["فتن", "قسط", "عنت", "خبث", "حرج", "ضلل", "قرأ", "عقر", "صدد", "لغو"]
THEO = [
    "أله",
    "ربب",
    "أمن",
    "كفر",
    "هدى",
    "ظلم",
    "حق",
    "عذب",
    "رحم",
    "نفس",
    "ذكر",
    "نزل",
    "علم",
    "كتب",
    "شرك",
    "نفق",
    "أثم",
    "سلط",
    "بغي",
    "عدل",
    "توحيد",
    "عبادة",
    "إيمان",
    "تقوى",
    "صلاح",
    "عقل",
    "قلب",
    "صدر",
    "هوى",
    "قنا",
    "حياة",
    "موت",
    "صدق",
    "كذب",
    "حكم",
    "طاغوت",
    "فسق",
    "شهد",
    "أمر",
]
LEGAL = [
    "صلو",
    "زك",
    "صوم",
    "حج",
    "نكح",
    "طلق",
    "رضع",
    "ولد",
    "دية",
    "حرم",
    "احل",
    "سجد",
    "ركع",
    "حد",
]
GENERIC = [
    "قول",
    "كون",
    "أتى",
    "بين",
    "شيأ",
    "يوم",
    "جعل",
    "عند",
    "غير",
    "كلل",
    "سوى",
    "دون",
    "قبل",
    "بعد",
    "حيث",
]


def load_furuq_roots():
    out = set()
    for p in (BASE / "data" / "roots").rglob("*.json"):
        try:
            d = json.load(open(p, encoding="utf-8-sig"))
        except Exception:
            continue
        if d.get("sources", {}).get("furuq"):
            out.add(d["root"])
    return out


def difficulty(root, furuq_roots):
    if root in PILOT or root in THEO:
        return 5
    if root in GENERIC:
        return 1
    if root in furuq_roots or root in LEGAL:
        return 4
    return 3


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(BASE / "data" / "roots_ranked.csv"))
    ap.add_argument("--top", type=int, default=500)
    ns = ap.parse_args()
    con = sqlite3.connect(str(DB))
    occ = {r[0]: r[1] for r in con.execute("SELECT root, occurrences_count FROM roots")}
    max_occ = max(occ.values())
    furuq_roots = load_furuq_roots()
    rows = []
    for root, o in occ.items():
        d = difficulty(root, furuq_roots)
        score = 0.6 * (math.log10(o + 1) / math.log10(max_occ + 1)) + 0.4 * (d / 5)
        rows.append({"root": root, "occurrences": o, "DI": d, "score": round(score, 4)})
    rows.sort(key=lambda x: (-x["score"], -x["occurrences"], x["root"]))
    rows = rows[: ns.top]
    try:
        out_path = safe_output_path(ns.out, bases=TMP_BASES)
    except ValueError as exc:
        print(f"REFUSED output path: {exc}")
        return 2
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "root", "occurrences", "DI", "score"])
        for i, r in enumerate(rows, 1):
            w.writerow([i, r["root"], r["occurrences"], r["DI"], r["score"]])
    for i, r in enumerate(rows, 1):
        print(f"{i:3d} {r['root']:6s} {r['occurrences']:4d} DI{r['DI']} {r['score']}")
    print(f"WROTE {out_path} rows={len(rows)}")


if __name__ == "__main__":
    main()
