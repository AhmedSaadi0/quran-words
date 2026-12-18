#!/usr/bin/env python3
"""إصلاح بنيوي للمصادر — المراحل الأربع (تشغيل: python3 scripts/repair_sources_phase1.py [--steps 1,2,3,4] [--dry-run] [--skip-network]).

1) المسارات: build_evidence_bundle.py يقرأ من النسخ الصفحية النظيفة
   (maqayis_21710/basair_9856/mutarak_1417) + أرشفة النسخ المهملة إلى data/legacy_archive/.
2) BOM + الدامغاني: فتح utf-8-sig + إعادة تقسيم damghani_0034085 على مداخل الوجوه.
3) جلب ترقيعي: 8 صفحات basair + صفحتا damghani_17783 + الجذور الـ20 الصفرية.
4) توفيق MANIFEST.json و README.md مع القرص.
"""

import argparse
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SJ = BASE / "data" / "sources_json"
SR = BASE / "data" / "sources_raw"
LEGACY = BASE / "data" / "legacy_archive"
DIAC = set("ًٌٍَُِّْٰـ")

LEGACY_FILES = [
    "furuq_JK006960.json",
    "maqayis_JK008008.json",
    "nuzha_JK007134.json",
    "umda_Sham19Y0017829.json",
    "basair_0009856.json",
    "mutarak_0001417.json",
]

ZERO_ROOTS = [
    "شتو",
    "نحب",
    "شكس",
    "غطو",
    "هبو",
    "رخو",
    "نبط",
    "لقى",
    "ينع",
    "وكز",
    "سيب",
    "أثث",
    "غوط",
    "وأد",
    "زهد",
    "معى",
    "ورى",
    "عطف",
    "شفع",
    "شكل",
]


def norm(t: str) -> str:
    t = "".join(c for c in (t or "") if c not in DIAC)
    return re.sub(r"[أإآ]", "ا", t)


def log(*a):
    print(*a, flush=True)


