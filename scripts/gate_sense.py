#!/usr/bin/env python3
"""بوابة قبول طبقة المعنى السياقي.

الاستخدام: python3 scripts/gate_sense.py <payload.json> <root>
تعيد 0 عند PASS (مع طباعة التحذيرات غير المانعة)، 1 عند FAIL.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import (  # noqa: E402
    ALLOWED_EXCEPTION_REASONS,
    ALLOWED_ORIGIN_BASIS,
    BANNED_NEGATIVE,
    DEV_SOURCES,
    archive_has_source,
    archive_quote_texts,
    has_source_material_dev,
    load_archive,
    load_surahs,
    normalize_ar,
    normalize_quote,
    origin_info,
    parse_ayah_ref,
    parse_refs,
    resolve_root,
    ro_connect,
    root_occurrences,
)

REQUIRED_SENSE_KEYS = {
    "sense_no",
    "label",
    "definition",
    "old_example",
    "development",
    "definition_refs",
    "example_refs",
    "development_refs",
    "origin_count",
    "origin_no",
    "origin_label",
    "origin_basis",
    "occurrences",
}
MAX_DEF = 1500
MIN_DEF = 80
MAX_DEV = 2000
MIN_DEV = 100
MAX_EX = 800
WARN_PREFIXES = ("ORIGIN-COUNT-INFERRED", "ORIGIN-COUNT-NOT-FIRST-LINE")

ALLOWED_CHARS = set(
    " \t\n\r،؛؟!«»“”‘’()[]{}:;.,-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ"
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹"
)
NONARABIC_RE = re.compile(
    r"[^\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF0-9\s"
    r"،؛؟!«»“”‘’()\[\]{}:;.,\-–—_=+*∗&%$#@/\\|\"'`~^<>…﴿﴾ٰ٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹]"
)


def _is_warning(flag: str) -> bool:
    return flag.startswith(WARN_PREFIXES)


def _brackets(text: str):
    return [m.strip() for m in re.findall(r"\[(.*?)\]", text or "") if m.strip()]


def _refs_parity(text: str, refs):
    used = {normalize_ar(x) for x in _brackets(text)}
    have = {normalize_ar(x) for x in (refs or []) if isinstance(x, str)}
    missing = sorted(used - have)
    orphan = sorted(have - used)
    return missing, orphan


def _content_checks(text, field, flags):
    if re.search(r"^\s*[-*]\s+", text or "", re.MULTILINE):
        flags.append(f"BULLET-LIST-{field}")
    if BANNED_NEGATIVE.search(text or ""):
        flags.append(f"NEGATIVE-FILLER-{field}")
    bad = sorted(set(NONARABIC_RE.findall(text or "")))
    if bad:
        flags.append(f"NONARABIC-{field}:{''.join(bad[:8])}")


def _quote_checks(old_example, archive_quotes, hissi_quote, flags):
    if not old_example:
        return
    quotes = re.findall(r"«([^»]+)»", old_example)
    if not quotes:
        flags.append("EXAMPLE-NOT-QUOTED")
        return
    for q in quotes:
        pieces = [p for p in re.split(r"[*]", q) if p.strip()]
        for p in pieces:
            np = normalize_quote(p)
            if len(np) < 8:
                flags.append("EXAMPLE-QUOTE-TOO-SHORT")
                continue
            found = np in hissi_quote or any(np in aq for aq in archive_quotes)
            if not found:
                flags.append(f"EXAMPLE-NOT-IN-ARCHIVE:{np[:40]}")


def gate_payload(payload, root, con=None, verbose=False):
    own = con is None
    con = con or ro_connect()
    flags, warnings = [], []

    def add(f):
        if f not in flags:
            flags.append(f)

    try:
        if not isinstance(payload, dict):
            return ["SCHEMA-NOT-OBJECT"], []
        for k in ("root", "model", "generated_at", "senses"):
            if k not in payload:
                add(f"MISSING-KEY:{k}")
        if flags:
            return flags, warnings
        rid, db_root = resolve_root(con, root)
        if not rid or not db_root:
            return ["NO-SUCH-ROOT"], []
        db_root = str(db_root)
        if str(payload.get("root", "")).strip() != db_root:
            add("ROOT-MISMATCH")
        if not isinstance(payload.get("model"), str) or not payload["model"].strip():
            add("MODEL-MISSING")
        try:
            date.fromisoformat(str(payload.get("generated_at")))
        except Exception:
            add("BAD-GENERATED-AT")
        senses = payload.get("senses")
        if not isinstance(senses, list) or not senses:
            add("SENSES-EMPTY")
            return flags, warnings

        row = con.execute(
            "SELECT hissi, hissi_refs FROM root_ai_summary WHERE root_id=?", (rid,)
        ).fetchone()
        if not row:
            add("NO-SUMMARY")
            return flags, warnings
        hissi = row["hissi"] or ""
        hissi_refs = parse_refs(row["hissi_refs"])
        hissi_refs_norm = {normalize_ar(x) for x in hissi_refs}
        info = origin_info(hissi)
        archive = load_archive(db_root)
        archive_quotes = archive_quote_texts(archive)
        hissi_quote = normalize_quote(hissi)
        by_id, by_norm = load_surahs(con)
        occ_rows = root_occurrences(con, rid)
        occ_map = {o["word_ayah_id"]: o for o in occ_rows}

        assigned = {}
        sense_nos = []
        root_origin_counts = set()
        root_bases = set()

        for idx, s in enumerate(senses):
            tag = f"sense[{idx}]"
            if not isinstance(s, dict):
                add(f"{tag}:NOT-OBJECT")
                continue
            missing = REQUIRED_SENSE_KEYS - set(s)
            if missing:
                add(f"{tag}:MISSING-KEYS:{','.join(sorted(missing))}")
                continue
            sn = s.get("sense_no")
            if not isinstance(sn, int) or isinstance(sn, bool):
                add(f"{tag}:BAD-SENSE-NO")
            else:
                if sn in sense_nos:
                    add(f"DUPLICATE-SENSE-NO:{sn}")
                sense_nos.append(sn)
                tag = f"sense[{sn}]"

            label = s.get("label")
            if not isinstance(label, str) or not (1 <= len(label.strip()) <= 80):
                add(f"{tag}:BAD-LABEL")
            elif "-" in label or "\n" in label:
                add(f"{tag}:LABEL-STYLE")

            raw_def, raw_dev = s.get("definition"), s.get("development")
            definition = raw_def if isinstance(raw_def, str) else ""
            development = raw_dev if isinstance(raw_dev, str) else ""
            old_example = s.get("old_example")
            if not isinstance(raw_def, str) or not (MIN_DEF <= len(definition) <= MAX_DEF):
                add(f"{tag}:LEN-DEFINITION:{len(definition)}")
            if not isinstance(raw_dev, str) or not (MIN_DEV <= len(development) <= MAX_DEV):
                add(f"{tag}:LEN-DEVELOPMENT:{len(development)}")
            if old_example is not None and (not isinstance(old_example, str) or len(old_example) > MAX_EX or not old_example.strip()):
                add(f"{tag}:LEN-OLD-EXAMPLE")
                old_example = old_example if isinstance(old_example, str) else None
            old_example_text = old_example if isinstance(old_example, str) else ""

            for field, text in (("definition", definition), ("development", development)):
                _content_checks(text, field, flags)
            if old_example_text:
                old_example = old_example_text
                _content_checks(old_example, "old_example", flags)
                _quote_checks(old_example, archive_quotes, hissi_quote, flags)

            # refs
            def_refs = s.get("definition_refs")
            ex_refs = s.get("example_refs") or []
            dev_refs = s.get("development_refs")
            if not isinstance(def_refs, list) or not all(isinstance(x, str) for x in def_refs):
                add(f"{tag}:BAD-DEFINITION-REFS")
                def_refs = []
            if not isinstance(ex_refs, list) or not all(isinstance(x, str) for x in ex_refs):
                add(f"{tag}:BAD-EXAMPLE-REFS")
                ex_refs = []
            if not isinstance(dev_refs, list) or not all(isinstance(x, str) for x in dev_refs):
                add(f"{tag}:BAD-DEVELOPMENT-REFS")
                dev_refs = []

            for blk, text, refs in (
                ("definition", definition, def_refs),
                ("example", old_example_text, ex_refs),
                ("development", development, dev_refs),
            ):
                missing_r, orphan_r = _refs_parity(text, refs)
                if missing_r or orphan_r:
                    add(f"{tag}:REFS-PARITY-{blk}:missing={missing_r[:2]}|orphan={orphan_r[:2]}")

            # المصادر المسموحة
            for r in def_refs + ex_refs:
                if normalize_ar(r) not in hissi_refs_norm:
                    add(f"{tag}:SOURCE-NOT-IN-HISSI:{r}")
                elif not archive_has_source(r, archive, hissi_refs):
                    add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")

            # occurrences مبدئياً (لازم لفحص آيات development)
            occs = s.get("occurrences")
            sense_wids = set()
            sense_ayahs = set()
            if not isinstance(occs, list) or not occs:
                add(f"{tag}:OCCURRENCES-EMPTY")
                occs = []
            for item in occs:
                if isinstance(item, dict):
                    wid = item.get("word_ayah_id")
                    loc = item.get("location")
                elif isinstance(item, int) and not isinstance(item, bool):
                    wid, loc = item, None
                else:
                    add(f"{tag}:BAD-OCCURRENCE-ITEM")
                    continue
                if not isinstance(wid, int) or isinstance(wid, bool):
                    add(f"{tag}:BAD-WORD-AYAH-ID")
                    continue
                if wid not in occ_map:
                    add(f"{tag}:OCCURRENCE-NOT-OF-ROOT:{wid}")
                    continue
                if wid in assigned:
                    add(f"DUPLICATE-OCCURRENCE:{wid}")
                assigned[wid] = sn
                sense_wids.add(wid)
                sense_ayahs.add(occ_map[wid]["ayah_id"])
                if loc is not None and loc != occ_map[wid]["location"]:
                    add(f"{tag}:LOCATION-MISMATCH:{wid}:{loc}!={occ_map[wid]['location']}")

            # development refs
            first_window = normalize_ar(development[:250])
            for r in dev_refs:
                rn = normalize_ar(r)
                if rn in {normalize_ar(x) for x in DEV_SOURCES}:
                    if not has_source_material_dev(r, archive):
                        add(f"{tag}:FABRICATED-ARCHIVE-REF:{r}")
                    if "مقاييس" in rn and "المقاييس" not in first_window:
                        add(f"{tag}:MAQAYIS-NOT-IN-OPENING")
                    continue
                parsed = parse_ayah_ref(r, by_norm)
                if parsed is None:
                    add(f"{tag}:BAD-DEVELOPMENT-REF:{r}")
                    continue
                if not parsed["valid"]:
                    add(f"{tag}:BAD-AYAH:{r}")
                    continue
                if parsed["surah_id"] is None or not any(
                    o["surah"] == parsed["surah_id"] and o["ayah"] == parsed["ayah"]
                    for o in (occ_map[w] for w in sense_wids)
                ):
                    add(f"{tag}:AYAH-NOT-IN-SENSE:{r}")

            # origin
            oc = s.get("origin_count")
            if not isinstance(oc, int) or isinstance(oc, bool) or not (1 <= oc <= 10):
                add(f"{tag}:BAD-ORIGIN-COUNT")
            elif isinstance(sn, int):
                root_origin_counts.add(oc)
            ob = s.get("origin_basis")
            if ob not in ALLOWED_ORIGIN_BASIS:
                add(f"{tag}:BAD-ORIGIN-BASIS")
            elif isinstance(sn, int):
                root_bases.add(ob)
            ono = s.get("origin_no")
            if ono is not None and (
                not isinstance(ono, int) or isinstance(ono, bool) or not isinstance(oc, int) or not (1 <= ono <= oc)
            ):
                add(f"{tag}:BAD-ORIGIN-NO")
            ol = s.get("origin_label")
            if ol is not None and not isinstance(ol, str):
                add(f"{tag}:BAD-ORIGIN-LABEL")

        # تسلسل sense_no
        if sorted(sense_nos) != list(range(1, len(sense_nos) + 1)):
            add(f"SENSE-NO-SEQUENCE:{sorted(sense_nos)}")

        # الأصول حسب hissi
        if len(root_origin_counts) > 1:
            add(f"ORIGIN-COUNT-INCONSISTENT:{sorted(root_origin_counts)}")
        if len(root_bases) > 1:
            add(f"ORIGIN-BASIS-INCONSISTENT:{sorted(root_bases)}")
        declared = next(iter(root_origin_counts)) if root_origin_counts else None
        basis = next(iter(root_bases)) if root_bases else None
        if info["basis"] == "hissi_explicit":
            if basis != "hissi_explicit":
                add(f"ORIGIN-BASIS-MISMATCH:expected=hissi_explicit got={basis}")
            if declared is not None and declared != info["count"]:
                add(f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}")
        elif info["basis"] == "hissi_other":
            if basis != "hissi_other":
                add(f"ORIGIN-BASIS-MISMATCH:expected=hissi_other got={basis}")
            if declared is not None and declared != info["count"]:
                add(f"ORIGIN-COUNT-MISMATCH:expected={info['count']} got={declared}")
            warnings.append("ORIGIN-COUNT-NOT-FIRST-LINE")
        else:
            if basis != "audited_inference":
                add(f"ORIGIN-BASIS-MISMATCH:expected=audited_inference got={basis}")
            warnings.append("ORIGIN-COUNT-INFERRED")

        # الاستثناءات والتغطية
        exceptions = payload.get("exceptions") or []
        if not isinstance(exceptions, list):
            add("EXCEPTIONS-NOT-LIST")
            exceptions = []
        excluded = set()
        for e in exceptions:
            if not isinstance(e, dict):
                add("BAD-EXCEPTION-ITEM")
                continue
            wid = e.get("word_ayah_id")
            if not isinstance(wid, int) or isinstance(wid, bool) or wid not in occ_map:
                add(f"EXCEPTION-NOT-OF-ROOT:{wid}")
                continue
            if wid in excluded:
                add(f"DUPLICATE-EXCEPTION:{wid}")
            if wid in assigned:
                add(f"OCCURRENCE-ASSIGNED-AND-EXCLUDED:{wid}")
            excluded.add(wid)
            if e.get("reason") not in ALLOWED_EXCEPTION_REASONS:
                add(f"BAD-EXCEPTION-REASON:{e.get('reason')}")
            if not isinstance(e.get("note"), str) or not e.get("note", "").strip():
                add(f"EXCEPTION-NOTE-MISSING:{wid}")

        missing_occ = sorted(set(occ_map) - set(assigned) - excluded)
        if missing_occ:
            locs = [occ_map[w]["location"] for w in missing_occ[:5]]
            add(f"MISSING-OCCURRENCES:{len(missing_occ)}:{locs}")
        return flags, sorted(set(warnings))
    finally:
        if own:
            con.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: gate_sense.py <payload.json> <root>")
        return 2
    try:
        payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print(f"BAD-PAYLOAD {sys.argv[1]}: {exc}")
        return 2
    root = sys.argv[2]
    flags, warnings = gate_payload(payload, root)
    blocking = [f for f in flags if not _is_warning(f)]
    if warnings:
        print("WARN", warnings)
    if blocking:
        print("FAIL", blocking)
        return 1
    print("PASS", root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
