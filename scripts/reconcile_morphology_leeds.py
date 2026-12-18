#!/usr/bin/env python3
"""مطابقة جداول الصرف (derivatives/masadir) مع مدونة ليدز للقرآن v0.4 كمرجع ذهبي.

الاستعمال:
  python3 scripts/reconcile_morphology_leeds.py --root رحم
  python3 scripts/reconcile_morphology_leeds.py --full [--out /tmp/opencode/leeds_diff.json]

تحويل الوسوم (المعتمد):
  VN -> مصدر صريح | ACT+PCPL -> اسم فاعل | PASS+PCPL -> اسم مفعول
  ADJ -> صفة | N+PL -> جمع | V -> فعل | N -> اسم
الربط: word_ayah.location بصيغة s:a:w تطابق مواقع ليدز.
"""

import argparse
import json
import re
import shutil
import sqlite3
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CANON = (
    BASE / "data" / "sources_raw" / "corpus_leeds" / "quranic-corpus-morphology-0.4.txt"
)
LEGACY = BASE / "data" / "quranic-corpus-morphology-0.4.txt"

BW = {
    "ا": "A",
    "أ": ">",
    "إ": "<",
    "آ": "|",
    "ء": "'",
    "ب": "b",
    "ت": "t",
    "ث": "v",
    "ج": "j",
    "ح": "H",
    "خ": "x",
    "د": "d",
    "ذ": "*",
    "ر": "r",
    "ز": "z",
    "س": "s",
    "ش": "$",
    "ص": "S",
    "ض": "D",
    "ط": "T",
    "ظ": "Z",
    "ع": "E",
    "غ": "g",
    "ف": "f",
    "ق": "q",
    "ك": "k",
    "ل": "l",
    "م": "m",
    "ن": "n",
    "ه": "h",
    "و": "w",
    "ي": "y",
    "ى": "Y",
    "ة": "p",
    "ؤ": "&",
    "ئ": "}",
}


def bw_root(ar):
    return "".join(BW.get(c, "?") for c in ar)


def nrm_root(s):
    return re.sub(r"[>|<&}|']", "'", s or "").replace("Y", "y")


def ensure_file():
    if not CANON.exists():
        if LEGACY.exists():
            CANON.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(LEGACY), str(CANON))
            print(f"copied legacy -> {CANON}", flush=True)
        else:
            sys.exit("ملف ليدز غائب: نزّله إلى " + str(CANON))


def parse_leeds():
    locs = {}
    n = 0
    with open(CANON, encoding="utf-8") as f:
        for ln in f:
            if not ln.startswith("(") or "\t" not in ln:
                continue
            parts = ln.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            m = re.match(r"\((\d+):(\d+):(\d+):(\d+)\)", parts[0])
            if not m:
                continue
            s, a, w, sg = map(int, m.groups())
            feats = parts[3].split("|")
            if feats[0] != "STEM" or len(feats) < 2:
                continue
            pos = feats[1].split(":")[-1]
            tags = set(feats[2:])
            root = next((t[5:] for t in tags if t.startswith("ROOT:")), None)
            locs[(s, a, w)] = {"pos": pos, "tags": sorted(tags), "root": root}
            n += 1
    return locs, n


LEXICAL = {"N", "ADJ", "V"}


def leeds_type(e):
    t, p = e["tags"], e["pos"]
    if p == "PN":
        return "علم"
    if p not in LEXICAL:
        return "other:" + p
    if "VN" in t:
        return "مصدر صريح"
    if "ACT" in t and "PCPL" in t:
        return "اسم فاعل"
    if "PASS" in t and "PCPL" in t:
        return "اسم مفعول"
    num_p = any(re.fullmatch(r"[MF][P]", x) for x in t)
    if p == "ADJ":
        return "صفة-جمع" if num_p else "صفة"
    if p == "N":
        return "جمع" if num_p else "اسم"
    if p == "V":
        return "فعل"
    return "other:" + p


OURS = {
    "اسم فاعل": "اسم فاعل",
    "اسم فاعل مؤنث": "اسم فاعل",
    "اسم مفعول": "اسم مفعول",
    "اسم مفعول مؤنث": "اسم مفعول",
    "صفة مشبهة/مبالغة": "صفة",
    "صيغة مبالغة": "صفة",
    "صيغة مبالغة/آلة": "صفة",
    "جمع تكسير": "جمع",
    "جمع": "جمع",
    "اسم مرة/هيئة": "مصدر",
    "مصدر": "مصدر",
}


def norm_ours(dtype):
    return OURS.get((dtype or "").strip(), "other:" + (dtype or "?"))


def locations_for_word(con, word_id):
    return con.execute(
        """SELECT wa.location, a.surah, a.ayah FROM word_ayah wa
           JOIN ayat a ON a.id=wa.ayah_id WHERE wa.word_id=?""",
        (word_id,),
    ).fetchall()


