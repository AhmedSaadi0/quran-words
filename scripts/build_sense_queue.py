#!/usr/bin/env python3
"""بناء طابور دفعات طبقة المعنى السياقي من data/roots_ranked.csv.

الاستخدام: python3 scripts/build_sense_queue.py [--limit N] [--out path]

- يرتب الجذور حسب DI (تنازلياً) ثم occurrences (تنازلياً)
- يستبعد الجذور التي لها معاني مثبتة في root_senses
- الصغيرة (≤10 مواضع) تُجمع في دفعات من 3، والمتوسطة (11–50) والكبيرة (>50) تُفرد وحدها
"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_paths import TMP_BASES, safe_output_path  # noqa: E402
from sense_rules import BASE, ro_connect  # noqa: E402


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    try:
        if "--out" in sys.argv:
            out = safe_output_path(
                sys.argv[sys.argv.index("--out") + 1], bases=TMP_BASES
            )
        else:
            out = safe_output_path(BASE / "data" / "sense_work" / "queue.json")
    except ValueError as exc:
        print(f"REFUSED output path: {exc}")
        return 2

    ranked = BASE / "data" / "roots_ranked.csv"
    rows = []
    with ranked.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                occ = int(r.get("occurrences") or 0)
            except ValueError:
                occ = 0
            try:
                di = int(r.get("DI") or 0)
            except ValueError:
                di = 0
            rows.append(
                {
                    "root": r["root"].strip(),
                    "occurrences": occ,
                    "DI": di,
                    "rank": r.get("rank"),
                }
            )
    con = ro_connect()
    done = {
        x[0]
        for x in con.execute(
            "SELECT DISTINCT root_id FROM root_senses "
            "UNION SELECT DISTINCT root_id FROM root_sense_exceptions"
        )
    }
    done_roots = {
        x[0]
        for x in con.execute(
            "SELECT r.root FROM root_senses s JOIN roots r ON r.id=s.root_id "
            "UNION SELECT r.root FROM root_sense_exceptions e JOIN roots r ON r.id=e.root_id"
        )
    }
    counts = {
        x[0]: x[1]
        for x in con.execute(
            "SELECT r.root, COUNT(*) FROM word_morphology m JOIN roots r ON r.id=m.root_id GROUP BY r.root"
        )
    }
    con.close()
    rows = [r for r in rows if r["root"] not in done_roots]
    for r in rows:
        r["occurrences"] = counts.get(r["root"], 0)
    rows.sort(key=lambda r: (-r["DI"], -r["occurrences"], r["root"]))
    if limit:
        rows = rows[:limit]

    batches = []
    small = []

    def flush():
        nonlocal small
        if small:
            batches.append(
                {
                    "size": len(small),
                    "roots": small,
                    "kind": "small_group",
                    "occurrences": sum(counts.get(x, 0) for x in small),
                }
            )
            small = []

    for r in rows:
        actual = r["occurrences"]
        if actual <= 10:
            small.append(r["root"])
            if len(small) >= 3:
                flush()
            continue
        flush()
        batches.append(
            {
                "size": 1,
                "roots": [r["root"]],
                "kind": "large" if actual > 50 else "medium",
                "occurrences": actual,
                "DI": r["DI"],
            }
        )
    flush()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {"total_batches": len(batches), "batches": batches},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"QUEUE {out}")
    print(f"roots_pending={len(rows)} batches={len(batches)} done_roots={len(done)}")
    print("first_batches", [(b["roots"], b.get("DI")) for b in batches[:5]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
