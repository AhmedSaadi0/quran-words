#!/usr/bin/env python3
"""ترحيل المستوى 2: إصلاحات منهجية آمنة من diff ليدز (إجماعية فقط).

القواعد (لا تمس إلا الصفوف القرآنية بإجماع ليدز):
  A) pattern فَعَلة + جمع تكسير + ليدز=اسم  -> 'مصدر'
  B) (اسم آلة|اسم مكان|اسم مكان/زمان) + ليدز=(اسم فاعل|اسم مفعول) -> نفس نوع ليدز
  C) (جمع تكسير/مصدر|جمع/مبالغة) + ليدز=اسم -> 'مصدر'
  D) ليدز=فعل بإجماع + مثال قرآني -> مراجعة فقط (لا تغيير)

الاستعمال: python3 scripts/migrate_leeds_level2.py [--apply]
بدون --apply: تقرير جاف فقط. مع --apply: نسخ احتياطي إجباري + تنفيذ.
"""

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DIFF = Path("/tmp/opencode/leeds_diff.json")
# ضمائر متصلة في آخر الصيغة: شاهد مضاف/فعلي لا يصلح للتعميم الآلي
PRON_TAIL = re.compile(r"(هُ|هِ|هَا|هُم|هُن|كَ|كِ|كُم|كُن|نَا|هُمَا|كُمَا|ي)$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ns = ap.parse_args()
    if not DIFF.exists():
        sys.exit("شغّل reconcile أولًا: --full --out " + str(DIFF))
    d = json.load(open(DIFF, encoding="utf-8"))["derivatives"]
    plans = []  # (id, form, root, old, new, reason)
    review = []  # D + غامض
    for r in d:
        if not (r.get("quranic") and r.get("leeds")):
            continue
        votes = r.get("leeds_dist", {})
        if len(votes) != 1:
            continue
        only = r["leeds"]
        dt, pat = r["dtype"], r["pattern"]
        if PRON_TAIL.search((r["form"] or "").replace("ٌ", "").replace("ً", "")):
            review.append((r["id"], r["form"], r["root"], dt, "E: صيغة متصلة بضمير"))
            continue
        if pat == "فَعَلة" and dt == "جمع تكسير" and only == "اسم":
            plans.append(
                (r["id"], r["form"], r["root"], dt, "مصدر", "A: فعلة+إجماع اسم")
            )
        elif dt in ("اسم آلة", "اسم مكان", "اسم مكان/زمان") and only in (
            "اسم فاعل",
            "اسم مفعول",
        ):
            plans.append(
                (r["id"], r["form"], r["root"], dt, only, "B: ليدز فاعل/مفعول")
            )
        elif dt in ("جمع تكسير/مصدر", "جمع/مبالغة") and only == "اسم":
            plans.append(
                (r["id"], r["form"], r["root"], dt, "مصدر", "C: هجين+إجماع اسم")
            )
        elif only == "فعل":
            review.append(
                (r["id"], r["form"], r["root"], dt, "D: شاهد فعلي لصيغة اسمية")
            )
    print(f"planned UPDATES: {len(plans)} | review-only: {len(review)}")
    for p in plans[:30]:
        print(f"  {p[2]} {p[1]}: {p[3]} -> {p[4]} ({p[5]})")
    if len(plans) > 30:
        print(f"  ... +{len(plans) - 30}")
    if not ns.apply:
        print("DRY-RUN (أضف --apply للتنفيذ)")
        return
    bak = BASE / "data" / "backups"
    bak.mkdir(exist_ok=True)
    bp = bak / f"quran_words.pre_level2_{time.strftime('%Y%m%d_%H%M%S')}.db"
    import shutil

    shutil.copy(str(BASE / "data" / "quran_words.db"), str(bp))
    print("backup:", bp)
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    cur = con.cursor()
    cur.execute("BEGIN")
    for i, form, root, old, new, _rs in plans:
        cur.execute(
            "UPDATE derivatives SET derivative_type=?, source='leeds-level2' WHERE id=?",
            (new, i),
        )
    con.commit()
    n = cur.execute(
        "SELECT COUNT(*) FROM derivatives WHERE source='leeds-level2'"
    ).fetchone()[0]
    print(f"applied={n}")
    con.close()
    Path("/tmp/opencode/level2_review.txt").write_text(
        "\n".join(f"{r[2]} {r[1]} [{r[3]}]" for r in review), encoding="utf-8"
    )
    print("review list:", len(review), "-> /tmp/opencode/level2_review.txt")


if __name__ == "__main__":
    main()
