#!/usr/bin/env python3
"""بناء طابور دفعات طبقة المعنى السياقي من data/roots_ranked.csv.

الاستخدام: python3 scripts/build_sense_queue.py [--limit N] [--out path]

- يرتب الجذور حسب occurrences (تنازلياً)
- يستبعد الجذور التي لها معاني مثبتة في root_senses
- الجذور الكبيرة (>50 موضعاً) تُفرد وحدها، والصغيرة تُجمع في دفعات من 5
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import BASE, ro_connect  # noqa: E402


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    out = BASE / "data" / "sense_work" / "queue.json"
    if "--out" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--out") + 1])

    ranked = BASE / "data" / "roots_ranked.csv"
    rows = []
    with ranked.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                occ = int(r.get("occurrences") or 0)
            except ValueError:
                occ = 0
            rows.append({"root": r["root"].strip(), "occurrences": occ, "rank": r.get("rank")})
    con = ro_connect()
    done = {x[0] for x in con.execute("SELECT DISTINCT root_id FROM root_senses")}
    done_roots = {
        x[0] for x in con.execute("SELECT r.root FROM root_senses s JOIN roots r ON r.id=s.root_id")
    }
    counts = {x[0]: x[1] for x in con.execute(
        "SELECT r.root, COUNT(*) FROM word_morphology m JOIN roots r ON r.id=m.root_id GROUP BY r.root"
    )}
    con.close()
    rows = [r for r in rows if r["root"] not in done_roots]
    rows.sort(key=lambda r: r["occurrences"], reverse=True)
    if limit:
        rows = rows[:limit]

    batches = []
    small = []

    def flush():
        nonlocal small
        if small:
            batches.append({"size": len(small), "roots": small})
            small = []

    for r in rows:
        actual = counts.get(r["root"], 0)
        if actual > 50 or actual <= 10:
            flush()
            batches.append({"size": 1, "roots": [r["root"]], "kind": "single", "occurrences": actual})
        else:
            small.append(r["root"])
            if len(small) >= 5:
                flush()
    flush()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"total_batches": len(batches), "batches": batches}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"QUEUE {out}")
    print(f"roots_pending={len(rows)} batches={len(batches)} done_roots={len(done)}")
    print("first_batches", [b["roots"] for b in batches[:3]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
