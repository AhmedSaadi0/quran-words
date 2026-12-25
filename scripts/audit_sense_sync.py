#!/usr/bin/env python3
"""فحص مزامنة طبقة المعنى السياقي (قراءة فقط بالكامل).

يقارن لكل جذر مطبَّق (أو الجذور الممرّرة كوسائط):
- data/sense_work/<root>/payload.json مع data/senses/<الحرف>/<root>.json (مع تجاهل _meta)
- مع صفوف root_senses و root_sense_ayat و root_sense_exceptions في data/quran_words.db
- ويتحقق من تطابق inventory.json و parts/*.json مع payload (عدد المعاني، sense_no،
  الحقول الأساسية، word_ayah_id coverage والمواضع).

الجذور غير المطبَّقة (مثل سبح) تُستثنى وتُعلَّم SKIPPED ولا تُعدّ فرقاً.
لا يكتب في قاعدة البيانات ولا في أي ملف بيانات.

الاستعمال:
    python3 scripts/audit_sense_sync.py [root ...] [--json] [--verbose]
تعيد 0 عند التطابق (أو عند تخطي جذور غير مطبَّقة فقط)، و1 عند وجود فروق.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sense_rules import parse_refs  # noqa: E402

STANDARD_SENSE_FIELDS = (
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
)


def _load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


def open_ro(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{quote(str(Path(db_path)))}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def archive_path_for(root: str, base: Path = BASE) -> Path | None:
    if not root:
        return None
    p = base / "data" / "senses" / root[0] / f"{root}.json"
    if p.exists():
        return p
    cands = sorted((base / "data" / "senses").glob(f"*/{root}.json"))
    return cands[0] if cands else None


def _sense_index(senses):
    """يفهرس المعاني حسب sense_no ويعيد (map, duplicates, unnumbered)."""
    by_no = {}
    duplicates = []
    unnumbered = []
    for idx, s in enumerate(senses or []):
        if not isinstance(s, dict):
            unnumbered.append(f"index{idx}")
            continue
        sn = s.get("sense_no")
        if isinstance(sn, int) and not isinstance(sn, bool):
            if sn in by_no:
                duplicates.append(sn)
            else:
                by_no[sn] = s
        else:
            unnumbered.append(f"index{idx}")
    return by_no, duplicates, unnumbered


def _occurrence_map(occurs):
    """يحوّل occurrences إلى map: word_ayah_id -> باقي الحقول."""
    out = {}
    duplicates = []
    bad = []
    for item in occurs or []:
        if isinstance(item, dict):
            wid = item.get("word_ayah_id")
            rest = {k: v for k, v in item.items() if k != "word_ayah_id"}
        elif isinstance(item, int) and not isinstance(item, bool):
            wid, rest = item, {}
        else:
            bad.append(repr(item))
            continue
        if not isinstance(wid, int) or isinstance(wid, bool):
            bad.append(repr(item))
            continue
        if wid in out:
            duplicates.append(wid)
        out[wid] = rest
    return out, duplicates, bad


def _example_refs_norm(old_example, refs):
    if old_example is None:
        return []
    if isinstance(refs, str):
        refs = parse_refs(refs)
    return list(refs or [])


def compare_payload_archive(payload, archive_doc) -> list[str]:
    """يعيد قائمة فروق payload مقابل أرشيف data/senses (متجاهلاً _meta)."""
    if not isinstance(payload, dict):
        return ["ARCHIVE-DIFF:payload-not-object"]
    if not isinstance(archive_doc, dict):
        return ["ARCHIVE-DIFF:archive-not-object"]
    arch = {k: v for k, v in archive_doc.items() if k != "_meta"}
    issues: list[str] = []

    for key in ("root", "model", "generated_at"):
        if payload.get(key) != arch.get(key):
            issues.append(f"ARCHIVE-DIFF:{key}")

    known_top = {"root", "model", "generated_at", "senses", "exceptions"}
    for key in sorted((set(payload) | set(arch)) - known_top):
        if _canon(payload.get(key)) != _canon(arch.get(key)):
            issues.append(f"ARCHIVE-DIFF:key:{key}")

    p_senses = payload.get("senses")
    a_senses = arch.get("senses")
    p_list = p_senses if isinstance(p_senses, list) else []
    a_list = a_senses if isinstance(a_senses, list) else []
    if len(p_list) != len(a_list):
        issues.append(f"ARCHIVE-DIFF:senses-count:{len(p_list)}!={len(a_list)}")
    p_by, p_dup, p_un = _sense_index(p_list)
    a_by, a_dup, a_un = _sense_index(a_list)
    if p_dup:
        issues.append(f"ARCHIVE-DIFF:payload-duplicate-sense-no:{sorted(set(p_dup))}")
    if a_dup:
        issues.append(f"ARCHIVE-DIFF:archive-duplicate-sense-no:{sorted(set(a_dup))}")
    if p_un or a_un:
        issues.append("ARCHIVE-DIFF:unnumbered-sense")

    for sn in sorted(set(p_by) | set(a_by)):
        if sn not in p_by:
            issues.append(f"ARCHIVE-DIFF:senses[{sn}]:missing-in-payload")
            continue
        if sn not in a_by:
            issues.append(f"ARCHIVE-DIFF:senses[{sn}]:missing-in-archive")
            continue
        ps, as_ = p_by[sn], a_by[sn]
        p_occ, p_occ_dup, p_occ_bad = _occurrence_map(ps.get("occurrences"))
        a_occ, a_occ_dup, a_occ_bad = _occurrence_map(as_.get("occurrences"))
        if (
            p_occ_dup
            or a_occ_dup
            or p_occ_bad
            or a_occ_bad
            or _canon(p_occ) != _canon(a_occ)
        ):
            issues.append(f"ARCHIVE-DIFF:senses[{sn}].occurrences")
        fields = (set(ps) | set(as_)) - {"sense_no", "occurrences"}
        for field in sorted(fields):
            if _canon(ps.get(field)) != _canon(as_.get(field)):
                issues.append(f"ARCHIVE-DIFF:senses[{sn}].{field}")

    p_exc = payload.get("exceptions") or []
    a_exc = arch.get("exceptions") or []
    p_exc_c = (
        sorted(_canon(x) for x in p_exc) if isinstance(p_exc, list) else [_canon(p_exc)]
    )
    a_exc_c = (
        sorted(_canon(x) for x in a_exc) if isinstance(a_exc, list) else [_canon(a_exc)]
    )
    if p_exc_c != a_exc_c:
        issues.append("ARCHIVE-DIFF:exceptions")
    return issues


def _resolve_db_root(con, root_arg):
    if con is None:
        return None, None
    row = None
    if str(root_arg).isdigit():
        row = con.execute(
            "SELECT id, root FROM roots WHERE id=?", (int(root_arg),)
        ).fetchone()
    if row is None:
        row = con.execute(
            "SELECT id, root FROM roots WHERE root=?", (root_arg,)
        ).fetchone()
    if not row:
        return None, None
    return row["id"], str(row["root"])


def _fetch_word_ayah(con, wids, chunk_size: int = 400) -> dict:
    out = {}
    ids = sorted(set(int(w) for w in wids))
    for i in range(0, len(ids), chunk_size):
        chunk = ids[i : i + chunk_size]
        placeholders = ",".join("?" for _ in chunk)
        for row in con.execute(
            f"SELECT id, ayah_id, location FROM word_ayah WHERE id IN ({placeholders})",
            chunk,
        ):
            out[row["id"]] = row
    return out


def compare_payload_db(payload, root: str, con, rid: int | None = None) -> list[str]:
    """يعيد قائمة فروق payload مقابل صفوف root_senses/root_sense_ayat/root_sense_exceptions."""
    issues: list[str] = []
    if con is None:
        return ["DB-UNAVAILABLE"]
    if rid is None:
        rid, _ = _resolve_db_root(con, root)
    if rid is None:
        return ["DB-NO-SUCH-ROOT"]

    p_raw = payload.get("senses")
    p_list = p_raw if isinstance(p_raw, list) else []
    p_by, p_dup, p_un = _sense_index(p_list)
    if p_dup:
        issues.append(f"DB-DIFF:payload-duplicate-sense-no:{sorted(set(p_dup))}")
    if p_un:
        issues.append("DB-DIFF:payload-unnumbered-sense")

    db_rows = con.execute(
        "SELECT * FROM root_senses WHERE root_id=? ORDER BY sense_no, id", (rid,)
    ).fetchall()
    db_by = {}
    db_dup = []
    for row in db_rows:
        sn = row["sense_no"]
        if sn in db_by:
            db_dup.append(sn)
        else:
            db_by[sn] = row
    if db_dup:
        issues.append(f"DB-DIFF:duplicate-sense-no:{sorted(set(db_dup))}")
    if len(db_rows) != len(p_list):
        issues.append(f"DB-DIFF:senses-count:{len(db_rows)}!={len(p_list)}")

    payload_model = payload.get("model")
    payload_gen = payload.get("generated_at")
    for sn in sorted(set(p_by) | set(db_by)):
        if sn not in db_by:
            issues.append(f"DB-DIFF:senses[{sn}]:missing-in-db")
            continue
        if sn not in p_by:
            issues.append(f"DB-DIFF:senses[{sn}]:extra-in-db")
            continue
        ps, row = p_by[sn], db_by[sn]
        for field in (
            "label",
            "definition",
            "old_example",
            "development",
            "origin_count",
            "origin_no",
            "origin_label",
            "origin_basis",
        ):
            if row[field] != ps.get(field):
                issues.append(f"DB-DIFF:senses[{sn}].{field}")
        if parse_refs(row["definition_refs"]) != list(ps.get("definition_refs") or []):
            issues.append(f"DB-DIFF:senses[{sn}].definition_refs")
        db_ex_refs = parse_refs(row["example_refs"])
        if db_ex_refs != _example_refs_norm(
            ps.get("old_example"), ps.get("example_refs")
        ):
            issues.append(f"DB-DIFF:senses[{sn}].example_refs")
        if parse_refs(row["development_refs"]) != list(
            ps.get("development_refs") or []
        ):
            issues.append(f"DB-DIFF:senses[{sn}].development_refs")
        if row["model"] != payload_model:
            issues.append(f"DB-DIFF:senses[{sn}].model")
        if row["generated_at"] != payload_gen:
            issues.append(f"DB-DIFF:senses[{sn}].generated_at")

    # المواضع
    p_assign = {}
    p_assign_dup = []
    for s in p_list:
        if not isinstance(s, dict):
            continue
        sn = s.get("sense_no")
        occ_map, occ_dup, occ_bad = _occurrence_map(s.get("occurrences"))
        if occ_dup:
            issues.append(
                f"DB-DIFF:payload-duplicate-occurrence:{sorted(set(occ_dup))[:5]}"
            )
        if occ_bad:
            issues.append("DB-DIFF:payload-bad-occurrence-item")
        for wid, rest in occ_map.items():
            if wid in p_assign:
                p_assign_dup.append(wid)
            p_assign[wid] = (sn, rest.get("location"))
    if p_assign_dup:
        issues.append(
            f"DB-DIFF:payload-duplicate-word-ayah-id:{sorted(set(p_assign_dup))[:5]}"
        )

    db_occ_rows = con.execute(
        """SELECT s.sense_no AS sense_no, l.word_ayah_id AS wid,
                  l.ayah_id AS l_ayah_id, wa.ayah_id AS wa_ayah_id,
                  wa.location AS wa_location
           FROM root_sense_ayat l
           JOIN root_senses s ON s.id=l.sense_id
           LEFT JOIN word_ayah wa ON wa.id=l.word_ayah_id
           WHERE s.root_id=?
           ORDER BY l.word_ayah_id""",
        (rid,),
    ).fetchall()
    db_assign = {}
    for row in db_occ_rows:
        wid = row["wid"]
        if wid in db_assign:
            issues.append(f"DB-DIFF:duplicate-assignment:{wid}")
        db_assign[wid] = row

    for wid, (sn, loc) in sorted(p_assign.items(), key=lambda kv: kv[0]):
        row = db_assign.get(wid)
        if row is None:
            issues.append(f"DB-DIFF:missing-assignment:{wid}")
            continue
        if row["sense_no"] != sn:
            issues.append(
                f"DB-DIFF:sense-mismatch:wid={wid}:payload={sn}:db={row['sense_no']}"
            )
        if row["wa_ayah_id"] is not None and row["l_ayah_id"] != row["wa_ayah_id"]:
            issues.append(f"DB-DIFF:ayah-id-mismatch:{wid}")
        if row["wa_ayah_id"] is None:
            issues.append(f"DB-DIFF:word-ayah-missing:{wid}")
        if (
            loc is not None
            and row["wa_location"] is not None
            and str(loc) != str(row["wa_location"])
        ):
            issues.append(f"DB-DIFF:location-mismatch:{wid}")
    for wid in sorted(set(db_assign) - set(p_assign)):
        issues.append(f"DB-DIFF:extra-assignment:{wid}")

    # التحقق من المواضع التي في payload وليست في DB (وجودها وموضعها)
    missing_wids = sorted(set(p_assign) - set(db_assign))
    if missing_wids:
        wa_map = _fetch_word_ayah(con, missing_wids)
        for wid in missing_wids:
            wa = wa_map.get(wid)
            loc = p_assign[wid][1]
            if wa is None:
                issues.append(f"DB-DIFF:word-ayah-missing:{wid}")
            elif loc is not None and str(loc) != str(wa["location"]):
                issues.append(f"DB-DIFF:location-mismatch:{wid}")

    # التغطية الإجمالية مقابل word_morphology
    try:
        total = con.execute(
            "SELECT COUNT(*) FROM word_morphology WHERE root_id=?", (rid,)
        ).fetchone()[0]
    except sqlite3.Error:
        total = None
    if total is not None:
        exc_wids = {
            row["word_ayah_id"]
            for row in con.execute(
                "SELECT word_ayah_id FROM root_sense_exceptions WHERE root_id=?", (rid,)
            )
        }
        assigned = len(db_assign)
        excluded = len(exc_wids)
        if assigned + excluded != total:
            issues.append(
                f"DB-DIFF:coverage:assigned={assigned}+excluded={excluded}!=total={total}"
            )
        overlap = set(db_assign) & exc_wids
        if overlap:
            issues.append(f"DB-DIFF:assigned-and-excluded:{sorted(overlap)[:5]}")

    # الاستثناءات
    db_exc = {
        row["word_ayah_id"]: row
        for row in con.execute(
            "SELECT * FROM root_sense_exceptions WHERE root_id=?", (rid,)
        )
    }
    p_exc_raw = payload.get("exceptions") or []
    p_exc = {}
    if isinstance(p_exc_raw, list):
        for item in p_exc_raw:
            if not isinstance(item, dict):
                issues.append("DB-DIFF:bad-exception-item")
                continue
            wid = item.get("word_ayah_id")
            if wid in p_exc:
                issues.append(f"DB-DIFF:duplicate-exception:{wid}")
            p_exc[wid] = item
            if wid in p_assign:
                issues.append(f"DB-DIFF:exception-also-assigned:{wid}")
    else:
        issues.append("DB-DIFF:exceptions-not-list")
    for wid in sorted(set(db_exc) | set(p_exc), key=str):
        if wid not in db_exc:
            issues.append(f"DB-DIFF:missing-exception:{wid}")
            continue
        if wid not in p_exc:
            issues.append(f"DB-DIFF:extra-exception:{wid}")
            continue
        pe, row = p_exc[wid], db_exc[wid]
        if row["reason"] != pe.get("reason"):
            issues.append(f"DB-DIFF:exception-reason:{wid}")
        if row["note"] != pe.get("note"):
            issues.append(f"DB-DIFF:exception-note:{wid}")
        if row["model"] != payload_model:
            issues.append(f"DB-DIFF:exception-model:{wid}")
        if row["generated_at"] != payload_gen:
            issues.append(f"DB-DIFF:exception-generated-at:{wid}")
    return issues


def compare_inventory(payload, root: str, inventory) -> list[str]:
    """يقارن inventory.json بالحمولة (بدون occurrences، مع فحص الحقول الاختيارية إن وُجدت)."""
    issues: list[str] = []
    if not isinstance(inventory, dict):
        return ["INVENTORY-DIFF:not-object"]
    if str(inventory.get("root")) != str(root):
        issues.append(f"INVENTORY-DIFF:root:{inventory.get('root')!r}!={root!r}")
    for key in ("model", "generated_at"):
        if inventory.get(key) != payload.get(key):
            issues.append(f"INVENTORY-DIFF:{key}")

    p_raw = payload.get("senses")
    i_raw = inventory.get("senses")
    p_list = p_raw if isinstance(p_raw, list) else []
    i_list = i_raw if isinstance(i_raw, list) else []
    if len(i_list) != len(p_list):
        issues.append(f"INVENTORY-DIFF:senses-count:{len(i_list)}!={len(p_list)}")
    p_by, p_dup, p_un = _sense_index(p_list)
    i_by, i_dup, i_un = _sense_index(i_list)
    if p_dup:
        issues.append(f"INVENTORY-DIFF:payload-duplicate-sense-no:{sorted(set(p_dup))}")
    if i_dup:
        issues.append(f"INVENTORY-DIFF:duplicate-sense-no:{sorted(set(i_dup))}")
    if p_un or i_un:
        issues.append("INVENTORY-DIFF:unnumbered-sense")

    for sn in sorted(set(p_by) | set(i_by)):
        if sn not in i_by:
            issues.append(f"INVENTORY-DIFF:senses[{sn}]:missing-in-inventory")
            continue
        if sn not in p_by:
            issues.append(f"INVENTORY-DIFF:senses[{sn}]:extra-in-inventory")
            continue
        ps, is_ = p_by[sn], i_by[sn]
        for field in STANDARD_SENSE_FIELDS:
            if _canon(is_.get(field)) != _canon(ps.get(field)):
                issues.append(f"INVENTORY-DIFF:senses[{sn}].{field}")
        p_occ, _, _ = _occurrence_map(ps.get("occurrences"))
        p_wids = set(p_occ)
        p_locs = {
            str(rest.get("location"))
            for rest in p_occ.values()
            if rest.get("location") is not None
        }
        if "occurrences_count" in is_:
            if is_.get("occurrences_count") != len(p_occ):
                issues.append(
                    f"INVENTORY-DIFF:senses[{sn}].occurrences_count:"
                    f"{is_.get('occurrences_count')}!={len(p_occ)}"
                )
        if "word_ayah_ids" in is_:
            raw = is_.get("word_ayah_ids")
            try:
                inv_wids = {int(x) for x in (raw or [])}
            except Exception:
                inv_wids = set()
                issues.append(f"INVENTORY-DIFF:senses[{sn}].word_ayah_ids:bad")
            if inv_wids != p_wids:
                issues.append(
                    f"INVENTORY-DIFF:senses[{sn}].word_ayah_ids:"
                    f"missing={len(p_wids - inv_wids)},extra={len(inv_wids - p_wids)}"
                )
        if "locations" in is_:
            raw = is_.get("locations")
            try:
                inv_locs = {str(x) for x in (raw or [])}
            except Exception:
                inv_locs = set()
                issues.append(f"INVENTORY-DIFF:senses[{sn}].locations:bad")
            if inv_locs != p_locs:
                issues.append(
                    f"INVENTORY-DIFF:senses[{sn}].locations:"
                    f"missing={len(p_locs - inv_locs)},extra={len(inv_locs - p_locs)}"
                )
        if "occurrences" in is_:
            inv_occ, _, _ = _occurrence_map(is_.get("occurrences"))
            if _canon(inv_occ) != _canon(p_occ):
                issues.append(f"INVENTORY-DIFF:senses[{sn}].occurrences")

    def _exc_core(excs):
        out = {}
        if not isinstance(excs, list):
            return None
        for e in excs:
            if isinstance(e, dict):
                out[e.get("word_ayah_id")] = (e.get("reason"), e.get("note"))
        return out

    p_exc = _exc_core(payload.get("exceptions") or [])
    i_exc = _exc_core(inventory.get("exceptions") or [])
    if p_exc != i_exc:
        issues.append("INVENTORY-DIFF:exceptions")
    return issues


def compare_parts(payload, root: str, part_paths) -> list[str]:
    """يقارن parts/*.json (التوزيع والمواضع) بالحمولة."""
    issues: list[str] = []
    part_paths = list(part_paths or [])
    if not part_paths:
        return issues
    p_map = {}
    for s in payload.get("senses") or []:
        if not isinstance(s, dict):
            continue
        sn = s.get("sense_no")
        occ_map, _, _ = _occurrence_map(s.get("occurrences"))
        for wid, rest in occ_map.items():
            p_map[wid] = (sn, rest.get("location"))
    sense_nos = {
        s.get("sense_no") for s in payload.get("senses") or [] if isinstance(s, dict)
    }
    seen = {}
    for pf in part_paths:
        try:
            part = _load_json(pf)
        except Exception as exc:
            issues.append(f"PARTS-DIFF:bad-json:{pf.name}:{exc}")
            continue
        if not isinstance(part, dict):
            issues.append(f"PARTS-DIFF:not-object:{pf.name}")
            continue
        if str(part.get("root")) != str(root):
            issues.append(f"PARTS-DIFF:root:{pf.name}:{part.get('root')!r}")
        assignments = part.get("assignments") or []
        if not isinstance(assignments, list):
            issues.append(f"PARTS-DIFF:assignments-not-list:{pf.name}")
            continue
        for a in assignments:
            if not isinstance(a, dict):
                issues.append(f"PARTS-DIFF:bad-assignment:{pf.name}")
                continue
            wid = a.get("word_ayah_id")
            sn = a.get("sense_no")
            loc = a.get("location")
            if wid in seen:
                issues.append(f"PARTS-DIFF:duplicate-wid:{wid}")
            else:
                seen[wid] = (sn, loc, pf.name)
            if sn not in sense_nos:
                issues.append(f"PARTS-DIFF:unknown-sense-no:{sn}:wid={wid}")
            if wid not in p_map:
                issues.append(f"PARTS-DIFF:extra-wid:{wid}")
                continue
            expected_sn, expected_loc = p_map[wid]
            if sn != expected_sn:
                issues.append(
                    f"PARTS-DIFF:sense-mismatch:wid={wid}:payload={expected_sn}:parts={sn}"
                )
            if loc is None and expected_loc is not None:
                issues.append(f"PARTS-DIFF:location-missing:wid={wid}")
            elif (
                loc is not None
                and expected_loc is not None
                and str(loc) != str(expected_loc)
            ):
                issues.append(
                    f"PARTS-DIFF:location-mismatch:wid={wid}:"
                    f"payload={expected_loc}:parts={loc}"
                )
    missing = sorted(set(p_map) - set(seen))
    if missing:
        issues.append(f"PARTS-DIFF:missing-wids:{len(missing)}:{missing[:5]}")
    return issues


def _dedupe(items):
    out = []
    seen = set()
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _db_has_rows(con, rid) -> bool:
    if con is None or rid is None:
        return False
    ns = con.execute(
        "SELECT COUNT(*) FROM root_senses WHERE root_id=?", (rid,)
    ).fetchone()[0]
    ne = con.execute(
        "SELECT COUNT(*) FROM root_sense_exceptions WHERE root_id=?", (rid,)
    ).fetchone()[0]
    return bool(ns or ne)


def audit_root_sync(
    root: str,
    base: Path = BASE,
    con=None,
    db_path: Path | None = None,
) -> dict:
    """يفحص جذراً واحداً؛ يعيد dict فيه root/status/applied/issues."""
    owns = False
    root_arg = str(root)
    if con is None:
        db_file = Path(db_path) if db_path else base / "data" / "quran_words.db"
        if db_file.exists():
            con = open_ro(db_file)
            owns = True
    try:
        rid, db_root = (
            _resolve_db_root(con, root_arg) if con is not None else (None, None)
        )
        root_name = db_root if (db_root and root_arg.isdigit()) else root_arg
        work = base / "data" / "sense_work" / root_name
        payload_path = work / "payload.json"
        arc_path = archive_path_for(root_name, base)
        has_archive = arc_path is not None
        has_payload = payload_path.exists()
        has_db = _db_has_rows(con, rid)
        applied = has_archive or has_db
        result = {"root": root_name, "applied": applied}

        if not applied:
            return {**result, "status": "SKIPPED", "issues": [], "note": "not-applied"}

        issues: list[str] = []
        if not has_payload:
            issues.append("MISSING-PAYLOAD")
            if not has_archive:
                issues.append("MISSING-ARCHIVE")
            if not has_db:
                issues.append("MISSING-DB-ROWS")
            return {**result, "status": "DIFF", "issues": issues}

        try:
            payload = _load_json(payload_path)
        except Exception as exc:
            return {**result, "status": "DIFF", "issues": [f"PAYLOAD-BAD-JSON:{exc}"]}
        if not isinstance(payload, dict):
            return {**result, "status": "DIFF", "issues": ["PAYLOAD-NOT-OBJECT"]}
        if str(payload.get("root")) != root_name:
            issues.append(
                f"PAYLOAD-ROOT-MISMATCH:{payload.get('root')!r}!={root_name!r}"
            )

        if not has_archive:
            issues.append("MISSING-ARCHIVE")
        else:
            try:
                archive_doc = _load_json(arc_path)
                issues.extend(compare_payload_archive(payload, archive_doc))
            except Exception as exc:
                issues.append(f"ARCHIVE-BAD-JSON:{exc}")

        if con is None:
            issues.append("DB-UNAVAILABLE")
        elif rid is None:
            issues.append("DB-NO-SUCH-ROOT")
        elif not has_db:
            issues.append("DB-NOT-APPLIED")
        else:
            issues.extend(compare_payload_db(payload, root_name, con, rid=rid))

        inv_path = work / "inventory.json"
        parts_dir = work / "parts"
        part_files = sorted(parts_dir.glob("part-*.json")) if parts_dir.exists() else []
        if inv_path.exists():
            try:
                inventory = _load_json(inv_path)
                issues.extend(compare_inventory(payload, root_name, inventory))
            except Exception as exc:
                issues.append(f"INVENTORY-DIFF:bad-json:{exc}")
        elif part_files:
            issues.append("INVENTORY-DIFF:missing-inventory-with-parts")
        if part_files:
            issues.extend(compare_parts(payload, root_name, part_files))

        issues = _dedupe(issues)
        return {
            **result,
            "status": "OK" if not issues else "DIFF",
            "issues": issues,
        }
    finally:
        if owns and con is not None:
            con.close()


def discover_applied_roots(base: Path = BASE, con=None) -> list[str]:
    roots: set[str] = set()
    if con is not None:
        try:
            for row in con.execute(
                """SELECT DISTINCT r.root FROM root_senses s JOIN roots r ON r.id=s.root_id
                   UNION
                   SELECT DISTINCT r.root FROM root_sense_exceptions e JOIN roots r ON r.id=e.root_id"""
            ):
                roots.add(str(row[0]))
        except sqlite3.Error:
            pass
    senses_dir = base / "data" / "senses"
    if senses_dir.exists():
        for p in senses_dir.glob("*/*.json"):
            roots.add(p.stem)
    return sorted(roots)


