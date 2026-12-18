#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يبني حزم مراجعة مضغوطة + بيان تتبّع لكل الجذور غير المطابقة وفق منهجية 3.0.
لكل جذر: المقاييس + المعاجم ( capped ) + الأقسام النشطة الثلاثة + إحصاء جسم الحسي.
المخرجات: data/purity_audit/bundles/<root>.json + data/purity_audit/manifest.json
يرتب بالأولوية (التكرار تنازلياً). لا يكتب في القاعدة.
"""
import csv, json, sqlite3, sys
from pathlib import Path
from collections import Counter
BASE = Path('/home/ahmed/0/quran/quran-words')
sys.path.insert(0, str(BASE/'scripts'))
import gate_root
con = sqlite3.connect(BASE/'data'/'quran_words.db'); con.row_factory = sqlite3.Row
TXT = gate_root.SECTIONS
REF = list(gate_root.REF_OF.values())
OUT = BASE/'data'/'purity_audit'
BUNDLES = OUT/'bundles'; BUNDLES.mkdir(parents=True, exist_ok=True)

def archive_path(root):
    p = BASE/'data'/'roots'/root[0]/(root+'.json')
    if p.exists(): return p
    c = list((BASE/'data'/'roots').rglob(root+'.json'))
    return c[0] if c else None

def maqayis_text(src):
    m = src.get('maqayis')
    if isinstance(m, dict):
        ents = m.get('entries') or []
        return '\n'.join(e.get('text','') for e in ents if isinstance(e,dict))
    if isinstance(m, list):
        return '\n'.join(e.get('text','') if isinstance(e,dict) else str(e) for e in m)
    return ''

def main():
    bad = list(csv.DictReader(open(OUT/'nonconforming.csv', encoding='utf-8-sig')))
    bad.sort(key=lambda r: -int(r['occurrences_count']))
    manifest = []; no_archive = []; body_stats = Counter()
    for r in bad:
        root = r['root']; rid = int(r['root_id'])
        row = con.execute('SELECT s.* FROM root_ai_summary s WHERE s.root_id=?', (rid,)).fetchone()
        cur = {k: (row[k] or '') for k in TXT}
        for k in REF: cur[k] = json.loads(row[k]) if row[k] else []
        ap = archive_path(root)
        maq = ''; rm = []
        if ap:
            arch = json.load(open(ap, encoding='utf-8-sig'))
            src = arch.get('sources', arch)
            maq = maqayis_text(src)
            for e in src.get('root_meanings', []):
                if isinstance(e, dict):
                    rm.append({'book': e.get('book_name',''), 'def': (e.get('definition') or '')[:1800]})
        else:
            no_archive.append(root)
        # إحصاء جسم الحسي (النقاط بعد السطر الأول)
        lines = [ln for ln in cur['hissi'].splitlines() if ln.strip()]
        body = lines[1:]
        nb = len(body); blen = sum(len(x) for x in body)
        quality = 'weak' if (nb <= 3 or blen < 400) else 'substantive'
        body_stats[quality] += 1
        bundle = {
            'root': root, 'root_id': rid, 'occurrences_count': int(r['occurrences_count']),
            'purity_class': r['purity_class'], 'archive_path': str(ap.relative_to(BASE)) if ap else None,
            'maqayis': maq[:6000], 'root_meanings': rm, 'current': cur,
            'hissi_body': {'num_bullets': nb, 'body_len': blen, 'quality_hint': quality},
        }
        json.dump(bundle, open(BUNDLES/(root+'.json'),'w',encoding='utf-8'), ensure_ascii=False, indent=1)
        manifest.append({'root': root, 'root_id': rid, 'occurrences': int(r['occurrences_count']),
                         'purity_class': r['purity_class'], 'body_quality': quality,
                         'has_archive': bool(ap), 'status': 'pending', 'batch': None})
    json.dump(manifest, open(OUT/'manifest.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
    print('bundles:', len(manifest), '-> ', BUNDLES)
    print('missing archive:', len(no_archive), no_archive[:30])
    print('body quality:', dict(body_stats))
    print('top 20 priority:', [m['root'] for m in manifest[:20]])

if __name__ == '__main__':
    main()