#!/usr/bin/env python3
"""استخراج فروق الراغب الأصفهاني: أنماط التقابل المضمنة في نص المفردات + مداخل العسكري المباشرة.

الاستعمال:
  python3 scripts/extract_raghib_contrasts.py <root> [<root> ...] [--json]
  python3 scripts/extract_raghib_contrasts.py --all --out /tmp/opencode/raghib_all.json

المخرج (stdout): {root: {contrasts: [...], furuq_titles: [...]}} — كل تباين: {pattern, text}.
الأنماط: الفرق بين/يفرّق/تقابل/تمييز/يختص/لا يطلق إلا/أبلغ-أرق-أخص/بخلاف/مقابل.
"""

import json
import re
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "scripts"))
from safe_paths import TMP_BASES, safe_output_path  # noqa: E402

PATTERNS = [
    ("الفرق-الصريح", r"الفرق بين [^.؛\n]{2,80}"),
    ("تمييز-يختص", r"(يختص|تختص|مختص|مقصور) [^.؛\n]{2,100}"),
    ("حصر-الإطلاق", r"لا يطلق [^.؛\n]{2,100}"),
    (
        "مبالغة-تفاضل",
        r"(أبلغ|أرق|أخص|أشد مبالغة|أحدهما [^.؛\n]{2,40} من الآخر)[^.؛\n]{0,100}",
    ),
    ("تقابل", r"(بخلاف|في مقابل|مقابل [^.؛\n]{2,60}|بإزاء)[^.؛\n]{0,100}"),
    ("تمييز-فعل", r"(يميز|تمييز|ويمتاز)[^.؛\n]{2,100}"),
    ("قد-يستعمل", r"(وقد يستعمل|وقد تستعمل|تارة في [^.؛\n]{2,60} وتارة)[^.؛\n]{0,100}"),
]

con = sqlite3.connect(BASE / "data" / "quran_words.db")
_FURUQ = json.load(
    open(BASE / "data/sources_json/furuq_salim_10414.json", encoding="utf-8")
)["entries"]


def norm(t):
    t = "".join(c for c in (t or "") if c not in "ًٌٍَُِّْٰـ")
    return re.sub(r"[أإآ]", "ا", t)


def raghib_text(root):
    r = con.execute(
        """SELECT rm.definition FROM root_meanings rm JOIN roots rt ON rt.id=rm.root_id
           WHERE rt.root=? AND rm.book_name LIKE '%المفردات%'""",
        (root,),
    ).fetchone()
    return r[0] if r else ""


def extract(root):
    txt = raghib_text(root)
    out = []
    for name, pat in PATTERNS:
        for m in re.finditer(pat, txt):
            out.append({"pattern": name, "text": m.group(0).strip()[:400]})
    seen, uq = set(), []
    for c in out:
        k = c["text"][:60]
        if k not in seen:
            seen.add(k)
            uq.append(c)
    nr = re.sub(r"\s+", "", norm(root))
    titles = [
        e["title"]
        for e in _FURUQ
        if nr and nr in re.sub(r"\s+", "", norm(e.get("title", "")))
    ]
    return {"contrasts": uq, "furuq_titles": titles[:10], "has_raghib": bool(txt)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--all" in sys.argv:
        roots = [r[0] for r in con.execute("SELECT root FROM roots")]
    else:
        roots = args
    res = {r: extract(r) for r in roots}
    if "--out" in sys.argv:
        try:
            out = safe_output_path(
                sys.argv[sys.argv.index("--out") + 1], bases=TMP_BASES
            )
        except ValueError as exc:
            print(f"REFUSED output path: {exc}")
            return 2
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        n = sum(len(v["contrasts"]) for v in res.values())
        print(f"wrote {out}: {len(res)} roots, {n} contrasts")
    else:
        print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
