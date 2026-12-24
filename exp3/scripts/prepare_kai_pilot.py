"""Package two existing kai evaluation samples. This is a pipeline smoke test.
The reference MusicXML is derived from existing gold ABC, not independently
validated MusicXML. Do not interpret this pilot as a definitive benchmark.
"""
import hashlib
import json
import subprocess
from pathlib import Path
from datasets import load_from_disk

root=Path(__file__).resolve().parents[1]
source=Path('/home/allegro/legato/datasets/eval_pdmx_test')
output=root/'data'/'kai-existing-pilot'
if output.exists():
    raise ValueError('Pilot data already exists')
output.mkdir(parents=True)
ds=load_from_disk(str(source))
rows=[]
for i in range(2):
    item=ds[i]
    sid=f'pilot-{i:02}'
    item['image'].save(output/f'{sid}.png')
    abc=output/f'{sid}.abc'
    abc.write_text(item['transcription'],encoding='utf-8')
    xml=output/f'{sid}.musicxml'
    subprocess.run(['/home/allegro/legato/.venv/bin/python',str(root/'adapters'/'convert_abc.py'),'--repo','/home/allegro/legato',str(abc),str(xml)],check=True)
    rows.append({'id':sid,'score_id':str(item['filename']),'dataset':'kai-existing-eval-pdmx-test-PILOT','revision':hashlib.sha256((source/'state.json').read_bytes()).hexdigest(),'split':'test','texture':'unclassified','condition':'existing-rendered-unverified','scope':'page','image':f'{sid}.png','reference':f'{sid}.musicxml','native_reference':f'{sid}.abc','native_format':'abc','training_overlap':'unknown','reference_origin':'existing gold ABC converted by LEGATO abc2xml; not independently verified'})
(output/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
print(output/'manifest.jsonl')
