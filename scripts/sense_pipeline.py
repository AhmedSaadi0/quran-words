#!/usr/bin/env python3
"""إدارة مجلدات حالة خط إنتاج المعنى السياقي.

الاستخدام:
  python3 scripts/sense_pipeline.py init
  python3 scripts/sense_pipeline.py status
  python3 scripts/sense_pipeline.py commit
"""
import json
import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PIPELINE = BASE / "data" / "sense_pipeline"
STAGES = [
    "00_generating",
    "01_pending_review",
    "02_needs_fix",
    "03_ready_for_db",
    "04_done",
    "05_manual",
]


def ensure_dirs():
    PIPELINE.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        (PIPELINE / stage).mkdir(parents=True, exist_ok=True)


def stage_roots(stage):
    folder = PIPELINE / stage
    names = set()
    if not folder.exists():
        return []
    for entry in folder.iterdir():
        if entry.name.startswith("."):
            continue
        if entry.name.endswith(".review.md"):
            names.add(entry.name[: -len(".review.md")])
        elif entry.suffix in (".json", ".lock"):
            names.add(entry.stem)
    return sorted(names)


def cmd_init():
    ensure_dirs()
    print(
        json.dumps(
            {
                "ok": True,
                "pipeline_dir": str(PIPELINE),
                "stages": STAGES,
            },
            ensure_ascii=False,
        )
    )
    return 0


def cmd_status():
    ensure_dirs()
    data = {stage: stage_roots(stage) for stage in STAGES}
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def _one_line(text, limit=400):
    line = " | ".join(part.strip() for part in text.splitlines() if part.strip())
    return line[:limit]


def cmd_commit():
    ensure_dirs()
    ready_dir = PIPELINE / "03_ready_for_db"
    done_dir = PIPELINE / "04_done"
    gen_dir = PIPELINE / "00_generating"
    ready_files = sorted(ready_dir.glob("*.json"))
    if not ready_files:
        print("NO_READY_FILES")
        return 0

    failed = 0
    for payload in ready_files:
        root = payload.stem
        proc = subprocess.run(
            [
                sys.executable,
                str(BASE / "scripts" / "apply_sense_payload.py"),
                str(payload),
                root,
            ],
            cwd=str(BASE),
            capture_output=True,
            text=True,
        )
        output = "\n".join(
            part for part in (proc.stdout.strip(), proc.stderr.strip()) if part
        )
        if proc.returncode == 0:
            os.replace(payload, done_dir / f"{root}.json")
            for lock_name in (f"{root}.lock", f"{root}.json"):
                lock_path = gen_dir / lock_name
                if lock_path.exists() and lock_path.is_file():
                    lock_path.unlink()
            print(f"OK {root}: {_one_line(output)}")
        else:
            failed += 1
            print(
                f"FAIL {root} (rc={proc.returncode}): "
                f"{_one_line(output) or 'no output'}"
            )
    return 1 if failed else 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {"init", "status", "commit"}:
        print("Usage: sense_pipeline.py <init|status|commit>")
        return 2
    command = sys.argv[1]
    if command == "init":
        return cmd_init()
    if command == "status":
        return cmd_status()
    return cmd_commit()


if __name__ == "__main__":
    raise SystemExit(main())
