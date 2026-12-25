#!/usr/bin/env python3
"""بناء حزمة مراجعة مختصرة لجذر واحد من bundle.json و payload.json.

الاستعمال:
    python3 scripts/sense_review_pack.py <root> [--out <path>] [--format json|md] [--stdout]

- الافتراضي يكتب JSON إلى data/review/sense_round2/packs/<root>.json ويطبع ملخصاً.
- إذا انتهى --out بـ .md (أو حُدد --format md) يُكتب Markdown.
- الملفات المصدرية (bundle/payload/archive) لا تُعدَّل؛ القراءة فقط منها.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import archive_quote_texts, normalize_quote  # noqa: E402
from gate_sense import SINGLE_STAR_RE, quote_policy_flags  # noqa: E402
import audit_sense_quality as asq  # noqa: E402

SAMPLE_OCCURRENCES = 3
SAMPLE_AYAT = 2
TAFSIR_SAMPLE_CHARS = 600


def _load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_archive_doc(root: str, base: Path = BASE):
    root_dir = base / "data" / "roots"
    p = root_dir / root[0] / f"{root}.json"
    if p.exists():
        try:
            return _load_json(p)
        except Exception:
            return None
    cands = sorted(root_dir.glob(f"*/{root}.json"))
    if not cands:
        return None
    try:
        return _load_json(cands[0])
    except Exception:
        return None


def _entry_texts(items) -> list[dict]:
    out = []
    for x in items or []:
        if isinstance(x, dict):
            out.append(
                {
                    "title": x.get("title") or x.get("book_name") or "",
                    "text": x.get("text") or x.get("definition") or "",
                }
            )
        elif isinstance(x, str):
            out.append({"title": "", "text": x})
    return out


def _mufradat_entry(muf):
    if isinstance(muf, dict):
        text = muf.get("definition") or muf.get("text") or ""
        return {"book_name": muf.get("book_name") or "", "text": text}
    if isinstance(muf, str):
        return {"book_name": "", "text": muf}
    return None


def extract_quote_pieces(old_example: str) -> list[str]:
    text = (old_example or "").replace("**", "")
    pieces = []
    for q in re.findall(r"«([^»]+)»", text):
        for p in SINGLE_STAR_RE.split(q):
            p = p.strip()
            if p:
                pieces.append(p)
    return pieces


def example_checks(
    root: str,
    s: dict,
    bundle: dict,
    archive_quotes: list[str],
    bundle_corpus: list[str] | None,
) -> dict:
    old = s.get("old_example") or ""
    if not old:
        return {
            "present": False,
            "pieces": [],
            "gate_policy_flags": [],
            "audit_example_flags": [],
        }
    hissi_quote = normalize_quote(bundle.get("hissi") or "")
    corpus = bundle_corpus or []
    pieces = []
    for p in extract_quote_pieces(old):
        np = normalize_quote(p)
        too_short = len(np) < 8
        in_hissi = bool(np) and np in hissi_quote
        in_archive = bool(np) and any(np in aq for aq in (archive_quotes or []))
        in_bundle = bool(np) and any(np in bc for bc in corpus)
        pieces.append(
            {
                "text": p,
                "normalized_prefix": np[:60],
                "too_short": too_short,
                "in_hissi": in_hissi,
                "in_archive": in_archive,
                "in_bundle": in_bundle,
                "found_gate": (not too_short) and (in_hissi or in_archive),
            }
        )
    return {
        "present": True,
        "pieces": pieces,
        "gate_policy_flags": quote_policy_flags(old),
        "audit_example_flags": asq.check_examples(root, s, corpus),
    }


def _parse_location(loc):
    try:
        parts = str(loc).split(":")
        return int(parts[0]), int(parts[1])
    except Exception:
        return None, None


def build_sense_entry(
    root: str,
    s: dict,
    bundle: dict,
    bundle_occ: dict,
    bundle_ayat: dict,
    archive_quotes: list[str],
    bundle_corpus: list[str] | None,
) -> dict:
    occs = s.get("occurrences") or []
    occ_samples = []
    ayah_samples = []
    seen_ayat = set()
    for item in occs:
        if isinstance(item, dict):
            wid = item.get("word_ayah_id")
            loc = item.get("location")
        elif isinstance(item, int) and not isinstance(item, bool):
            wid, loc = item, None
        else:
            continue
        info = bundle_occ.get(wid) or {}
        loc = loc or info.get("location")
        if len(occ_samples) < SAMPLE_OCCURRENCES:
            sample = {
                "word_ayah_id": wid,
                "location": loc,
            }
            for key in (
                "surah",
                "ayah",
                "position",
                "word_text",
                "word_plain",
                "pos",
                "form",
                "lemma_ar",
            ):
                if key in info:
                    sample[key] = info[key]
            occ_samples.append(sample)
        surah = info.get("surah")
        ayah = info.get("ayah")
        if surah is None or ayah is None:
            surah, ayah = _parse_location(loc)
        key = (surah, ayah)
        if (
            len(ayah_samples) >= SAMPLE_AYAT
            or surah is None
            or ayah is None
            or key in seen_ayat
        ):
            continue
        seen_ayat.add(key)
        ay = bundle_ayat.get(key) or {}
        ay_sample = {"surah": surah, "ayah": ayah}
        if ay:
            ay_sample["ayah_text"] = (
                ay.get("ayah_text")
                or ay.get("text_imlaei")
                or ay.get("text_uthmani")
                or ""
            )
            tafsir = ay.get("tafsir_excerpt") or ""
            if len(tafsir) > TAFSIR_SAMPLE_CHARS:
                tafsir = tafsir[:TAFSIR_SAMPLE_CHARS] + "…"
            ay_sample["tafsir_excerpt"] = tafsir
            if ay.get("tafsir_method"):
                ay_sample["tafsir_method"] = ay["tafsir_method"]
            if ay.get("tafsir_chars") is not None:
                ay_sample["tafsir_chars"] = ay["tafsir_chars"]
        ayah_samples.append(ay_sample)

    definition = s.get("definition") or ""
    development = s.get("development") or ""
    old_example = s.get("old_example")
    return {
        "sense_no": s.get("sense_no"),
        "label": s.get("label"),
        "definition": definition,
        "old_example": old_example,
        "development": development,
        "definition_refs": s.get("definition_refs") or [],
        "example_refs": s.get("example_refs") or [],
        "development_refs": s.get("development_refs") or [],
        "origin_count": s.get("origin_count"),
        "origin_no": s.get("origin_no"),
        "origin_label": s.get("origin_label"),
        "origin_basis": s.get("origin_basis"),
        "occurrences_count": len(occs),
        "lengths": {
            "definition": len(definition),
            "development": len(development),
            "old_example": len(old_example or ""),
        },
        "occurrence_samples": occ_samples,
        "ayah_samples": ayah_samples,
        "example_checks": example_checks(
            root, s, bundle, archive_quotes, bundle_corpus
        ),
    }


def build_pack(root: str, base: Path = BASE) -> dict:
    if not root or "/" in root or "\\" in root or root in (".", ".."):
        raise ValueError(f"BAD-ROOT {root!r}")
    work = base / "data" / "sense_work" / root
    bundle_path = work / "bundle.json"
    payload_path = work / "payload.json"
    if not bundle_path.exists():
        raise FileNotFoundError(f"NO-BUNDLE {bundle_path}")
    if not payload_path.exists():
        raise FileNotFoundError(f"NO-PAYLOAD {payload_path}")

    bundle = _load_json(bundle_path)
    payload = _load_json(payload_path)
    if not isinstance(bundle, dict) or not isinstance(payload, dict):
        raise ValueError("BUNDLE-OR-PAYLOAD-NOT-OBJECT")

    archive_doc = load_archive_doc(root, base)
    archive_quotes = archive_quote_texts(archive_doc)
    bundle_corpus = asq.bundle_corpus(root, base=base) or []
    bundle_occ = {
        o.get("word_ayah_id"): o
        for o in (bundle.get("occurrences") or [])
        if isinstance(o, dict) and o.get("word_ayah_id") is not None
    }
    bundle_ayat = {}
    for ay in bundle.get("ayat") or []:
        if (
            isinstance(ay, dict)
            and ay.get("surah") is not None
            and ay.get("ayah") is not None
        ):
            bundle_ayat[(ay.get("surah"), ay.get("ayah"))] = ay

    ar = bundle.get("archive") or {}
    maqayis = _entry_texts(ar.get("maqayis"))
    furuq_entries = _entry_texts(ar.get("furuq"))
    mufradat = _mufradat_entry(ar.get("mufradat"))
    lexicons = []
    for x in ar.get("lexicons") or []:
        if isinstance(x, dict):
            lexicons.append(
                {
                    "book_name": x.get("book_name") or "",
                    "chars": len(x.get("definition") or ""),
                }
            )

    senses = payload.get("senses") or []
    pack = {
        "root": root,
        "payload_meta": {
            "model": payload.get("model"),
            "generated_at": payload.get("generated_at"),
            "senses_count": len(senses),
            "occurrences_count": sum(
                len(s.get("occurrences") or []) for s in senses if isinstance(s, dict)
            ),
            "exceptions_count": len(payload.get("exceptions") or []),
        },
        "exceptions": payload.get("exceptions") or [],
        "origin_info": bundle.get("origin_info"),
        "hissi": bundle.get("hissi") or "",
        "tatawwur": bundle.get("tatawwur") or "",
        "furuq": bundle.get("furuq") or "",
        "hissi_refs": bundle.get("hissi_refs") or [],
        "tatawwur_refs": bundle.get("tatawwur_refs") or [],
        "furuq_refs": bundle.get("furuq_refs") or [],
        "archive_summary": {
            "found": ar.get("found"),
            "books": ar.get("books") or [],
            "counts": {
                "maqayis": len(maqayis),
                "furuq": len(furuq_entries),
                "mufradat": 1 if mufradat else 0,
                "lexicons": len(lexicons),
            },
            "lexicons": lexicons,
        },
        "archive": {
            "maqayis": maqayis,
            "furuq": furuq_entries,
            "mufradat": mufradat,
        },
        "senses": [
            build_sense_entry(
                root,
                s,
                bundle,
                bundle_occ,
                bundle_ayat,
                archive_quotes,
                bundle_corpus,
            )
            for s in senses
            if isinstance(s, dict)
        ],
    }
    try:
        _unused_root, warnings = asq.audit_root(payload_path, base=base)
        pack["audit_warnings"] = warnings
    except Exception as exc:
        pack["audit_warnings"] = [f"AUDIT-ERROR:{exc}"]
    return pack


def _md_text(text) -> str:
    return (text or "").strip()


def render_markdown(pack: dict) -> str:
    lines = [f"# حزمة مراجعة المعنى السياقي — {pack.get('root')}", ""]
    meta = pack.get("payload_meta") or {}
    lines.append(
        f"- المعاني: {meta.get('senses_count', 0)} | المواضع: "
        f"{meta.get('occurrences_count', 0)} | الاستثناءات: "
        f"{meta.get('exceptions_count', 0)}"
    )
    warnings = pack.get("audit_warnings") or []
    lines.append(f"- تحذيرات audit_sense_quality: {len(warnings)}")
    if warnings:
        for w in warnings:
            lines.append(f"  - {w}")
    lines += ["", "## معلومات الأصول", "", "```json"]
    lines.append(json.dumps(pack.get("origin_info"), ensure_ascii=False, indent=1))
    lines += ["```", "", "## hissi", "", _md_text(pack.get("hissi")), ""]
    lines += ["## tatawwur", "", _md_text(pack.get("tatawwur")), ""]
    lines += ["## furuq", "", _md_text(pack.get("furuq")) or "(لا يوجد)", ""]
    refs = {
        "hissi_refs": pack.get("hissi_refs") or [],
        "tatawwur_refs": pack.get("tatawwur_refs") or [],
        "furuq_refs": pack.get("furuq_refs") or [],
    }
    lines += ["## المراجع", "", "```json"]
    lines.append(json.dumps(refs, ensure_ascii=False, indent=1))
    lines += ["```", "", "## ملخص الأرشيف", ""]
    summary = pack.get("archive_summary") or {}
    lines.append("```json")
    lines.append(json.dumps(summary, ensure_ascii=False, indent=1))
    lines += ["```", ""]
    archive = pack.get("archive") or {}
    lines += ["### المقاييس", ""]
    if archive.get("maqayis"):
        for e in archive["maqayis"]:
            title = e.get("title") or ""
            lines.append(f"**{title}**" if title else "**مدخل**")
            lines.append("")
            lines.append(_md_text(e.get("text")))
            lines.append("")
    else:
        lines += ["(لا يوجد)", ""]
    lines += ["### الفروق", ""]
    if archive.get("furuq"):
        for e in archive["furuq"]:
            title = e.get("title") or ""
            lines.append(f"**{title}**" if title else "**مدخل**")
            lines.append("")
            lines.append(_md_text(e.get("text")))
            lines.append("")
    else:
        lines += ["(لا يوجد)", ""]
    lines += ["### المفردات", ""]
    muf = archive.get("mufradat")
    if muf:
        if muf.get("book_name"):
            lines.append(f"**{muf['book_name']}**")
            lines.append("")
        lines.append(_md_text(muf.get("text")))
        lines.append("")
    else:
        lines += ["(لا يوجد)", ""]

    lines += ["## المعاني الحالية", ""]
    for s in pack.get("senses") or []:
        lines.append(f"### [{s.get('sense_no')}] {s.get('label') or ''}")
        lines.append("")
        lines.append(
            f"- الأصل: count={s.get('origin_count')} no={s.get('origin_no')} "
            f"label={s.get('origin_label')} basis={s.get('origin_basis')}"
        )
        lines.append(f"- عدد المواضع: {s.get('occurrences_count', 0)}")
        lengths = s.get("lengths") or {}
        lines.append(
            f"- الأطوال: تعريف={lengths.get('definition', 0)} "
            f"تطور={lengths.get('development', 0)} "
            f"شاهد={lengths.get('old_example', 0)}"
        )
        lines += ["", "**التعريف:**", "", _md_text(s.get("definition")), ""]
        lines += ["**التطور:**", "", _md_text(s.get("development")), ""]
        old_ex = s.get("old_example")
        lines += ["**الشاهد:**", ""]
        lines.append(_md_text(old_ex) if old_ex else "(null)")
        lines.append("")
        refs_s = {
            "definition_refs": s.get("definition_refs") or [],
            "example_refs": s.get("example_refs") or [],
            "development_refs": s.get("development_refs") or [],
        }
        lines.append(f"- المراجع: `{json.dumps(refs_s, ensure_ascii=False)}`")
        ex_checks = s.get("example_checks") or {}
        if ex_checks.get("present"):
            lines.append(
                f"- فحوص الشاهد: gate={ex_checks.get('gate_policy_flags')} "
                f"| audit={ex_checks.get('audit_example_flags')}"
            )
            for piece in ex_checks.get("pieces") or []:
                lines.append(
                    f"  - «{piece.get('text')}» → hissi={piece.get('in_hissi')} "
                    f"archive={piece.get('in_archive')} "
                    f"bundle={piece.get('in_bundle')} "
                    f"too_short={piece.get('too_short')}"
                )
        lines += ["", "**عينات المواضع:**", ""]
        if s.get("occurrence_samples"):
            for o in s["occurrence_samples"]:
                wt = o.get("word_text") or ""
                lines.append(
                    f"- `{o.get('word_ayah_id')}` {o.get('location')}"
                    + (f" — {wt}" if wt else "")
                )
        else:
            lines.append("- (لا توجد)")
        lines += ["", "**عينات الآيات:**", ""]
        if s.get("ayah_samples"):
            for a in s["ayah_samples"]:
                lines.append(f"- {a.get('surah')}:{a.get('ayah')}")
                lines.append(f"  - النص: {_md_text(a.get('ayah_text'))}")
                if a.get("tafsir_excerpt"):
                    lines.append(f"  - التفسير: {_md_text(a.get('tafsir_excerpt'))}")
        else:
            lines.append("- (لا توجد)")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None, base: Path = BASE) -> int:
    ap = argparse.ArgumentParser(
        description="بناء حزمة مراجعة مختصرة لجذر من bundle.json و payload.json"
    )
    ap.add_argument("root")
    ap.add_argument("--out", help="مسار الإخراج (.json أو .md)؛ '-' للطباعة")
    ap.add_argument(
        "--format",
        choices=("json", "md"),
        default=None,
        help="تنسيق الإخراج؛ الافتراضي json أو حسب امتداد --out",
    )
    ap.add_argument(
        "--stdout", action="store_true", help="اطبع الحزمة كاملة بدلاً من كتابة ملف"
    )
    args = ap.parse_args(argv)

    try:
        pack = build_pack(args.root, base=base)
    except FileNotFoundError as exc:
        print(f"ERROR {exc}")
        return 2
    except ValueError as exc:
        print(f"ERROR {exc}")
        return 2

    out_arg = args.out
    to_stdout = args.stdout or out_arg == "-"
    out_path = None
    if out_arg and out_arg != "-":
        out_path = Path(out_arg)
    elif not to_stdout:
        out_path = (
            base / "data" / "review" / "sense_round2" / "packs" / f"{args.root}.json"
        )
    fmt = args.format
    if fmt is None:
        if out_path is not None and out_path.suffix.lower() in (".md", ".markdown"):
            fmt = "md"
        else:
            fmt = "json"

    if fmt == "md":
        content = render_markdown(pack)
    else:
        content = json.dumps(pack, ensure_ascii=False, indent=1)

    if to_stdout:
        print(content, end="" if content.endswith("\n") else "\n")
        return 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    meta = pack.get("payload_meta") or {}
    print(
        f"PACK {args.root}: senses={meta.get('senses_count', 0)} "
        f"occurrences={meta.get('occurrences_count', 0)} "
        f"warnings={len(pack.get('audit_warnings') or [])} -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
