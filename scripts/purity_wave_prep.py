#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تحضير موجة: purity_wave_prep.py --wave W --size N --batch B
يختار أول N جذراً pending (مرتبة بالتكرار)، يقسمها دفعات B، ويكتب ملفات تعيين للمدققين.
"""
import argparse, json
from pathlib import Path
BASE = Path('/home/ahmed/0/quran/quran-words')
OUT = BASE/'data'/'purity_audit'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wave', type=int, required=True)
    ap.add_argument('--size', type=int, default=20)
    ap.add_argument('--batch', type=int, default=5)
    a = ap.parse_args()
    manifest = json.load(open(OUT/'manifest.json', encoding='utf-8'))
    pending = [m for m in manifest if m['status']=='pending']
    pick = pending[:a.size]
    wdir = OUT/'waves'/('wave_%02d' % a.wave); wdir.mkdir(parents=True, exist_ok=True)
    batches = [pick[i:i+a.batch] for i in range(0, len(pick), a.batch)]
    for k, b in enumerate(batches, 1):
        assign = {'wave': a.wave, 'batch': k, 'output_dir': str(wdir),
                  'roots': [{'root': m['root'], 'root_id': m['root_id'], 'occurrences': m['occurrences'],
                             'purity_class': m['purity_class'], 'body_quality': m['body_quality'],
                             'bundle': str(OUT/'bundles'/(m['root']+'.json'))} for m in b]}
        json.dump(assign, open(wdir/('batch_%02d.json' % k),'w',encoding='utf-8'), ensure_ascii=False, indent=1)
        for m in b: m['batch'] = 'wave_%02d/batch_%02d' % (a.wave, k)
    json.dump(manifest, open(OUT/'manifest.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
    print('WAVE %d: %d roots in %d batches -> %s' % (a.wave, len(pick), len(batches), wdir))
    for k, b in enumerate(batches, 1):
        print('  batch_%02d: %s' % (k, ', '.join(m['root'] for m in b)))

if __name__ == '__main__':
    main()