# ---------- 1) المسارات ----------
def step1(dry=False):
    log("== خطوة 1: المسارات والأرشفة ==")
    LEGACY.mkdir(parents=True, exist_ok=True)
    moved = []
    for fn in LEGACY_FILES:
        src = SJ / fn
        dst = LEGACY / fn
        if src.exists() and not dst.exists():
            if not dry:
                shutil.move(str(src), str(dst))
            moved.append(fn)
    if not dry:
        (LEGACY / "README.md").write_text(
            "# أرشيف النسخ المهملة\n\nنُقلت إلى هنا لعزلها عن الاستهلاك:\n\n"
            + "".join(f"- `{f}`\n" for f in LEGACY_FILES)
            + "\nالنسخ المعتمدة: `maqayis_21710`/`basair_9856`/`mutarak_1417`/`umda_17829`/`furuq_salim_10414`/`nuzha_6334`.\n",
            encoding="utf-8",
        )
    log(f"  أُرشف: {moved if moved else 'لا جديد (موجود مسبقًا)'}")

    # ترقيع build_evidence_bundle.py
    bep = BASE / "scripts" / "build_evidence_bundle.py"
    txt = bep.read_text(encoding="utf-8")
    if "maqayis_21710.json" in txt:
        log("  build_evidence_bundle.py محدّث مسبقًا — تخطي الترقيع")
        return
    bep.with_suffix(".py.bak").write_text(txt, encoding="utf-8")
    old_block = """con = sqlite3.connect(BASE / "data" / "quran_words.db")
midx = json.load(open(BASE / "data" / "maqayis_index.json", encoding="utf-8"))
mtext = open(
    BASE / "data/sources/0395IbnFarisQazwini.MucjamMaqayis.JK008008-ara1.txt",
    encoding="utf-8",
).read()


def maq_entry(key):
    i = mtext.find(f"( {key} )")
    if i < 0:
        i = mtext.find(f"({key})")
    if i < 0:
        # عناوين مشطورة: "( X / ~~)" أو "( X" بلا إغلاق (مثل: جبل، بدع، بوب)
        m = re.search(r"\\(\\s*" + re.escape(key) + r"\\s*(?:/|\\n)", mtext)
        if m:
            i = m.start()
    if i < 0:
        i = mtext.find(key + " )")
    if i < 0:
        return None
    # بتر عند أول عنوان مدخل تالٍ (§13.5: منع زحف المواد الدخيلة) بدل النافذة العمياء
    start = i + len(key) + 3
    nxt = re.search(r"\\(\\s*[ء-ي]{1,4}\\s*\\)", mtext[start : start + 4500])
    end = start + nxt.start() if nxt else i + 4500
    seg = mtext[i:end]
    seg = re.sub(r"^#\\s?", "", seg, flags=re.M)
    seg = re.sub(r"[\\^~%@]+", " ", seg)
    seg = re.sub(r"MS\\d+|ms\\d+|PageV\\d+P\\d+|@\\d+@|@QB@|@QE@", " ", seg)
    return re.sub(r"\\s+", " ", seg).strip()[:4500]"""
    new_block = '''con = sqlite3.connect(BASE / "data" / "quran_words.db")
midx = json.load(open(BASE / "data" / "maqayis_index.json", encoding="utf-8-sig"))
_MAQ = json.load(
    open(BASE / "data/sources_json/maqayis_21710.json", encoding="utf-8-sig")
)["entries"]
_MAQ_IX = {}
for _e in _MAQ:
    _k = re.sub(r"\\s+", "", norm(_e.get("title", "")))
    if _k and _k not in _MAQ_IX:
        _MAQ_IX[_k] = _e


def _pages_index(slug):
    d = json.load(open(BASE / "data" / "sources_json" / f"{slug}.json", encoding="utf-8-sig"))
    return d.get("entries", [])


_BASAIR = None
_MUTARAK = None


def _lazy_pages(which):
    global _BASAIR, _MUTARAK
    if which == "basair_9856" and _BASAIR is None:
        _BASAIR = _pages_index("basair_9856")
    if which == "mutarak_1417" and _MUTARAK is None:
        _MUTARAK = _pages_index("mutarak_1417")
    return _BASAIR if which == "basair_9856" else _MUTARAK


def search_source_pages(slug, root, limit=4):
    """بحث مطبَّع في النسخة الصفحية النظيفة — يعيد [{title,print_page,text}]."""
    out = []
    nroot = re.sub(r"\\s+", "", norm(root))
    for e in _lazy_pages(slug):
        hay = norm(e.get("title", "") + " " + e.get("text", "")[:4000])
        if nroot and nroot in re.sub(r"\\s+", "", hay):
            out.append(
                {"title": e.get("title", "")[:120], "print_page": e.get("print_page"),
                 "text": e.get("text", "")[:1500]}
            )
            if len(out) >= limit:
                break
    return out


def maq_entry(key):
    # النسخة الصفحية النظيفة أولًا (مطابقة عنوان مطبَّعة)
    nk = re.sub(r"\\s+", "", norm(key))
    e = _MAQ_IX.get(nk)
    if e:
        return (e.get("text", "") + f" [مقاييس ص{e.get('print_page')}]").strip()[:4500]
    return None'''
    assert old_block in txt, "كتلة maq_entry الأصلية تغيّرت — راجع الملف يدويًا"
    txt = txt.replace(old_block, new_block)
    # إرفاق hits البصائر/المعترك في الحزمة (متوافق رجعيًا: مفاتيح جديدة فقط)
    old_bundle = """            "masadir": masadir,
            "derivatives": [{"form": f, "pattern": p, "type": t} for f, p, t in deriv],"""
    new_bundle = """            "masadir": masadir,
            "derivatives": [{"form": f, "pattern": p, "type": t} for f, p, t in deriv],
            "basair_hits": search_source_pages("basair_9856", r),
            "mutarak_hits": search_source_pages("mutarak_1417", r),"""
    assert old_bundle in txt
    txt = txt.replace(old_bundle, new_bundle)
    if not dry:
        bep.write_text(txt, encoding="utf-8")
    log("  رُقّع build_evidence_bundle.py (نسخ نظيفة + utf-8-sig + hits جديدة)")
    # فحص نحوي سريع
    import py_compile

    if not dry:
        py_compile.compile(str(bep), doraise=True)
        log("  py_compile: OK")


