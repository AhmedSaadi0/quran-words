#!/usr/bin/env python3
"""بناء فهرس العمدة: مسح data/sources_raw/umda_17829/*.txt بحثًا عن ترويسات المواد
(سطر من حروف spaced ينتهي بنقطتين، مثال: «ر ح م:») وربطها برقم المطبوع ومعرّف JSON.

المخرج: data/umda_index.json — {index: {root: {entry, raw_pid, print_page, json_id, method}}, stats}
بلا شبكة. الاستئناف: إعادة بناء كاملة (سريع).
"""

import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "sources_raw" / "umda_17829"
HEAD = re.compile(r"(?m)^((?:[ء-ي]\s+){1,3}[ء-ي])\s*:\s*$")


def main():
    jd = json.load(open(BASE / "data/sources_json/umda_17829.json", encoding="utf-8"))[
        "entries"
    ]
    by_raw = {}
    for e in jd:
        m = re.match(r"umda_17829-p(\d+)", e.get("id", ""))
        if m:
            by_raw[m.group(1)] = e
    index = {}
    for f in sorted(RAW.glob("*.txt")):
        pid = f.stem
        t = f.read_text(encoding="utf-8")
        ph = re.search(r"\[PAGE-ID (\S+) PRINT (\S+)\]", t)
        print_pg = ph.group(2) if ph else "?"
        for m in HEAD.finditer(t):
            root = re.sub(r"\s+", "", m.group(1))
            if root not in index:
                e = by_raw.get(pid, {})
                index[root] = {
                    "entry": m.group(1).strip(),
                    "raw_pid": pid,
                    "print_page": e.get("print_page", print_pg),
                    "json_id": e.get("id"),
                }
    # مقتطف نص المادة: من الترويسة حتى الترويسة التالية (بحد 4000)
    out = {"index": {}, "stats": {}}
    files = {f.stem: f.read_text(encoding="utf-8") for f in RAW.glob("*.txt")}
    for root, meta in index.items():
        t = files[meta["raw_pid"]]
        marks = [(m.group(0), m.start()) for m in HEAD.finditer(t)]
        seg = ""
        for i, (h, s) in enumerate(marks):
            if re.sub(r"\s+", "", h.rstrip(":\n ")) == root or h.strip().startswith(
                meta["entry"].split()[0]
            ):
                epos = marks[i + 1][1] if i + 1 < len(marks) else s + 4000
                seg = t[s:epos]
                break
        seg = re.sub(r"\s+", " ", seg).strip()[:4000]
        out["index"][root] = {**meta, "method": "exact", "len": len(seg), "text": seg}
    import sqlite3

    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    roots = [r[0] for r in con.execute("SELECT root FROM roots")]
    out["stats"] = {
        "n_entries": len(out["index"]),
        "covered_roots": sum(1 for r in roots if r in out["index"]),
        "total_roots": len(roots),
    }
    (BASE / "data" / "umda_index.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"umda_index: {out['stats']}")


if __name__ == "__main__":
    main()
