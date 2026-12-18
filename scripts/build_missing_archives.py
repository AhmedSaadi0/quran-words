#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يبني الأرشيفات المفقودة (§8) للجذور غير المطابقة عبر collect_root_sources.py.
جمع مصادر برمجي مسموح (ليس توليد معاني). يسجّل النجاح/الفشل ويستمر.
"""
import json, subprocess, sys
from pathlib import Path
BASE = Path('/home/ahmed/0/quran/quran-words')
OUT = BASE/'data'/'purity_audit'
manifest = json.load(open(OUT/'manifest.json', encoding='utf-8'))
missing = [m['root'] for m in manifest if not m['has_archive']]
print('missing archives to build:', len(missing), flush=True)
ok = 0; fail = []
for i, root in enumerate(missing, 1):
    try:
        r = subprocess.run([sys.executable, str(BASE/'scripts'/'collect_root_sources.py'), root],
                           capture_output=True, text=True, timeout=120)
        ap = BASE/'data'/'roots'/root[0]/(root+'.json')
        if ap.exists():
            ok += 1
        else:
            fail.append((root, (r.stderr or r.stdout)[-200:]))
    except Exception as e:
        fail.append((root, str(e)[:200]))
    if i % 50 == 0:
        print(f'...{i}/{len(missing)} ok={ok} fail={len(fail)}', flush=True)
json.dump({'built': ok, 'failed': fail}, open(OUT/'archive_build_report.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'DONE built={ok} failed={len(fail)}', flush=True)
if fail: print('FAILURES:', fail[:20], flush=True)