#!/usr/bin/env python3
"""اختبارات أدوات فحص/مزامنة/حزم مراجعة المعنى السياقي (على بيانات مؤقتة)."""

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_sense_quality as asq  # noqa: E402
import audit_sense_sync as ass  # noqa: E402
import safe_paths as sp  # noqa: E402
import sense_review_pack as srp  # noqa: E402

ROOT = "سبب"


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _sense(
    sn,
    *,
    label=None,
    definition=None,
    development=None,
    old_example=None,
    example_refs=None,
    occurrences=None,
    **extra,
):
    item = {
        "sense_no": sn,
        "label": label or f"السبب {sn}",
        "definition": definition or f"**السَّبَبُ** تعريف تجريبي للمعنى {sn} في الباب.",
        "old_example": old_example,
        "development": development
        or f"أصل واحد هو **الحبل** ثم تطور إلى المعنى {sn} في الاستعمال.",
        "definition_refs": extra.pop("definition_refs", ["اللسان"]),
        "example_refs": example_refs if example_refs is not None else [],
        "development_refs": extra.pop("development_refs", ["المقاييس"]),
        "origin_count": extra.pop("origin_count", 1),
        "origin_no": extra.pop("origin_no", 1),
        "origin_label": extra.pop("origin_label", "الحبل"),
        "origin_basis": extra.pop("origin_basis", "hissi_explicit"),
        "occurrences": occurrences or [],
    }
    item.update(extra)
    return item


def _make_payload(root: str, senses, exceptions=None):
    return {
        "root": root,
        "model": "test/CS-1.0",
        "generated_at": "2026-12-24",
        "senses": senses,
        "exceptions": exceptions or [],
    }


