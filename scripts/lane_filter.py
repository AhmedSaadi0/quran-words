#!/usr/bin/env python3
"""فلتر تداخل Lane: إسقاط المواد الدخيلة (رؤوس فرعية مرقمة لا تطابق الجذر، مثل رحى/رحو
داخل مادة رحم) من تعريفات المعجم الإنجليزي.

الاستعمال: from lane_filter import clean  —  clean(root, text) -> (kept, dropped_heads)
"""

import re

DIAC = set("ًٌٍَُِّْٰـ")
HEAD = re.compile(
    r"(?<![ء-ي])([ء-ي\u064B-\u0652\u0670]{2,8})(\d)(?![0-9\u064B-\u0652\u0670])"
)


def skel(t):
    return "".join(c for c in (t or "") if c not in DIAC).replace("ـ", "")


def clean(root, text):
    nr = skel(root)
    marks = [(m.start(), skel(m.group(1))) for m in HEAD.finditer(text or "")]
    if not marks:
        return text, []
    foreign = [(s, h) for s, h in marks if h != nr]
    if not foreign:
        return text, []
    # إسقاط من أول رأس دخيل حتى رأس تالٍ يطابق الجذر (أو النهاية)
    drops = sorted(set(h for _, h in foreign))
    spans = []
    for i, (s, h) in enumerate(marks):
        if h == nr:
            continue
        e = next((s2 for s2, h2 in marks[i + 1 :] if h2 == nr), len(text))
        spans.append((s, e))
    kept = []
    prev = 0
    for s, e in spans:
        kept.append(text[prev:s])
        prev = e
    kept.append(text[prev:])
    out = re.sub(r"\s+", " ", "".join(kept)).strip()
    return out, drops


if __name__ == "__main__":
    import sqlite3
    from pathlib import Path

    con = sqlite3.connect(
        Path(__file__).resolve().parent.parent / "data" / "quran_words.db"
    )
    d = con.execute(
        "SELECT definition FROM root_meanings WHERE root_id=3 AND book_name LIKE '%الإنجليزي%'"
    ).fetchone()[0]
    kept, drops = clean("رحم", d)
    print(f"orig={len(d)} kept={len(kept)} dropped_heads={drops}")
    assert "mill-stone" not in kept, "تسرب مادة الرحى!"
    assert "الرِّقَّةُ" in kept or "mercy" in kept, "فقدان مادة رحم!"
    print("SELF-TEST OK")