def check_derivatives(con, locs, root=None):
    q = """SELECT d.id, d.root, d.form_ar, d.pattern, d.derivative_type,
                  d.is_quranic, d.example_word_id FROM derivatives d"""
    args = ()
    if root:
        q += " WHERE d.root=? OR d.root_id=(SELECT id FROM roots WHERE root=?)"
        args = (root, root)
    rows = con.execute(q, args).fetchall()
    res = []
    for did, dr, form, pat, dt, iq, exw in rows:
        item = {
            "id": did,
            "root": dr,
            "form": form,
            "pattern": pat,
            "dtype": dt,
            "ours": norm_ours(dt),
            "quranic": bool(iq),
        }
        if not iq or not exw:
            item["verdict"] = "غير قرآني — خارج نطاق ليدز"
            res.append(item)
            continue
        locs_w = locations_for_word(con, exw)
        if not locs_w:
            item["verdict"] = "لا مواقع للكلمة الشاهدة"
            res.append(item)
            continue
        votes, roots_ok, roots_bad = Counter(), 0, 0
        for loc, s, a in locs_w:
            try:
                w = int(str(loc).split(":")[2])
            except Exception:
                continue
            e = locs.get((s, a, w))
            if not e:
                continue
            lt = leeds_type(e)
            if lt == "علم" or lt.startswith("other:"):
                continue
            votes[lt] += 1
            if nrm_root(e["root"]) == nrm_root(bw_root(dr)):
                roots_ok += 1
            else:
                roots_bad += 1
                item.setdefault("leeds_roots", []).append(e["root"])
        if not votes:
            item["verdict"] = "لا تغطية ليدز لمواقع الشاهد"
        else:
            top, _n = votes.most_common(1)[0]
            item.update(
                {
                    "leeds": top,
                    "leeds_dist": dict(votes),
                    "root_ok": roots_ok,
                    "root_bad": roots_bad,
                }
            )
            base_top = top.split("-")[0]
            if base_top == item["ours"] or (
                item["ours"] == "مصدر" and base_top == "اسم"
            ):
                item["verdict"] = "مطابق"
            elif len(votes) > 1:
                item["verdict"] = "سياقي (أصوات منقسمة)"
            else:
                item["verdict"] = "مخالف"
        res.append(item)
    return res


def check_masadir(con, locs, root=None):
    q = "SELECT m.id, m.root, m.masdar_ar, m.pattern, m.is_attested FROM masadir m"
    args = ()
    if root:
        q += " WHERE m.root=? OR m.root_id=(SELECT id FROM roots WHERE root=?)"
        args = (root, root)
    out = []
    for mid, mr, ma, pat, att in con.execute(q, args).fetchall():
        item = {
            "id": mid,
            "root": mr,
            "masdar": ma,
            "pattern": pat,
            "attested": bool(att),
        }
        if not att:
            item["verdict"] = "غير مشهود — خارج نطاق ليدز"
            out.append(item)
            continue
        wids = con.execute(
            """SELECT DISTINCT wa.word_id FROM word_masdar wm
               JOIN word_ayah wa ON wa.id=wm.word_ayah_id WHERE wm.masdar_id=?""",
            (mid,),
        ).fetchall()
        votes = Counter()
        for (wid,) in wids:
            for loc, s, a in locations_for_word(con, wid):
                try:
                    w = int(str(loc).split(":")[2])
                except Exception:
                    continue
                e = locs.get((s, a, w))
                if e:
                    votes[leeds_type(e)] += 1
        item["leeds_dist"] = dict(votes)
        item["verdict"] = (
            "مصدر صريح في ليدز"
            if votes.get("مصدر صريح")
            else ("اسم غير موسوم VN" if votes else "لا تغطية ليدز")
        )
        out.append(item)
    return out


def report_root(root, der, mas):
    print(f"===== تقرير {root} =====")
    print(f"--- derivatives ({len(der)} صفًا) ---")
    for d in der:
        extra = ""
        if "leeds" in d:
            extra = f" | ليدز={d['leeds']} {d['leeds_dist']} جذر:{d['root_ok']}/{d['root_bad']}"
        print(
            f"  {d['form']} [{d['pattern']}] نحن={d['ours']} ({d['dtype']}){extra} => {d['verdict']}"
        )
    print(f"--- masadir ({len(mas)} صفوف) ---")
    for m in mas:
        print(
            f"  {m['masdar']} [{m['pattern']}] مشهود={m['attested']} ليدز={m.get('leeds_dist')} => {m['verdict']}"
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--out")
    ns = ap.parse_args()
    ensure_file()
    locs, nseg = parse_leeds()
    print(f"leeds segments={nseg} (canonical: {CANON})", flush=True)
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    if ns.root:
        report_root(
            ns.root,
            check_derivatives(con, locs, ns.root),
            check_masadir(con, locs, ns.root),
        )
    if ns.full:
        der = check_derivatives(con, locs)
        mas = check_masadir(con, locs)
        v = Counter(d["verdict"] for d in der)
        mv = Counter(m["verdict"] for m in mas)
        q = [d for d in der if d.get("quranic") and d.get("leeds")]
        print(f"derivatives: total={len(der)} quranic_checked={len(q)}")
        print("  verdicts:", dict(v))
        print(f"masadir: total={len(mas)}")
        print("  verdicts:", dict(mv))
        bad = [d for d in q if d["verdict"] == "مخالف"]
        pat = Counter((d["ours"], d["leeds"]) for d in bad)
        print(f"mismatches={len(bad)}; top patterns:")
        for k, c in pat.most_common(15):
            print(f"  نحن={k[0]} × ليدز={k[1]} : {c}")
        rb = sum(d.get("root_bad", 0) for d in q)
        print(f"root-disagreements (leeds ROOT vs ours): {rb}")
        if ns.out:
            Path(ns.out).write_text(
                json.dumps(
                    {"derivatives": der, "masadir": mas}, ensure_ascii=False, indent=1
                ),
                encoding="utf-8",
            )
            print("wrote", ns.out)


if __name__ == "__main__":
    main()