# ---------- 2) BOM + الدامغاني ----------
def step2(dry=False):
    log("== خطوة 2: BOM وتقسيم الدامغاني ==")
    for rel in ["scripts/scan_furuq.py", "scripts/gate_root.py"]:
        p = BASE / rel
        t = p.read_text(encoding="utf-8")
        t2 = t.replace('encoding="utf-8")', 'encoding="utf-8-sig")')
        if t2 != t:
            if not dry:
                p.with_suffix(".py.bak").write_text(t, encoding="utf-8")
                p.write_text(t2, encoding="utf-8")
            log(f"  {rel}: utf-8 -> utf-8-sig")
        else:
            log(f"  {rel}: لا حاجة")
    # إصلاح مسار الاستئناف في fetch_ketabonline.py (كان يكرر القاموس بدل blocks)
    fk = BASE / "scripts" / "fetch_ketabonline.py"
    fkt = fk.read_text(encoding="utf-8")
    if 'json.loads(fp.read_text(encoding="utf-8"))["blocks"]' not in fkt:
        old_ln = 'blocks = json.loads(fp.read_text(encoding="utf-8"))'
        assert old_ln in fkt, "سطر الاستئناف تغيّر — راجع fetch_ketabonline.py"
        if not dry:
            fk.with_suffix(".py.bak").write_text(fkt, encoding="utf-8")
            fk.write_text(fkt.replace(old_ln, old_ln + '["blocks"]'), encoding="utf-8")
        log("  fetch_ketabonline.py: إصلاح unpack الاستئناف")
    else:
        log("  fetch_ketabonline.py: مُصلح مسبقًا")
    # إعادة بناء damghani_0034085 على مداخل الوجوه
    raw = (
        BASE / "data/sources/0478IbnMuhammadDamghani.QamusQuran.ShamAY0034085-ara1.txt"
    )
    t = raw.read_text(encoding="utf-8-sig", errors="ignore").replace("\ufeff", "")
    t = re.sub(r"(?m)^#META#[^\n]*\n", "", t)
    wujuh = re.compile(
        r"(?m)^(?:#|~~)\s?([ء-ي ()0-9]{1,28}?)\s*على\s*\S{1,12}\s*(?:أوجه|اوجه|وجها|وجه)\b"
    )
    marks = [
        m
        for m in wujuh.finditer(t)
        if not re.search(r"قال|قوله|سورة|تعالى|فوجه", m.group(0))
    ]
    log(f"  مداخل وجوه مرصودة: {len(marks)}")
    entries = []
    for i, m in enumerate(marks):
        seg = t[
            m.start() : marks[i + 1].start() if i + 1 < len(marks) else m.start() + 6000
        ]
        lines = []
        for ln in seg.splitlines():
            ln = re.sub(r"^#\s?", "", ln).rstrip()
            ln = re.sub(r"~~", "", ln)
            if ln.strip():
                lines.append(ln)
        body = re.sub(r"\s+", " ", " ".join(lines)).strip()
        body = re.sub(r"PageV\d+P\d+", " ", body)
        title = re.sub(r"\s+", " ", m.group(0).lstrip("# ").strip())[:140]
        if len(body) >= 30:
            entries.append(
                {
                    "id": f"damghani_0034085-{len(entries):05d}",
                    "title": title,
                    "text": body,
                }
            )
    log(
        f"  مداخل صالحة: {len(entries)} (مثال: {entries[0]['title'] if entries else '-'})"
    )
    if not dry:
        oldp = SJ / "damghani_0034085.json"
        if oldp.exists():
            shutil.copy(str(oldp), str(LEGACY / "damghani_0034085.before_fix.json"))
        oldp.write_text(
            json.dumps(
                {
                    "meta": {
                        "slug": "damghani_0034085",
                        "src": raw.name,
                        "n_entries": len(entries),
                        "method": "wujuh_split",
                        "note": "تقسيم على مداخل الوجوه بدل CHECK؛ نقص معلن في الأصل ص426-450",
                    },
                    "entries": entries,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        log(f"  كُتب {oldp} ({len(entries)} مدخلًا)")


# ---------- 3) الجلب الترقيعي ----------
def _run(cmd, **kw):
    log("  $ " + " ".join(cmd))
    r = subprocess.run(cmd, cwd=str(BASE), capture_output=True, text=True, **kw)
    tail = (r.stdout or "")[-1500:]
    if tail:
        print(tail)
    if r.returncode != 0:
        log("  ! خرج:", r.returncode, (r.stderr or "")[-500:])
    return r.returncode


def step3(dry=False, skip_net=False):
    log("== خطوة 3: الجلب الترقيعي ==")
    if dry or skip_net:
        log("  (تخطي الشبكة — أوامر فقط)")
    # 3أ: بصائر — استئناف يملأ الـ8 الساقطة
    if not (dry or skip_net):
        _run([sys.executable, "scripts/fetch_shamela.py", "9856", "basair_9856"])
        _run(
            [
                sys.executable,
                "scripts/fetch_ketabonline.py",
                "17783",
                "damghani_17783",
                "قاموس القرآن",
                "الدامغاني",
            ]
        )
    else:
        log(
            "  $ python3 scripts/fetch_shamela.py 9856 basair_9856  # يملأ 1856-58/2044-45/2100/2156-57"
        )
        log(
            "  $ python3 scripts/fetch_ketabonline.py 17783 damghani_17783 ...  # يملأ 1,2,442,443"
        )
    # 3ب: مصطلحات موسعة للجذور الصفرية من القاعدة
    con = sqlite3.connect(BASE / "data" / "quran_words.db")
    terms = {}
    for r in ZERO_ROOTS:
        rows = con.execute(
            """SELECT w.text, COUNT(*) c FROM word_morphology wm
               JOIN word_ayah wa ON wa.id=wm.word_ayah_id
               JOIN words w ON w.id=wa.word_id
               JOIN roots rt ON rt.id=wm.root_id
               WHERE rt.root=? GROUP BY w.text ORDER BY c DESC LIMIT 4""",
            (r,),
        ).fetchall()
        qs = [w for w, _ in rows] + [r]
        seen, uq = set(), []
        for q in qs:
            if q not in seen:
                seen.add(q)
                uq.append(q)
        terms[r] = uq[:4]
    tp = Path("/tmp/opencode/terms_patch20.json")
    if not dry:
        tp.parent.mkdir(parents=True, exist_ok=True)
        tp.write_text(json.dumps(terms, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  مصطلحات: {tp} ({sum(len(v) for v in terms.values())} مصطلحًا لـ20 جذرًا)")
    if not (dry or skip_net):
        _run(
            [
                sys.executable,
                "scripts/fetch_shamela_roots.py",
                "--book",
                "9776",
                "--terms",
                str(tp),
                "--max-pages",
                "8",
                "--delay",
                "1.0",
            ]
        )
    else:
        log(
            "  $ python3 scripts/fetch_shamela_roots.py --book 9776 --terms /tmp/opencode/terms_patch20.json --max-pages 8"
        )


# ---------- 4) Manifest + README ----------
def step4(dry=False):
    log("== خطوة 4: توفيق Manifest وREADME ==")
    man_p = SJ / "MANIFEST.json"
    man = json.loads(man_p.read_text(encoding="utf-8"))
    fetch_new = man.setdefault("fetch_new", {})
    disk = {
        "basair_9856": (
            len(json.load(open(SJ / "basair_9856.json", encoding="utf-8"))["entries"]),
            2796,
        ),
        "mutarak_1417": (
            len(json.load(open(SJ / "mutarak_1417.json", encoding="utf-8"))["entries"]),
            1547,
        ),
        "maqayis_21710": (
            len(
                json.load(open(SJ / "maqayis_21710.json", encoding="utf-8"))["entries"]
            ),
            2694,
        ),
        "qamus_7283": (
            len(json.load(open(SJ / "qamus_7283.json", encoding="utf-8"))["entries"]),
            1333,
        ),
        "khasais_9986": (
            len(json.load(open(SJ / "khasais_9986.json", encoding="utf-8"))["entries"]),
            1357,
        ),
        "hawi_1736": (
            len(json.load(open(SJ / "hawi_1736.json", encoding="utf-8"))["entries"]),
            582,
        ),
        "furuq_salim_10414": (
            len(
                json.load(open(SJ / "furuq_salim_10414.json", encoding="utf-8"))[
                    "entries"
                ]
            ),
            293,
        ),
        "nuzha_6334": (
            len(json.load(open(SJ / "nuzha_6334.json", encoding="utf-8"))["entries"]),
            565,
        ),
        "umda_17829": (
            len(json.load(open(SJ / "umda_17829.json", encoding="utf-8"))["entries"]),
            1752,
        ),
    }
    for slug, (ent, pg) in disk.items():
        e = fetch_new.setdefault(slug, {})
        e.update(
            {
                "entries": ent,
                "pages": pg,
                "status": "done_validated"
                if slug in ("maqayis_21710", "furuq_salim_10414")
                else "done",
            }
        )
    fetch_new.pop("pending", None)
    dam = json.load(open(SJ / "damghani_0034085.json", encoding="utf-8"))
    man.setdefault("special", {})["damghani_0034085_rebuilt"] = {
        "entries": dam["meta"]["n_entries"],
        "method": "wujuh_split",
        "status": "done",
        "note": "أُعيد التقسيم على الوجوه؛ النقص ص426-450 من الأصل نفسه",
    }
    man["special"]["damghani_ketabonline_17783"] = {
        "note": "مجلوب (496 صفحة خام + JSON أبواب)، يُستخدم للأبواب لا للمداخل",
        "status": "exists_babs_only",
    }
    man["legacy_archive"] = {
        "files": LEGACY_FILES,
        "note": "نسخ مهملة معزولة — لا تُستخدم في البناء",
    }
    if not dry:
        man_p.write_text(
            json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    log("  MANIFEST: كل الأقسام done + أرشيف موثّق")

    rd = SJ / "README.md"
    rdt = rd.read_text(encoding="utf-8")
    rdt = rdt.replace(
        "| `damghani_0034085.json` | قاموس القرآن | الدامغاني — **ناقص (8 مداخل)** |",
        "| `damghani_0034085.json` | قاموس القرآن | الدامغاني / سيد الأهل / العلم للملايين ط3 (مقسّم على الوجوه) |",
    )
    rdt = rdt.replace(
        "الدامغاني البديل `ketabonline/17783` لم يُجلب بعد؛",
        "الدامغاني البديل `ketabonline/17783` مجلوب خامًا (496 صفحة، 29 بابًا)؛ والنسخ المهملة في `data/legacy_archive/`؛",
    )
    if not dry:
        rd.write_text(rdt, encoding="utf-8")
    log("  README: حُدّثت سطور الدامغاني والأرشيف")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", default="1,2,3,4")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-network", action="store_true")
    ns = ap.parse_args()
    steps = {s.strip() for s in ns.steps.split(",")}
    if "1" in steps:
        step1(ns.dry_run)
    if "2" in steps:
        step2(ns.dry_run)
    if "3" in steps:
        step3(ns.dry_run, ns.skip_network)
    if "4" in steps:
        step4(ns.dry_run)
    log("DONE")


if __name__ == "__main__":
    main()
