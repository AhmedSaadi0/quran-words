#!/usr/bin/env python3
"""مزامنة ملفات العمل (inventory.json و parts/) من payload.json بعد تعديله.

الاستخدام: python3 scripts/sync_sense_work_from_payload.py <root> [--dry-run]
لا يكتب في قاعدة البيانات ولا في الأرشيف؛ فقط data/sense_work/<root>/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: sync_sense_work_from_payload.py <root> [--dry-run]")
        return 2
    root = sys.argv[1]
    dry = "--dry-run" in sys.argv
    work = BASE / "data" / "sense_work" / root
    payload_path = work / "payload.json"
    if not payload_path.exists():
        print(f"NO-PAYLOAD {payload_path}")
        return 2
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    if str(payload.get("root")) != root:
        print("ROOT-MISMATCH")
        return 2
    senses = payload.get("senses") or []
    inv = {
        "root": root,
        "model": payload.get("model"),
        "generated_at": payload.get("generated_at"),
        "senses": [{k: v for k, v in s.items() if k != "occurrences"} for s in senses],
        "exceptions": payload.get("exceptions") or [],
    }
    parts_dir = work / "parts"
    parts_exist = parts_dir.exists() and any(parts_dir.glob("part-*.json"))
    # Group occurrences by ayah to avoid splitting an ayah across parts.
    occurrences = []
    for s in senses:
        sn = s["sense_no"]
        for o in s.get("occurrences") or []:
            loc = str(o.get("location") or "")
            try:
                surah, ayah, pos = (int(x) for x in loc.split(":"))
            except Exception:
                print(
                    f"BAD-LOCATION {root} sense {sn} wid {o.get('word_ayah_id')} loc={loc!r}"
                )
                return 2
            occurrences.append(
                {
                    "word_ayah_id": o["word_ayah_id"],
                    "location": loc,
                    "sense_no": sn,
                    "ayah_key": (surah, ayah, pos),
                }
            )
    occurrences.sort(key=lambda x: x["ayah_key"])
    # Verify coverage uniqueness against payload itself
    wids = [o["word_ayah_id"] for o in occurrences]
    if len(wids) != len(set(wids)):
        print("DUPLICATE-WORD-AYAH-ID")
        return 2
    new_parts = []
    if parts_exist:
        # Group whole ayahs, then pack into parts of at most 40 assignments
        # without splitting any ayah across parts.
        ayah_groups = []
        for o in occurrences:
            akey = (o["ayah_key"][0], o["ayah_key"][1])
            if not ayah_groups or ayah_groups[-1][0] != akey:
                ayah_groups.append((akey, []))
            ayah_groups[-1][1].append(o)
        chunk = []
        part_no = 1
        for akey, group in ayah_groups:
            if chunk and len(chunk) + len(group) > 40:
                new_parts.append((part_no, chunk))
                part_no += 1
                chunk = []
            chunk.extend(group)
            if len(chunk) >= 40:
                new_parts.append((part_no, chunk))
                part_no += 1
                chunk = []
        if chunk:
            new_parts.append((part_no, chunk))
    if dry:
        print(
            f"DRY {root}: senses={len(senses)} occurrences={len(occurrences)} parts={'%d' % len(new_parts) if parts_exist else 'none'}"
        )
        return 0
    inv_path = work / "inventory.json"
    inv_path.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
    if parts_exist:
        for p in parts_dir.glob("part-*.json"):
            p.unlink()
        for pno, chunk in new_parts:
            assignments = [
                {
                    "word_ayah_id": o["word_ayah_id"],
                    "location": o["location"],
                    "sense_no": o["sense_no"],
                }
                for o in chunk
            ]
            part_obj = {
                "root": root,
                "part": pno,
                "from": chunk[0]["location"],
                "to": chunk[-1]["location"],
                "assignments": assignments,
                "status": "reviewed",
            }
            (parts_dir / f"part-{pno:02d}.json").write_text(
                json.dumps(part_obj, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        print(
            f"SYNCED {root}: inventory senses={len(senses)} occurrences={len(occurrences)} parts={len(new_parts)}"
        )
    else:
        print(
            f"SYNCED {root}: inventory senses={len(senses)} occurrences={len(occurrences)} parts=none"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
