#!/usr/bin/env python3
"""تطبيق حمولة المعنى السياقي ذرّياً على القاعدة.

الاستخدام: python3 scripts/apply_sense_payload.py <payload.json> <root>

- يعيد تشغيل بوابة gate_sense أولاً؛ أي فشل يُحفظ في data/review/senses/<root>.json
- الكتابة داخل BEGIN IMMEDIATE مع PRAGMA foreign_keys=ON
- لا يمسّ root_ai_summary إطلاقاً؛ يتحقق من بصمته قبل/بعد
- يؤرشف الحمولة المقبولة في data/senses/<الحرف>/<الجذر>.json
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_sense import _is_warning, gate_payload  # noqa: E402
from safe_paths import TMP_BASES, safe_input_path  # noqa: E402
from sense_rules import (  # noqa: E402
    BASE,
    resolve_root,
    ro_connect,
    root_fingerprint,
    rw_connect,
)


def save_review(root, payload, flags, warnings):
    p = BASE / "data" / "review" / "senses" / f"{root}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "root": root,
                "reviewed": False,
                "gate_flags": flags,
                "warnings": warnings,
                "rejected_at": datetime.now().isoformat(timespec="seconds"),
                "payload": payload,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    return p


def main():
    if len(sys.argv) < 3:
        print("Usage: apply_sense_payload.py <payload.json> <root>")
        return 2
    root_arg = sys.argv[2]
    try:
        payload_path = safe_input_path(sys.argv[1], bases=TMP_BASES)
        payload = json.loads(payload_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"BAD-PAYLOAD {sys.argv[1]}: {exc}")
        return 2

    ro = ro_connect()
    flags, warnings = gate_payload(payload, root_arg, con=ro)
    rid, root = resolve_root(ro, root_arg)
    ro.close()
    blocking = [f for f in flags if not _is_warning(f)]
    if blocking or not rid or not root:
        rp = save_review(root_arg, payload, flags, warnings)
        print("REFUSED", blocking or ["NO-SUCH-ROOT"], f"(saved {rp})")
        return 1
    root = str(root)

    con = rw_connect()
    con.execute("BEGIN IMMEDIATE")
    try:
        fp_before = root_fingerprint(con)
        con.execute(
            "DELETE FROM root_sense_ayat WHERE sense_id IN "
            "(SELECT id FROM root_senses WHERE root_id=?)",
            (rid,),
        )
        con.execute("DELETE FROM root_senses WHERE root_id=?", (rid,))
        con.execute("DELETE FROM root_sense_exceptions WHERE root_id=?", (rid,))

        model = payload["model"]
        gen_at = payload["generated_at"]
        for s in payload["senses"]:
            cur = con.execute(
                """INSERT INTO root_senses
                   (root_id, sense_no, label, definition, old_example, development,
                    definition_refs, example_refs, development_refs,
                    origin_count, origin_no, origin_label, origin_basis, model, generated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rid,
                    s["sense_no"],
                    s["label"],
                    s["definition"],
                    s.get("old_example"),
                    s["development"],
                    json.dumps(s["definition_refs"], ensure_ascii=False),
                    (
                        None
                        if s.get("old_example") is None
                        else json.dumps(s.get("example_refs") or [], ensure_ascii=False)
                    ),
                    json.dumps(s["development_refs"], ensure_ascii=False),
                    s["origin_count"],
                    s.get("origin_no"),
                    s.get("origin_label"),
                    s["origin_basis"],
                    model,
                    gen_at,
                ),
            )
            sense_id = cur.lastrowid
            for item in s["occurrences"]:
                wid = item["word_ayah_id"] if isinstance(item, dict) else item
                ay = con.execute(
                    "SELECT ayah_id FROM word_ayah WHERE id=?", (wid,)
                ).fetchone()
                if not ay:
                    raise ValueError(f"missing word_ayah_id {wid}")
                con.execute(
                    "INSERT INTO root_sense_ayat (sense_id, word_ayah_id, ayah_id) VALUES (?,?,?)",
                    (sense_id, wid, ay["ayah_id"]),
                )
        for e in payload.get("exceptions") or []:
            con.execute(
                """INSERT INTO root_sense_exceptions
                   (word_ayah_id, root_id, reason, note, model, generated_at)
                   VALUES (?,?,?,?,?,?)""",
                (e["word_ayah_id"], rid, e["reason"], e["note"], model, gen_at),
            )

        assigned = con.execute(
            "SELECT COUNT(*) FROM root_sense_ayat l JOIN root_senses s ON s.id=l.sense_id WHERE s.root_id=?",
            (rid,),
        ).fetchone()[0]
        excluded = con.execute(
            "SELECT COUNT(*) FROM root_sense_exceptions WHERE root_id=?", (rid,)
        ).fetchone()[0]
        total = con.execute(
            "SELECT COUNT(*) FROM word_morphology WHERE root_id=?", (rid,)
        ).fetchone()[0]
        if assigned + excluded != total:
            raise ValueError(
                f"coverage mismatch assigned={assigned} excluded={excluded} total={total}"
            )
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise ValueError(f"foreign_key_check failed: {fk[:3]}")
        fp_after = root_fingerprint(con)
        if fp_before != fp_after:
            raise ValueError("root_ai_summary fingerprint changed")
        con.commit()
    except Exception as exc:
        con.rollback()
        con.close()
        print("FAIL rollback:", exc)
        return 1

    arc = BASE / "data" / "senses" / root[0] / f"{root}.json"
    arc.parent.mkdir(parents=True, exist_ok=True)
    archived = {
        **payload,
        "_meta": {
            "root_id": rid,
            "applied_at": datetime.now().isoformat(timespec="seconds"),
            "root_ai_summary_sha256_before": fp_before,
            "root_ai_summary_sha256_after": fp_after,
            "warnings": warnings,
            "senses_count": len(payload["senses"]),
            "exceptions_count": len(payload.get("exceptions") or []),
        },
    }
    arc.write_text(json.dumps(archived, ensure_ascii=False, indent=1), encoding="utf-8")
    con.close()
    print(
        f"APPLIED {root} senses={len(payload['senses'])} assigned={assigned} excluded={excluded} total={total}"
    )
    print(f"ARCHIVE {arc}")
    print(
        f"ROOT_AI_SUMMARY_FINGERPRINT {fp_before} -> {fp_after} (unchanged={fp_before == fp_after})"
    )
    if warnings:
        print("WARN", warnings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
