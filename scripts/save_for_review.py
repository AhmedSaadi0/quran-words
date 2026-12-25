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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_paths import (  # noqa: E402
    TMP_BASES,
    safe_input_path,
    safe_name,
    safe_output_dir,
    safe_output_path,
)

BASE = Path(__file__).resolve().parent.parent


def payload_hash(payload):
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def save_review(payload_path, root, flags=None, review_dir=None):
    root = safe_name(root)
    payload_file = safe_input_path(payload_path, bases=TMP_BASES)
    with open(payload_file, encoding="utf-8-sig") as fh:
        payload = json.load(fh)
    if flags is None:
        from gate_root import gate

        flags = gate(str(payload_file), root)
    if review_dir is None:
        target_dir = safe_output_dir(BASE / "data" / "review", bases=(BASE,))
    else:
        target_dir = safe_output_dir(review_dir, bases=TMP_BASES)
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
    target_dir.mkdir(parents=True, exist_ok=True)
    out = safe_output_path(target_dir / ("%s.json" % root), bases=TMP_BASES)
    if out.exists():
        try:
            with open(out, encoding="utf-8-sig") as fh:
                old = json.load(fh)
            history = old.get("history") or []
            history.append(
                {
                    "saved_at": old.get("saved_at"),
                    "payload_sha256": old.get("payload_sha256"),
                    "gate_flags": old.get("gate_flags"),
                }
            )
            doc["history"] = history[-3:]
        except Exception:
            pass
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    return out, flags


def main():
    if len(sys.argv) < 3:
        print(
            "Usage: save_for_review.py <payload.json> <root> "
            "[--flags '[\"F1\"]'] [--review-dir DIR]"
        )
        return 2
    payload_path, root = sys.argv[1], sys.argv[2]
    flags = None
    if "--flags" in sys.argv:
        flags = json.loads(sys.argv[sys.argv.index("--flags") + 1])
    review_dir = None
    if "--review-dir" in sys.argv:
        review_dir = sys.argv[sys.argv.index("--review-dir") + 1]
    out, flags = save_review(payload_path, root, flags=flags, review_dir=review_dir)
    print("REVIEW-SAVED %s flags=%s" % (out, flags))
    return 0


if __name__ == "__main__":
    sys.exit(main())
