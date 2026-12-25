#!/usr/bin/env python3
"""Clean source txt -> sources_json. Handles both formats:
JK/OpenITI: headings '# |', continuations '~~'
Shamela bkid: headings '### |', body '# ...', pages '# @ PageV...'
Usage: python3 scripts/clean_source.py <src> <slug>
"""

import re, sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_paths import (  # noqa: E402
    REPO_ROOT,
    safe_input_path,
    safe_output_path,
    safe_name,
)

BASE = Path(__file__).resolve().parent.parent


def clean_text(t):
    t = re.sub(r"PageV\d+P\d+", " ", t)
    t = re.sub(r"@", " ", t)
    t = re.sub(r"\bms\d+\b", " ", t)
    t = re.sub(r"~~", "", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 scripts/clean_source.py <src> <slug>")
        sys.exit(2)
    try:
        src = safe_input_path(sys.argv[1], bases=(REPO_ROOT,))
        slug = safe_name(sys.argv[2])
        out = safe_output_path(
            BASE / "data" / "sources_json" / f"{slug}.json",
            bases=(REPO_ROOT,),
        )
    except ValueError as exc:
        print(f"REFUSED {exc}")
        sys.exit(2)
    raw = src.read_text(encoding="utf-8-sig", errors="ignore")
    raw = raw.replace("\ufeff", "")
    raw = re.sub(r"#META#Header#End#", "", raw)
    raw = re.sub(r"(?m)^#META#[^\n]*\n", "", raw)
    if "### |" in raw:
        parts = re.split(r"(?m)^#{1,4}\s*\|\s*", raw)
    else:
        parts = re.split(r"(?m)^#\s*\|\s*", raw)
    entries = []
    for i, p in enumerate(parts):
        # strip leading '# ' body markers per line
        lines = []
        for ln in p.splitlines():
            ln = re.sub(r"^#\s?", "", ln).rstrip()
            if ln.strip():
                lines.append(ln)
        if not lines:
            continue
        title = clean_text(lines[0])[:140]
        body = clean_text(" ".join(lines))
        if len(body) < 30:
            continue
        entries.append({"id": f"{slug}-{i:05d}", "title": title, "text": body})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "meta": {
                    "slug": slug,
                    "src": Path(src).name,
                    "n_entries": len(entries),
                },
                "entries": entries,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"{slug}: {len(entries)} entries -> {out}")
