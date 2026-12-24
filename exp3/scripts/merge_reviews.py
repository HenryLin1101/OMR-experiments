"""Join independently exported reviewer CSVs to hidden model identities."""
import argparse
import csv
import json
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--run',required=True)
p.add_argument('--reviews',nargs='+',required=True)
p.add_argument('--output',required=True)
a=p.parse_args()
run=Path(a.run)
mapping={r['blind_id']:r for r in json.loads((run/'blind-map.json').read_text())}
metrics={(r['id'],r['model']):r for r in json.loads((run/'results.json').read_text())}
rows=[];seen=set()
for file in a.reviews:
    with open(file,encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            if row['blind_id'] not in mapping or not row.get('reviewer'):
                raise ValueError('Unknown blind id or missing reviewer')
            key=(row['reviewer'],row['blind_id'])
            if key in seen:
                raise ValueError(f'Duplicate review: {key}')
            seen.add(key)
            identity=mapping[row['blind_id']]
            result=metrics[(identity['sample_id'],identity['model'])]
            rows.append({**row,**identity,**{k:result.get(k) for k in ['texture','condition','scope','omr_ned','note_f1','inference_status','conversion_status','render_status']}})
with open(a.output,'w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['blind_id']);w.writeheader();w.writerows(rows)
print(f'Joined {len(rows)} reviews')