def _make_sync_fixture(base: Path, root: str = ROOT) -> dict:
    """ينشئ شجرة مؤقتة متطابقة (payload/archive/db/inventory/parts)."""
    data = base / "data"
    payload = _make_payload(
        root,
        [
            _sense(
                1,
                label="السبب الأول",
                occurrences=[
                    {"word_ayah_id": 11, "location": "2:1:1"},
                    {"word_ayah_id": 12, "location": "2:1:2"},
                ],
            ),
            _sense(
                2,
                label="السبب الثاني",
                old_example="قول الشاعر: «شاهد تجريبي طويل هنا» — أي شاهد [اللسان].",
                example_refs=["اللسان"],
                occurrences=[{"word_ayah_id": 13, "location": "2:2:1"}],
            ),
        ],
        exceptions=[
            {
                "word_ayah_id": 14,
                "reason": "other",
                "note": "استثناء موثق تجريبي",
            }
        ],
    )
    work = data / "sense_work" / root
    _write(work / "payload.json", payload)
    _write(
        data / "senses" / root[0] / f"{root}.json",
        {**payload, "_meta": {"root_id": 1}},
    )
    inv = {
        "root": root,
        "model": payload["model"],
        "generated_at": payload["generated_at"],
        "senses": [
            {k: v for k, v in s.items() if k != "occurrences"}
            for s in payload["senses"]
        ],
        "exceptions": payload["exceptions"],
    }
    _write(work / "inventory.json", inv)
    _write(
        work / "parts" / "part-01.json",
        {
            "root": root,
            "part": 1,
            "from": "2:1:1",
            "to": "2:2:1",
            "assignments": [
                {"word_ayah_id": 11, "location": "2:1:1", "sense_no": 1},
                {"word_ayah_id": 12, "location": "2:1:2", "sense_no": 1},
                {"word_ayah_id": 13, "location": "2:2:1", "sense_no": 2},
            ],
            "status": "reviewed",
        },
    )
    db_path = data / "quran_words.db"
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE roots (id INTEGER PRIMARY KEY, root TEXT UNIQUE);
        CREATE TABLE root_senses (
            id INTEGER PRIMARY KEY AUTOINCREMENT, root_id INTEGER, sense_no INTEGER,
            label TEXT, definition TEXT, old_example TEXT, development TEXT,
            definition_refs TEXT, example_refs TEXT, development_refs TEXT,
            origin_count INTEGER, origin_no INTEGER, origin_label TEXT,
            origin_basis TEXT, model TEXT, generated_at TEXT
        );
        CREATE TABLE root_sense_ayat (
            sense_id INTEGER, word_ayah_id INTEGER UNIQUE, ayah_id INTEGER,
            PRIMARY KEY (sense_id, word_ayah_id)
        );
        CREATE TABLE root_sense_exceptions (
            word_ayah_id INTEGER PRIMARY KEY, root_id INTEGER, reason TEXT,
            note TEXT, model TEXT, generated_at TEXT
        );
        CREATE TABLE word_ayah (
            id INTEGER PRIMARY KEY, ayah_id INTEGER, location TEXT
        );
        CREATE TABLE word_morphology (
            word_ayah_id INTEGER PRIMARY KEY, root_id INTEGER
        );
        """
    )
    con.execute("INSERT INTO roots (id, root) VALUES (1, ?)", (root,))
    for wid, ayah_id, loc in (
        (11, 201, "2:1:1"),
        (12, 201, "2:1:2"),
        (13, 202, "2:2:1"),
        (14, 203, "2:3:1"),
    ):
        con.execute(
            "INSERT INTO word_ayah (id, ayah_id, location) VALUES (?,?,?)",
            (wid, ayah_id, loc),
        )
        con.execute(
            "INSERT INTO word_morphology (word_ayah_id, root_id) VALUES (?, 1)",
            (wid,),
        )
    sense_ids = {}
    for s in payload["senses"]:
        cur = con.execute(
            """INSERT INTO root_senses
               (root_id, sense_no, label, definition, old_example, development,
                definition_refs, example_refs, development_refs, origin_count,
                origin_no, origin_label, origin_basis, model, generated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                1,
                s["sense_no"],
                s["label"],
                s["definition"],
                s["old_example"],
                s["development"],
                json.dumps(s["definition_refs"], ensure_ascii=False),
                (
                    None
                    if s["old_example"] is None
                    else json.dumps(s["example_refs"], ensure_ascii=False)
                ),
                json.dumps(s["development_refs"], ensure_ascii=False),
                s["origin_count"],
                s["origin_no"],
                s["origin_label"],
                s["origin_basis"],
                payload["model"],
                payload["generated_at"],
            ),
        )
        sense_ids[s["sense_no"]] = cur.lastrowid
    for sn, wid, ayah_id in ((1, 11, 201), (1, 12, 201), (2, 13, 202)):
        con.execute(
            "INSERT INTO root_sense_ayat (sense_id, word_ayah_id, ayah_id) VALUES (?,?,?)",
            (sense_ids[sn], wid, ayah_id),
        )
    for e in payload["exceptions"]:
        con.execute(
            """INSERT INTO root_sense_exceptions
               (word_ayah_id, root_id, reason, note, model, generated_at)
               VALUES (?,?,?,?,?,?)""",
            (
                e["word_ayah_id"],
                1,
                e["reason"],
                e["note"],
                payload["model"],
                payload["generated_at"],
            ),
        )
    con.commit()
    con.close()
    return {
        "root": root,
        "base": base,
        "data": data,
        "work": work,
        "payload": payload,
        "db": db_path,
        "archive": data / "senses" / root[0] / f"{root}.json",
    }


def _run_main(fn, argv, base):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(argv, base=base)
    return rc, buf.getvalue()


class AuditSenseSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.fx = _make_sync_fixture(self.base)
        self.root = self.fx["root"]

    def test_sync_ok_and_unapplied_root_skipped(self):
        res = ass.audit_root_sync(self.root, base=self.base)
        self.assertEqual(res["status"], "OK", msg=res)
        self.assertEqual(res["issues"], [])
        _write(
            self.fx["data"] / "sense_work" / "سبح" / "payload.json",
            _make_payload("سبح", []),
        )
        skipped = ass.audit_root_sync("سبح", base=self.base)
        self.assertEqual(skipped["status"], "SKIPPED")
        self.assertFalse(skipped["applied"])
        self.assertEqual(skipped["issues"], [])
        rc, _ = _run_main(ass.main, ["سبح"], self.base)
        self.assertEqual(rc, 0)
        no_payload = ass.audit_root_sync("غيرمطبق", base=self.base)
        self.assertEqual(no_payload["status"], "SKIPPED")
        rc2, _ = _run_main(ass.main, ["غيرمطبق"], self.base)
        self.assertEqual(rc2, 0)

    def test_archive_diff_detected_but_meta_ignored(self):
        doc = json.loads(self.fx["archive"].read_text(encoding="utf-8"))
        doc["senses"][0]["label"] = "عنوان مختلف في الأرشيف"
        _write(self.fx["archive"], doc)
        res = ass.audit_root_sync(self.root, base=self.base)
        self.assertEqual(res["status"], "DIFF")
        self.assertIn("ARCHIVE-DIFF:senses[1].label", res["issues"])

    def test_db_diff_detected(self):
        con = sqlite3.connect(self.fx["db"])
        con.execute(
            "UPDATE root_senses SET label=? WHERE root_id=1 AND sense_no=1",
            ("عنوان مختلف في القاعدة",),
        )
        con.execute("DELETE FROM root_sense_ayat WHERE word_ayah_id=12")
        con.execute("UPDATE root_sense_ayat SET ayah_id=999 WHERE word_ayah_id=13")
        con.commit()
        con.close()
        res = ass.audit_root_sync(self.root, base=self.base)
        self.assertEqual(res["status"], "DIFF")
        self.assertIn("DB-DIFF:senses[1].label", res["issues"])
        self.assertIn("DB-DIFF:missing-assignment:12", res["issues"])
        self.assertIn("DB-DIFF:ayah-id-mismatch:13", res["issues"])
        self.assertTrue(any(i.startswith("DB-DIFF:coverage:") for i in res["issues"]))

    def test_inventory_diff_detected(self):
        inv_path = self.fx["work"] / "inventory.json"
        inv = json.loads(inv_path.read_text(encoding="utf-8"))
        inv["senses"][0]["label"] = "عنوان مختلف"
        inv["senses"][0]["occurrences_count"] = 99
        inv["senses"][0]["word_ayah_ids"] = [11]
        _write(inv_path, inv)
        res = ass.audit_root_sync(self.root, base=self.base)
        self.assertEqual(res["status"], "DIFF")
        self.assertIn("INVENTORY-DIFF:senses[1].label", res["issues"])
        self.assertIn("INVENTORY-DIFF:senses[1].occurrences_count:99!=2", res["issues"])
        self.assertTrue(
            any(
                i.startswith("INVENTORY-DIFF:senses[1].word_ayah_ids:")
                for i in res["issues"]
            ),
            msg=res["issues"],
        )

    def test_parts_diff_detected(self):
        part_path = self.fx["work"] / "parts" / "part-01.json"
        part = json.loads(part_path.read_text(encoding="utf-8"))
        part["assignments"] = [
            a for a in part["assignments"] if a["word_ayah_id"] != 11
        ]
        for a in part["assignments"]:
            if a["word_ayah_id"] == 12:
                a["location"] = "9:9:9"
            if a["word_ayah_id"] == 13:
                a["sense_no"] = 1
        part["assignments"].append(
            {"word_ayah_id": 999, "location": "9:9:9", "sense_no": 1}
        )
        _write(part_path, part)
        res = ass.audit_root_sync(self.root, base=self.base)
        self.assertEqual(res["status"], "DIFF")
        issues = res["issues"]
        self.assertIn("PARTS-DIFF:sense-mismatch:wid=13:payload=2:parts=1", issues)
        self.assertIn(
            "PARTS-DIFF:location-mismatch:wid=12:payload=2:1:2:parts=9:9:9",
            issues,
        )
        self.assertIn("PARTS-DIFF:extra-wid:999", issues)
        self.assertTrue(any(i.startswith("PARTS-DIFF:missing-wids:") for i in issues))

    def test_cli_json_status_and_readonly(self):
        db_bytes = self.fx["db"].read_bytes()
        arc_bytes = self.fx["archive"].read_bytes()
        payload_bytes = (self.fx["work"] / "payload.json").read_bytes()
        rc, out = _run_main(ass.main, [self.root, "--json"], self.base)
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual((data["ok"], data["diff"]), (1, 0))
        self.assertEqual(self.fx["db"].read_bytes(), db_bytes)
        self.assertEqual(self.fx["archive"].read_bytes(), arc_bytes)
        self.assertEqual((self.fx["work"] / "payload.json").read_bytes(), payload_bytes)

        doc = json.loads(self.fx["archive"].read_text(encoding="utf-8"))
        doc["senses"][0]["definition"] = "تعريف آخر"
        _write(self.fx["archive"], doc)
        arc_bytes2 = self.fx["archive"].read_bytes()
        rc2, out2 = _run_main(ass.main, [self.root, "--json"], self.base)
        self.assertEqual(rc2, 1)
        data2 = json.loads(out2)
        self.assertEqual(data2["diff"], 1)
        self.assertEqual(self.fx["archive"].read_bytes(), arc_bytes2)
        self.assertEqual(self.fx["db"].read_bytes(), db_bytes)


