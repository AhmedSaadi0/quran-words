#!/usr/bin/env python3
"""حفظ بطاقة مرفوضة للمراجعة البشرية:
python3 scripts/save_for_review.py <payload.json> <root> [--flags '["F1","F2"]'] [--review-dir DIR]

يكتب data/review/<root>.json = الحمولة النشطة (6 مفاتيح) + الإنذارات + البيانات الوصفية.
لا يكتب في قاعدة البيانات أبدًا؛ الاتصال قراءة فقط.
"""

import hashlib
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def payload_hash(payload):
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def main():
    payload_path, root = sys.argv[1], sys.argv[2]
    payload = json.load(open(payload_path, encoding="utf-8-sig"))
    if "--flags" in sys.argv:
        flags = json.loads(sys.argv[sys.argv.index("--flags") + 1])
    else:
        sys.path.insert(0, str(BASE / "scripts"))
        from gate_root import gate

        flags = gate(payload_path, root)
    review_dir = BASE / "data" / "review"
    if "--review-dir" in sys.argv:
        review_dir = Path(sys.argv[sys.argv.index("--review-dir") + 1])
    con = sqlite3.connect(
        f"file:{BASE / 'data' / 'quran_words.db'}?mode=ro", uri=True, timeout=30
    )
    r = con.execute(
        "SELECT id, occurrences_count FROM roots WHERE root=?", (root,)
    ).fetchone()
    con.close()
    doc = {
        "root": root,
        "root_id": r[0] if r else None,
        "occurrences_count": r[1] if r else None,
        "saved_at": date.today().isoformat(),
        "archive": "data/roots/%s/%s.json" % (root[0], root) if root else None,
        "reviewed": False,
        "gate_flags": flags,
        "payload_sha256": payload_hash(payload),
        "gate_version": "3.0+dsf41.1",
        "payload": payload,
    }
    review_dir.mkdir(parents=True, exist_ok=True)
    out = review_dir / ("%s.json" % root)
    if out.exists():
        try:
            old = json.load(open(out, encoding="utf-8-sig"))
            history = old.get("history") or []
            history.append({
                "saved_at": old.get("saved_at"),
                "payload_sha256": old.get("payload_sha256"),
                "gate_flags": old.get("gate_flags"),
            })
            doc["history"] = history[-3:]
        except Exception:
            pass
    json.dump(doc, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("REVIEW-SAVED %s flags=%s" % (out, flags))


if __name__ == "__main__":
    main()
