"""Import official OLiMPiC release samples using its published split list."""
import argparse
import hashlib
import json
from pathlib import Path
from omrbench.core import read_manifest
p=argparse.ArgumentParser()
p.add_argument('--root',required=True)
p.add_argument('--output',required=True)
p.add_argument('--split',choices=['test','dev'],default='test')
p.add_argument('--limit',type=int)
p.add_argument('--one-per-score',action='store_true')
a=p.parse_args()
root=Path(a.root).resolve(); output=Path(a.output).resolve()
if output.exists():
    raise ValueError('Destination exists')
split_file=root/f'samples.{a.split}.txt'
revision='olimpic-1.0-scanned.2024-02-12:'+hashlib.sha256(split_file.read_bytes()).hexdigest()
rows=[]; seen=set()
for sample in split_file.read_text().splitlines():
    sample=sample.strip()
    if not sample:
        continue
    stem=root/sample
    score_id=stem.parent.name
    if a.one_per_score and score_id in seen:
        continue
    required=[Path(str(stem)+ext) for ext in ['.png','.musicxml','.lmx']]
    if not all(f.is_file() for f in required):
        raise ValueError(f'Incomplete official sample: {sample}')
    seen.add(score_id)
    rows.append({'id':'olimpic-'+sample.replace('/','-'),'score_id':score_id,'dataset':'OLiMPiC-1.0-scanned','revision':revision,'split':a.split,'texture':'piano','condition':'scanned','scope':'system','image':str(required[0]),'reference':str(required[1]),'native_reference':str(required[2]),'native_format':'lmx','training_overlap':'per-model audit required; official OLiMPiC held-out score','source_sample':sample,'license':'CC-BY-SA; see original release LICENSE'})
    if a.limit and len(rows)>=a.limit:
        break
if not rows:
    raise ValueError('No samples')
output.mkdir(parents=True)
manifest=output/'manifest.jsonl'
manifest.write_text(''.join(json.dumps(r)+'\n' for r in rows))
read_manifest(manifest)
print(f'{manifest}: {len(rows)} official {a.split} samples')
