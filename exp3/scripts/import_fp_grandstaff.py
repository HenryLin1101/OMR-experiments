"""Import FP-GrandStaff test pages: the in-domain check for PRAIG/smt-fp-grandstaff.

Gold ekern is reduced to standard kern exactly as the official parse_kern
'kern' format does (drop the '·' and '@' separators). The MusicXML reference is
derived from that kern with the same converter as predictions, so converter loss
is invisible here; this set diagnoses the model, not the converter.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from omrbench.core import read_manifest
p=argparse.ArgumentParser()
p.add_argument('--output',required=True)
p.add_argument('--dataset',default='antoniorv6/full-page-grandstaff')
p.add_argument('--revision',default='334351427faf94cdb17fecbbab8d83fcf225fa46')
p.add_argument('--split',default='test')
p.add_argument('--limit',type=int,default=10)
a=p.parse_args()
from datasets import load_dataset
output=Path(a.output).resolve()
if output.exists():
    raise ValueError('Destination exists')
output.mkdir(parents=True)
converter=Path(__file__).resolve().parents[1]/'adapters'/'convert_smt_kern.py'
rows=[]
for i,item in enumerate(load_dataset(a.dataset,revision=a.revision,split=a.split,streaming=True)):
    if i>=a.limit:
        break
    sid=f'fpgs-{a.split}-{i:04d}'
    kern=item['transcription'].replace('**ekern','**kern').replace('·','').replace('@','')
    (output/f'{sid}.png').parent.mkdir(exist_ok=True)
    item['image'].convert('RGB').save(output/f'{sid}.png')
    (output/f'{sid}.krn').write_text(kern,encoding='utf-8')
    (output/f'{sid}-gold').mkdir()
    done=subprocess.run([sys.executable,str(converter),'--spines','2',str(output/f'{sid}.krn'),str(output/f'{sid}-gold'/'reference.musicxml')],capture_output=True,text=True)
    if done.returncode:
        print(f'{sid}: gold kern does not convert, skipped: {done.stderr.strip().splitlines()[-1]}')
        continue
    rows.append({'id':sid,'score_id':sid,'dataset':a.dataset,'revision':a.revision,'split':a.split,'texture':'piano','condition':'synthetic-in-domain','scope':'page','image':f'{sid}.png','reference':f'{sid}-gold/reference.musicxml','native_reference':f'{sid}.krn','native_format':'kern','training_overlap':'official held-out test split of the checkpoint training set','source_index':i})
if not rows:
    raise ValueError('No samples')
manifest=output/'manifest.jsonl'
manifest.write_text(''.join(json.dumps(r)+'\n' for r in rows))
read_manifest(manifest)
print(f'{manifest}: {len(rows)} {a.split} pages')
