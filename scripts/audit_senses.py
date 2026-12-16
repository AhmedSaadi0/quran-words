#!/usr/bin/env python3
"""تقرير جودة وتغطية طبقة المعنى السياقي.

الاستخدام: python3 scripts/audit_senses.py [--root <root>] [--json]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import (  # noqa: E402
    BACKUPS,
    DB,
    load_saved_fingerprint,
    ro_connect,
    root_fingerprint,
)


def main():
    root_filter = None
    if "--root" in sys.argv:
        root_filter = sys.argv[sys.argv.index("--root") + 1]
    as_json = "--json" in sys.argv
    con = ro_connect()
    counts = {
        "root_senses": con.execute("SELECT COUNT(*) FROM root_senses").fetchone()[0],
        "root_sense_ayat": con.execute("SELECT COUNT(*) FROM root_sense_ayat").fetchone()[0],
        "root_sense_exceptions": con.execute("SELECT COUNT(*) FROM root_sense_exceptions").fetchone()[0],
    }

    coverage_bad = []
    rows = con.execute(
        """SELECT r.id, r.root, COUNT(*) AS total,
                  (SELECT COUNT(*) FROM root_sense_ayat l JOIN root_senses s ON s.id=l.sense_id WHERE s.root_id=r.id) AS assigned,
                  (SELECT COUNT(*) FROM root_sense_exceptions e WHERE e.root_id=r.id) AS excluded
           FROM word_morphology m JOIN roots r ON r.id=m.root_id
           GROUP BY r.id"""
    ).fetchall()
    covered_roots = 0
    for r in rows:
        if root_filter and r["root"] != root_filter:
            continue
        if r["assigned"] + r["excluded"] != r["total"]:
            coverage_bad.append(
                {"root": r["root"], "total": r["total"], "assigned": r["assigned"], "excluded": r["excluded"]}
            )
        elif r["assigned"] > 0:
            covered_roots += 1

    zero_senses = con.execute(
        "SELECT s.id, r.root, s.sense_no FROM root_senses s JOIN roots r ON r.id=s.root_id "
        "LEFT JOIN root_sense_ayat l ON l.sense_id=s.id GROUP BY s.id HAVING COUNT(l.word_ayah_id)=0"
    ).fetchall()
    length_bad = con.execute(
        """SELECT r.root, s.sense_no, LENGTH(s.definition), LENGTH(s.development),
                  LENGTH(COALESCE(s.old_example,''))
           FROM root_senses s JOIN roots r ON r.id=s.root_id
           WHERE LENGTH(s.definition) NOT BETWEEN 80 AND 1500
              OR LENGTH(s.development) NOT BETWEEN 100 AND 2000
              OR LENGTH(COALESCE(s.old_example,'')) > 800"""
    ).fetchall()
    basis_dist = con.execute(
        "SELECT origin_basis, COUNT(*) n FROM root_senses GROUP BY origin_basis ORDER BY n DESC"
    ).fetchall()
    root_has_senses = con.execute(
        "SELECT COUNT(DISTINCT root_id) FROM root_senses"
    ).fetchone()[0]
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    fp_now = root_fingerprint(con)
    fp_saved = load_saved_fingerprint()

    report = {
        "tables": counts,
        "roots_with_senses": root_has_senses,
        "roots_fully_covered_report": covered_roots,
        "coverage_issues_count": len(coverage_bad),
        "coverage_issues_sample": coverage_bad[:10],
        "zero_occurrence_senses": len(zero_senses),
        "length_violations": len(length_bad),
        "origin_basis": {r["origin_basis"]: r["n"] for r in basis_dist},
        "foreign_key_check": "ok" if not fk else [tuple(x) for x in fk[:5]],
        "root_ai_summary_fingerprint": fp_now,
        "fingerprint_matches_saved": fp_now == fp_saved,
        "db_bytes": DB.stat().st_size,
    }
    backups = sorted(BACKUPS.glob("quran_words.pre-contextual-senses-*.db"))
    if backups:
        report["baseline_backup_bytes"] = backups[-1].stat().st_size
        report["db_growth_bytes"] = DB.stat().st_size - backups[-1].stat().st_size
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print("TABLES", counts)
        print("roots_with_senses", root_has_senses)
        print("coverage_issues", len(coverage_bad), coverage_bad[:5])
        print("zero_occurrence_senses", len(zero_senses))
        print("length_violations", len(length_bad))
        print("origin_basis", report["origin_basis"])
        print("foreign_key_check", report["foreign_key_check"])
        print("fingerprint_matches_saved", report["fingerprint_matches_saved"])
        print("db_bytes", report["db_bytes"], "growth_bytes", report.get("db_growth_bytes"))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
