#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""إعادة وسم جذورٍ مُدقَّقةٍ سابقًا بوسم الإصلاح الجديد (§10 من 3.0).

    python3 scripts/relabel_roots.py <root>:<TYPE> [...] [--base-model الهوية]

مثال: python3 scripts/relabel_roots.py بسر:R1 فقر:R1 صلو:T1

لا يغيّر المحتوى، ولا يعدّل `generated_at` (يبقى تاريخ التدقيق الأصلي)،
ويحدّث `model` في القاعدة و`audit_model`/`audit_fix_type` في الأرشيف.
"""
import json
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "data" / "quran_words.db"
BASE_MODEL = "v3-methodology/3.0"
sys.path.insert(0, str(BASE / "scripts"))
import apply_audited_payload as A  # noqa: E402


def main():
    argv = sys.argv[1:]
    base_model = BASE_MODEL
    pairs = []
    i = 0
    while i < len(argv):
        if argv[i] == "--base-model" and i + 1 < len(argv):
            base_model = argv[i + 1].rstrip("/")
            i += 2
            continue
        pairs.append(argv[i])
        i += 1
    if not pairs:
        print("Usage: relabel_roots.py <root>:<TYPE> [...] [--base-model ID]", flush=True)
        return 2
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    for arg in pairs:
        if ":" not in arg:
            print("SKIP bad arg %s" % arg, flush=True)
            continue
        root, ftype = arg.split(":", 1)
        if not A.FIX_LABEL_TAIL.match(ftype):
            print("REFUSED bad fix type %s" % ftype, flush=True)
            continue
        model = "%s/%s" % (base_model, ftype)
        row = con.execute(
            "SELECT s.model, s.generated_at FROM roots r JOIN root_ai_summary s ON s.root_id=r.id WHERE r.root=?",
            (root,),
        ).fetchone()
        if not row:
            print("SKIP unknown root %s" % root, flush=True)
            continue
        con.execute("UPDATE root_ai_summary SET model=? WHERE root_id=(SELECT id FROM roots WHERE root=?)",
                    (model, root))
        con.commit()
        # الأرشيف
        p = BASE / "data" / "roots" / root[0] / (root + ".json")
        if not p.exists():
            cands = list((BASE / "data" / "roots").rglob(root + ".json"))
            p = cands[0] if cands else None
        if p:
            d = json.load(open(p, encoding="utf-8-sig"))
            d["audit_model"] = model
            d["audit_fix_type"] = ftype
            d.setdefault("audit_fix_scope", "")
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("RELABELED root=%s model=%s (was %s)" % (root, model, row["model"]), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
