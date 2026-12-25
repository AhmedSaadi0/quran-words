#!/usr/bin/env python3
"""جلب التحرير والتنوير (ابن عاشور) مهيكلًا بالآيات من Tafsir API (مغذّى QUL/Tarteel).

المصدر: https://github.com/spa5k/tafsir_api — طبعة ar-tafseer-tahrir-al-tanwir
(غير متوفرة في Quran.com API مباشرة؛ QUL هو مصدر بيانات منظومتها).

الاستعمال:
  python3 scripts/fetch_ibn_ashur_tafsir.py [--tag v1.2.1] [--delay 0.2]

المخرج: data/sources_raw/ibn_ashur_tanwir/surah_001.json ... surah_114.json + manifest.json
كل ملف: [{surah, ayah, text}] — استئناف تلقائي (يتخطى الملفات الصالحة).
"""

import argparse
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "sources_raw" / "ibn_ashur_tanwir"
SLUG = "ar-tafseer-tahrir-al-tanwir"


CDNS = [
    "https://cdn.jsdelivr.net/gh/spa5k/tafsir_api@{tag}/tafsir",
    "https://fastly.jsdelivr.net/gh/spa5k/tafsir_api@{tag}/tafsir",
    "https://gcore.jsdelivr.net/gh/spa5k/tafsir_api@{tag}/tafsir",
    "https://cdn.statically.io/gh/spa5k/tafsir_api/main/tafsir",
    "https://rawcdn.githack.com/spa5k/tafsir_api/main/tafsir",
    "https://raw.githubusercontent.com/spa5k/tafsir_api/main/tafsir",
]


def fetch_rel(path, tag, retries=4):
    errs = []
    for base in CDNS:
        url = base.format(tag=tag) + path
        delay = 2
        for _ in range(retries):
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "quran-words-research/1.0"}
                )
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read().decode("utf-8"), url
            except Exception as e:
                errs.append(f"{url[:60]}: {e}")
                time.sleep(delay)
                delay = min(delay * 2, 30)
                if "403" in str(e) or "429" in str(e):
                    break  # جرّب CDN التالي فورًا
    print("  FAIL " + path + " :: " + " | ".join(errs[-3:]), flush=True)
    return None, None


def fetch(url, retries=6):
    delay = 2
    for _ in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "quran-words-research/1.0"}
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except Exception as e:
            print(f"  retry {url[-40:]}: {e}", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 60)
    return None


def valid(fp: Path) -> bool:
    try:
        d = json.loads(fp.read_text(encoding="utf-8"))
        return (
            isinstance(d, list)
            and len(d) > 0
            and all(isinstance(e, dict) and e.get("text") and e.get("ayah") for e in d)
        )
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v1.2.1")
    ap.add_argument("--delay", type=float, default=0.2)
    ap.add_argument("--jobs", type=int, default=1)
    ns = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    def url(tag, surah):
        return (
            f"https://cdn.jsdelivr.net/gh/spa5k/tafsir_api@{tag}"
            f"/tafsir/{SLUG}/{surah}.json"
        )

    manifest_p = OUT / "manifest.json"
    manifest = (
        json.loads(manifest_p.read_text(encoding="utf-8"))
        if manifest_p.exists()
        else {}
    )
    got = skipped = 0

    def do_one(s):
        fp = OUT / f"surah_{s:03d}.json"
        if fp.exists() and valid(fp):
            return ("skip", s, 0, 0)
        raw, got_url = fetch_rel(f"/{SLUG}/{s}.json", ns.tag)
        if raw is None and ns.tag != "main":
            raw, got_url = fetch_rel(f"/{SLUG}/{s}.json", "main")
        if raw is None:
            return ("fail", s, 0, 0)
        try:
            d = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return ("fail", s, 0, 0)
        if not (
            isinstance(d, list)
            and d
            and all(isinstance(e, dict) and e.get("text") for e in d)
        ):
            return ("fail", s, 0, 0)
        fp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        return ("ok", s, len(d), sum(len(e["text"]) for e in d))

    if ns.jobs > 1:
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=ns.jobs) as ex:
            for res in ex.map(do_one, range(1, 115)):
                if res[0] == "skip":
                    skipped += 1
                elif res[0] == "ok":
                    got += 1
                    manifest[str(res[1])] = {"ayahs": res[2], "chars": res[3]}
                else:
                    print(f"! surah {res[1]}: failed")
                time.sleep(ns.delay)
    else:
        for s in range(1, 115):
            res = do_one(s)
            if res[0] == "skip":
                skipped += 1
                continue
            if res[0] == "fail":
                print(f"! surah {s}: failed")
                continue
            manifest[str(s)] = {"ayahs": res[2], "chars": res[3]}
            got += 1
            if got % 20 == 0:
                print(f"  {got} new...", flush=True)
            time.sleep(ns.delay)
    manifest["_meta"] = {
        "slug": SLUG,
        "source": "spa5k/tafsir_api (QUL/Tarteel data)",
        "tag": ns.tag,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_p.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(
        f"DONE: new={got} skipped={skipped} total_files={len(list(OUT.glob('surah_*.json')))}"
    )


if __name__ == "__main__":
    main()