def main(argv=None, base: Path = BASE) -> int:
    ap = argparse.ArgumentParser(
        description="فحص مزامنة payload/archive/DB/inventory/parts (قراءة فقط)"
    )
    ap.add_argument(
        "roots", nargs="*", help="أسماء جذور محددة؛ الافتراضي كل الجذور المطبَّقة"
    )
    ap.add_argument("--json", action="store_true", help="إخراج JSON")
    ap.add_argument("--verbose", action="store_true", help="إظهار OK/SKIP وبكل الفروق")
    args = ap.parse_args(argv)

    db_file = base / "data" / "quran_words.db"
    con = open_ro(db_file) if db_file.exists() else None
    try:
        roots = args.roots or discover_applied_roots(base, con)
        results = [
            audit_root_sync(r, base=base, con=con, db_path=db_file) for r in roots
        ]
    finally:
        if con is not None:
            con.close()

    ok = sum(1 for r in results if r["status"] == "OK")
    diff = sum(1 for r in results if r["status"] == "DIFF")
    skipped = sum(1 for r in results if r["status"] == "SKIPPED")
    if args.json:
        print(
            json.dumps(
                {
                    "roots": len(results),
                    "ok": ok,
                    "diff": diff,
                    "skipped": skipped,
                    "results": results,
                },
                ensure_ascii=False,
                indent=1,
            )
        )
    else:
        for item in results:
            if item["status"] == "OK":
                if args.verbose or args.roots:
                    print(f"OK {item['root']}")
            elif item["status"] == "SKIPPED":
                if args.verbose or args.roots:
                    print(f"SKIP {item['root']} (not applied)")
            else:
                issues = item["issues"]
                shown = issues if args.verbose else issues[:10]
                more = (
                    ""
                    if len(issues) <= len(shown)
                    else f" | ... (+{len(issues) - len(shown)} more)"
                )
                print(f"DIFF {item['root']} :: " + " | ".join(shown) + more)
        print(f"SCANNED={len(results)} OK={ok} DIFF={diff} SKIPPED={skipped}")
    return 1 if diff else 0


if __name__ == "__main__":
    raise SystemExit(main())
