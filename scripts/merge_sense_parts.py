#!/usr/bin/env python3
"""دمج أجزاء Staging لجذر كبير إلى payload.json والتحقق من التغطية.

الاستخدام: python3 scripts/merge_sense_parts.py <root> [--allow-draft]

المدخلات: data/sense_work/<root>/inventory.json + parts/part-*.json
المخرجات: data/sense_work/<root>/payload.json
- أجزاء بحدود آية كاملة: لا تُقسَّم آية بين جزأين
- لا تكرار word_ayah_id، والاتحاد = كل مواضع الجذر (ناقص exceptions في inventory)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import BASE, resolve_root, ro_connect, root_occurrences  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("Usage: merge_sense_parts.py <root> [--allow-draft]")
        return 2
    root_arg = sys.argv[1]
    allow_draft = "--allow-draft" in sys.argv
    con = ro_connect()
    rid, root = resolve_root(con, root_arg)
    if not rid or not root:
        print(f"NO-SUCH-ROOT {root_arg}")
        return 2
    root = str(root)
    occ = {o["word_ayah_id"]: o for o in root_occurrences(con, rid)}
    con.close()

    work = BASE / "data" / "sense_work" / root
    inv_path = work / "inventory.json"
    if not inv_path.exists():
        print(f"MISSING {inv_path}")
        return 2
    try:
        inv = json.loads(inv_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"BAD-INVENTORY {inv_path}: {exc}")
        return 2
    if str(inv.get("root")) != root:
        print("INVENTORY-ROOT-MISMATCH")
        return 2
    sense_nos = {s["sense_no"] for s in inv.get("senses", [])}
    parts_dir = work / "parts"
    part_files = sorted(parts_dir.glob("part-*.json"))
    if not part_files:
        print(f"NO PARTS in {parts_dir}")
        return 2

    assigned = {}  # wid -> (sense_no, part_name)
    ayah_parts = {}
    problems = []
    for pf in part_files:
        try:
            p = json.loads(pf.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            print(f"BAD-PART {pf}: {exc}")
            return 2
        if str(p.get("root")) != root:
            problems.append(f"{pf.name}: root mismatch")
        if p.get("status") not in ("reviewed", "merged") and not allow_draft:
            problems.append(f"{pf.name}: status={p.get('status')} (use --allow-draft)")
        for a in p.get("assignments", []):
            wid = a.get("word_ayah_id")
            sn = a.get("sense_no")
            if wid not in occ:
                problems.append(f"{pf.name}: word_ayah_id {wid} not of root")
                continue
            if sn not in sense_nos:
                problems.append(f"{pf.name}: sense_no {sn} not in inventory")
                continue
            loc = a.get("location")
            if loc is not None and loc != occ[wid]["location"]:
                problems.append(f"{pf.name}: location mismatch for {wid}")
            if wid in assigned:
                problems.append(f"duplicate word_ayah_id {wid} in {pf.name} and {assigned[wid][1]}")
            assigned[wid] = (sn, pf.name)
            ayah_id = occ[wid]["ayah_id"]
            ayah_parts.setdefault(ayah_id, set()).add(pf.name)

    for ayah_id, parts in ayah_parts.items():
        if len(parts) > 1:
            problems.append(f"ayah {ayah_id} split across parts: {sorted(parts)}")

    excluded = {e["word_ayah_id"] for e in inv.get("exceptions") or []}
    for wid in excluded:
        if wid not in occ:
            problems.append(f"exception word_ayah_id {wid} not of root")
    overlap = excluded & set(assigned)
    if overlap:
        problems.append(f"exception also assigned: {sorted(overlap)[:5]}")
    missing = sorted(set(occ) - set(assigned) - excluded)
    if missing:
        problems.append(
            f"missing occurrences: {len(missing)} ({[occ[w]['location'] for w in missing[:5]]})"
        )

    if problems:
        print("MERGE-FAIL")
        for pr in problems[:30]:
            print(" -", pr)
        return 1

    # بناء الحمولة
    payload = {
        "root": root,
        "model": inv.get("model"),
        "generated_at": inv.get("generated_at"),
        "senses": [],
        "exceptions": inv.get("exceptions") or [],
    }
    by_sense = {}
    for wid, (sn, _) in assigned.items():
        by_sense.setdefault(sn, []).append(wid)
    for s in inv.get("senses", []):
        sn = s["sense_no"]
        wids = sorted(
            by_sense.get(sn, []),
            key=lambda w: (occ[w]["surah"], occ[w]["ayah"], occ[w]["position"]),
        )
        item = {k: v for k, v in s.items() if k != "occurrences"}
        item["occurrences"] = [
            {"word_ayah_id": w, "location": occ[w]["location"]} for w in wids
        ]
        payload["senses"].append(item)

    out = work / "payload.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"MERGED {out}")
    print(f"parts={len(part_files)} senses={len(payload['senses'])} assigned={len(assigned)} excluded={len(excluded)} total={len(occ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
