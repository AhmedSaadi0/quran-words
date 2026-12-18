#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تثبيت دفعة موجة وفق منهجية 3.0:
    verify_commit_batch.py <wave_dir> [--date YYYY-MM-DD] [--model M]

لكل <root>.json في المجلد: يستدعي apply_audited_payload.py (بوابة 3.0 + كاشف
قوالب + معاملة على الأعمدة النشطة + أرشيف)، ويحدّث manifest.json (done/failed).
عند الفشل يحفظ بطاقة في data/review.
"""
import json, subprocess, sys
from pathlib import Path
BASE = Path('/home/ahmed/0/quran/quran-words')
OUT = BASE/'data'/'purity_audit'
DEFAULT_MODEL = 'v3-methodology/3.0'
import sqlite3
con = sqlite3.connect(BASE/'data'/'quran_words.db'); con.row_factory = sqlite3.Row

def main():
    if len(sys.argv) < 2:
        print('Usage: verify_commit_batch.py <wave_dir> [--date D] [--model M]'); return 2
    wave_dir = Path(sys.argv[1])
    gen = '2026-11-10'
    if '--date' in sys.argv: gen = sys.argv[sys.argv.index('--date')+1]
    model = DEFAULT_MODEL
    if '--model' in sys.argv: model = sys.argv[sys.argv.index('--model')+1]
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT/'manifest.json'
    manifest = json.load(open(manifest_path, encoding='utf-8')) if manifest_path.exists() else []
    idx = {m['root']: m for m in manifest}
    applied = []; failed = []
    for p in sorted(wave_dir.glob('*.json')):
        root = p.stem
        r = con.execute('SELECT id FROM roots WHERE root=?', (root,)).fetchone()
        if not r:
            failed.append((root, 'no root in DB')); continue
        rid = r['id']
        res = subprocess.run([sys.executable, str(BASE/'scripts'/'apply_audited_payload.py'), str(p), str(rid),
                              '--model', model, '--date', gen,
                              '--note', 'تدقيق لغوي §10 — موجة التصفية الكاملة'],
                             capture_output=True, text=True, timeout=120)
        out = (res.stdout or '') + (res.stderr or '')
        if res.returncode == 0 and 'APPLIED' in out:
            applied.append(root)
            if root in idx: idx[root]['status'] = 'done'
        else:
            failed.append((root, out.strip()[-300:]))
            if root in idx: idx[root]['status'] = 'failed'
            subprocess.run([sys.executable, str(BASE/'scripts'/'save_for_review.py'), str(p), root],
                           capture_output=True, text=True, timeout=60)
    json.dump(manifest, open(manifest_path,'w',encoding='utf-8'), ensure_ascii=False, indent=1)
    print('APPLIED (%d): %s' % (len(applied), ', '.join(applied)))
    print('FAILED (%d):' % len(failed))
    for root, reason in failed: print('  [%s] %s' % (root, reason))
    done = sum(1 for m in manifest if m['status']=='done')
    pend = sum(1 for m in manifest if m['status']=='pending')
    fail = sum(1 for m in manifest if m['status']=='failed')
    print('MANIFEST: done=%d pending=%d failed=%d total=%d' % (done, pend, fail, len(manifest)))
    return 0

if __name__ == '__main__':
    sys.exit(main())