def _make_pack_fixture(base: Path, root: str = ROOT) -> dict:
    data = base / "data"
    work = data / "sense_work" / root
    payload = _make_payload(
        root,
        [
            _sense(
                1,
                label="السبب الأول",
                definition="**السَّبَبُ** تعريف تجريبي للمعنى الأول في الباب.",
                development="أصل واحد هو **الحبل** ثم تطور إلى الوصلة.",
                old_example=(
                    "قول الشاعر: «شاهد عربي طويل في المعجم» — أي شاهد "
                    "على المعنى [اللسان]."
                ),
                example_refs=["اللسان"],
                occurrences=[
                    {"word_ayah_id": 11, "location": "2:1:1"},
                    {"word_ayah_id": 12, "location": "2:1:2"},
                ],
            ),
            _sense(
                2,
                label="السبب الثاني",
                definition="**السَّبَبُ** تعريف تجريبي آخر يقابلها معنى آخر.",
                development="تطور ثانٍ للمعنى في الاستعمال.",
                old_example=(
                    "قول الشاعر: «شاهد مفقود تماماً من المعجم» — أي شاهد "
                    "غير موجود [اللسان]."
                ),
                example_refs=["اللسان"],
                occurrences=[{"word_ayah_id": 13, "location": "2:2:1"}],
            ),
        ],
    )
    _write(work / "payload.json", payload)
    _write(
        data / "senses" / root[0] / f"{root}.json",
        {**payload, "_meta": {"root_id": 1}},
    )
    _write(
        data / "roots" / root[0] / f"{root}.json",
        {
            "sources": {
                "root_meanings": [
                    {
                        "book_name": "لسان العرب",
                        "definition": "نص أرشيفي فيه شاهد عربي طويل في المعجم",
                    }
                ]
            }
        },
    )
    bundle = {
        "root": root,
        "root_id": 1,
        "origin_info": {
            "basis": "hissi_explicit",
            "count": 1,
            "phrase": "اصل واحد",
            "first_line": "أصل واحد في السبب",
        },
        "hissi": "أصل واحد في السبب، ومن شواهده: شاهد عربي طويل في المعجم.",
        "tatawwur": "أصل السبب الحبل ثم صار وصيلة.",
        "furuq": "فرق السبب والعلة.",
        "hissi_refs": ["اللسان", "المقاييس"],
        "tatawwur_refs": ["المفردات"],
        "furuq_refs": ["الفروق"],
        "occurrences": [
            {
                "word_ayah_id": 11,
                "location": "2:1:1",
                "surah": 2,
                "ayah": 1,
                "position": 1,
                "word_text": "بسبب",
                "word_plain": "بسبب",
                "pos": "N",
                "form": None,
                "lemma_ar": root,
            },
            {
                "word_ayah_id": 12,
                "location": "2:1:2",
                "surah": 2,
                "ayah": 1,
                "position": 2,
                "word_text": "الأسباب",
                "word_plain": "الاسباب",
                "pos": "N",
                "form": None,
                "lemma_ar": root,
            },
            {
                "word_ayah_id": 13,
                "location": "2:2:1",
                "surah": 2,
                "ayah": 2,
                "position": 1,
                "word_text": "سببا",
                "word_plain": "سببا",
                "pos": "N",
                "form": None,
                "lemma_ar": root,
            },
        ],
        "ayat": [
            {
                "surah": 2,
                "ayah": 1,
                "ayah_text": "نص الآية الأولى",
                "tafsir_excerpt": "مقتطف التفسير للأولى",
                "tafsir_method": "word",
                "tafsir_chars": 20,
            },
            {
                "surah": 2,
                "ayah": 2,
                "ayah_text": "نص الآية الثانية",
                "tafsir_excerpt": "مقتطف التفسير للثانية",
                "tafsir_method": "word",
                "tafsir_chars": 20,
            },
        ],
        "archive": {
            "found": True,
            "books": ["كتاب العين"],
            "lexicons": [{"book_name": "كتاب العين", "definition": "نص معجمي"}],
            "maqayis": [{"title": "المقاييس", "text": "نص المقاييس الكامل"}],
            "furuq": [{"title": "الفروق", "text": "نص الفروق الكامل"}],
            "mufradat": {
                "book_name": "المفردات",
                "definition": "نص المفردات الكامل",
            },
        },
    }
    _write(work / "bundle.json", bundle)
    return {
        "root": root,
        "base": base,
        "data": data,
        "work": work,
        "payload": payload,
        "bundle": bundle,
        "payload_path": work / "payload.json",
        "bundle_path": work / "bundle.json",
        "archive": data / "senses" / root[0] / f"{root}.json",
    }


class SenseReviewPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.fx = _make_pack_fixture(self.base)
        self.root = self.fx["root"]

    def test_build_pack_contains_required_sections_and_checks(self):
        pack = srp.build_pack(self.root, base=self.base)
        for key in (
            "origin_info",
            "hissi",
            "tatawwur",
            "furuq",
            "hissi_refs",
            "archive_summary",
            "archive",
            "senses",
            "audit_warnings",
        ):
            self.assertIn(key, pack)
        self.assertEqual(pack["origin_info"]["basis"], "hissi_explicit")
        self.assertEqual(pack["archive_summary"]["counts"]["maqayis"], 1)
        self.assertEqual(pack["archive"]["maqayis"][0]["text"], "نص المقاييس الكامل")
        self.assertEqual(pack["archive"]["mufradat"]["text"], "نص المفردات الكامل")
        self.assertEqual(len(pack["senses"]), 2)
        s1, s2 = pack["senses"]
        self.assertEqual(s1["label"], "السبب الأول")
        self.assertEqual(s1["occurrences_count"], 2)
        self.assertEqual(len(s1["occurrence_samples"]), 2)
        self.assertEqual(s1["ayah_samples"][0]["ayah_text"], "نص الآية الأولى")
        self.assertIn("مقتطف التفسير", s1["ayah_samples"][0]["tafsir_excerpt"])
        checks1 = s1["example_checks"]
        self.assertTrue(checks1["present"])
        piece1 = checks1["pieces"][0]
        self.assertTrue(piece1["in_hissi"])
        self.assertTrue(piece1["in_archive"])
        self.assertTrue(piece1["in_bundle"])
        self.assertTrue(piece1["found_gate"])
        checks2 = s2["example_checks"]
        piece2 = checks2["pieces"][0]
        self.assertFalse(piece2["in_hissi"])
        self.assertFalse(piece2["in_archive"])
        self.assertFalse(piece2["in_bundle"])
        self.assertFalse(piece2["found_gate"])
        self.assertTrue(
            any(
                f.startswith("EXAMPLE-NOT-IN-BUNDLE")
                for f in checks2["audit_example_flags"]
            )
        )
        self.assertTrue(
            any(
                "[2]:definition:POSSIBLE-OTHER-SENSE-MARKER:يقابلها" in w
                for w in pack["audit_warnings"]
            ),
            msg=pack["audit_warnings"],
        )

    def test_cli_default_writes_json_and_keeps_root_data(self):
        before = {
            p: p.read_bytes()
            for p in (
                self.fx["payload_path"],
                self.fx["bundle_path"],
                self.fx["archive"],
            )
        }
        rc, out = _run_main(srp.main, [self.root], self.base)
        self.assertEqual(rc, 0, msg=out)
        self.assertIn(f"PACK {self.root}", out)
        out_path = (
            self.base
            / "data"
            / "review"
            / "sense_round2"
            / "packs"
            / f"{self.root}.json"
        )
        self.assertTrue(out_path.exists())
        data = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(data["root"], self.root)
        self.assertEqual(len(data["senses"]), 2)
        for p, content in before.items():
            self.assertEqual(p.read_bytes(), content)

    def test_cli_markdown_and_stdout(self):
        before = self.fx["payload_path"].read_bytes()
        md_path = self.base / "pack.md"
        rc, out = _run_main(srp.main, [self.root, "--out", str(md_path)], self.base)
        self.assertEqual(rc, 0, msg=out)
        text = md_path.read_text(encoding="utf-8")
        self.assertIn("# حزمة مراجعة المعنى السياقي", text)
        self.assertIn("## المعاني الحالية", text)
        self.assertIn("السبب الأول", text)
        self.assertIn("نص المقاييس الكامل", text)
        self.assertEqual(self.fx["payload_path"].read_bytes(), before)

        rc2, out2 = _run_main(
            srp.main, [self.root, "--stdout", "--format", "json"], self.base
        )
        self.assertEqual(rc2, 0)
        parsed = json.loads(out2)
        self.assertEqual(parsed["root"], self.root)

    def test_missing_payload_returns_error(self):
        self.fx["payload_path"].unlink()
        rc, out = _run_main(srp.main, [self.root, "--stdout"], self.base)
        self.assertEqual(rc, 2)
        self.assertIn("NO-PAYLOAD", out)


class AuditQualityNewChecksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.fx = _make_pack_fixture(self.base)
        self.root = self.fx["root"]

    def _write_payload(self, senses, sync_archive=True):
        payload = _make_payload(self.root, senses)
        _write(self.fx["payload_path"], payload)
        if sync_archive:
            _write(
                self.fx["archive"],
                {**payload, "_meta": {"root_id": 1}},
            )
        return payload

    def test_other_sense_markers_and_quote_ignored(self):
        self._write_payload(
            [
                _sense(
                    1,
                    label="السبب الأول",
                    definition="**السَّبَبُ** معنى أول يقابلها معنى آخر في الباب.",
                    development="أصل واحد هو **الحبل** ويقابله وجه آخر.",
                ),
                _sense(
                    2,
                    label="السبب الثاني",
                    definition="**السَّبَبُ** تعريف فيه «يقابلها» داخل اقتباس فقط.",
                    development="تطور ثانٍ للمعنى.",
                ),
            ]
        )
        _root, issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertIn("[1]:definition:POSSIBLE-OTHER-SENSE-MARKER:يقابلها", issues)
        self.assertIn("[1]:development:POSSIBLE-OTHER-SENSE-MARKER:يقابله", issues)
        self.assertNotIn("[2]:definition:POSSIBLE-OTHER-SENSE-MARKER:يقابلها", issues)

    def test_duplicate_labels_and_definition_openings(self):
        self._write_payload(
            [
                _sense(
                    1,
                    label="السبب الأول",
                    definition="**السَّبَبُ** كلمة تدل على الحبل والوصلة في كلام العرب.",
                    development="أصل أول.",
                ),
                _sense(
                    2,
                    label="السبب الأول",
                    definition="**السَّبَبُ** كلمة تدل على الحبل والوصلة في موضع آخر.",
                    development="أصل ثانٍ.",
                ),
            ]
        )
        _root, issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertTrue(any("DUPLICATE-LABEL" in i for i in issues), msg=issues)
        self.assertTrue(
            any(i.startswith("[1]:label:DUPLICATE-LABEL:") for i in issues),
            msg=issues,
        )
        self.assertTrue(
            any(i.startswith("[2]:label:DUPLICATE-LABEL:") for i in issues),
            msg=issues,
        )
        self.assertTrue(
            any("[1]:definition:DUPLICATE-DEFINITION-OPENING:" in i for i in issues),
            msg=issues,
        )
        self.assertTrue(
            any("[2]:definition:DUPLICATE-DEFINITION-OPENING:" in i for i in issues),
            msg=issues,
        )

    def test_definition_and_example_style_warnings(self):
        self._write_payload(
            [
                _sense(
                    1,
                    label="السبب الأول والثاني والثالث والرابع والخامس والسادس",
                    definition="في هذا السياق تعريف بلا تظليل للكلمة.",
                    development="أصل واحد هو **الحبل** ثم تطور.",
                    old_example=(
                        "من كلام العرب: «شاهد عربي طويل بلا تظليل هنا» — أي كذا "
                        "[اللسان]."
                    ),
                    example_refs=["اللسان"],
                )
            ]
        )
        _root, issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertIn("[1]:definition:BAD-OPENING-TEMPLATE:في هذا السياق", issues)
        self.assertIn("[1]:definition:DEFINITION-NO-BOLD-OPENING", issues)
        self.assertIn("[1]:label:LABEL-WORD-COUNT:7", issues)
        self.assertIn("[1]:old_example:EXAMPLE-NO-BOLD-IN-QUOTE", issues)

    def test_archive_mismatch_warning(self):
        _root, clean_issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertFalse(
            any(i.startswith("PAYLOAD-ARCHIVE-MISMATCH") for i in clean_issues),
            msg=clean_issues,
        )
        doc = json.loads(self.fx["archive"].read_text(encoding="utf-8"))
        doc["senses"][0]["definition"] = "تعريف قديم في الأرشيف"
        _write(self.fx["archive"], doc)
        _root, issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertTrue(
            any(i.startswith("PAYLOAD-ARCHIVE-MISMATCH") for i in issues),
            msg=issues,
        )

    def test_existing_checks_preserved(self):
        senses = [
            _sense(
                i,
                label="السبب الأول",
                definition=f"**السَّبَبُ** تعريف {i} فيه الطائرة.",
                development=f"أصل واحد فعل يفعل للمعنى {i}.",
            )
            for i in range(1, 7)
        ]
        self._write_payload(senses)
        _root, issues = asq.audit_root(self.fx["payload_path"], base=self.base)
        self.assertIn("FRAGMENTED-SENSES:origin_count=1,senses=6", issues)
        self.assertTrue(
            any(i.endswith("MODERN-TERM:الطائرة") for i in issues), msg=issues
        )
        self.assertTrue(
            any("UNVOCALIZED-PATTERN:فعل يفعل" in i for i in issues), msg=issues
        )

    def test_cli_strict_with_tmp_base(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = asq.main([self.root], base=self.base)
        self.assertEqual(rc, 0)
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = asq.main([self.root, "--strict"], base=self.base)
        self.assertEqual(rc2, 1)


class SafePathsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def test_input_path_within_base(self):
        fp = self.base / "payload.json"
        fp.write_text("{}", encoding="utf-8")
        self.assertEqual(sp.safe_input_path(fp, bases=(self.base,)), fp.resolve())

    def test_rejects_traversal_and_outside_base(self):
        with self.assertRaises(ValueError):
            sp.safe_input_path(self.base / ".." / "outside.json", bases=(self.base,))
        with self.assertRaises(ValueError):
            sp.safe_input_path(Path("/etc/passwd"), bases=(self.base,))

    def test_output_path_outside_rejected(self):
        with self.assertRaises(ValueError):
            sp.safe_output_path(self.base / ".." / "out.json", bases=(self.base,))

    def test_safe_name_rejects_unsafe_values(self):
        for bad in ("", "   ", ".", "..", "a/b", "a\\b", "a\x00b"):
            with self.assertRaises(ValueError):
                sp.safe_name(bad)
        self.assertEqual(sp.safe_name("سبب"), "سبب")


if __name__ == "__main__":
    unittest.main(verbosity=2)
