"""Reuse a saved native prediction. This adapter never imports or runs a model."""
import argparse
import hashlib
import json
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('--run', required=True)
p.add_argument('--id', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
rows = json.loads((Path(a.run) / 'results.json').read_text())
matches = [r for r in rows if r['id'] == a.id and r['model'] == 'zeus-lmx']
if len(matches) != 1:
    raise ValueError('Expected exactly one cached Zeus output')
row = matches[0]
native = Path(row['native']).read_bytes()
digest = hashlib.sha256(native).hexdigest()
if digest != row['native_sha256']:
    raise ValueError('Saved native differs from the recorded inference')
target = Path(a.output)
target.write_bytes(native)
Path(str(target) + '.metadata.json').write_text(json.dumps(dict(
    inference_performed=False, source_run=str(Path(a.run).resolve()),
    source_id=a.id, native_sha256=digest, baseline_metadata=row.get('adapter_metadata', {})), indent=2))
