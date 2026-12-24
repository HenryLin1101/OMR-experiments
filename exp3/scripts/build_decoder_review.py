"""Diagnostic review: first rescued system per retained composition/condition.

Purposive inspection sample, not a random sample or a human-evaluation result.
"""
import argparse
import json
import shutil
from pathlib import Path
from omrbench.report import build_report

p = argparse.ArgumentParser()
p.add_argument('run')
p.add_argument('--exclude-report', required=True)
a = p.parse_args()
root = Path(a.run).resolve()
samples = {r['id']: r for r in json.loads((root/'provenance.json').read_text())['samples']}
rows = json.loads((root/'results.json').read_text())
audit = json.loads((root/'temporal-audit.json').read_text())
excluded = set(json.loads(Path(a.exclude_report).read_text())['excluded'])
selected, seen = [], set()
for row in rows:
    sid = row['id']
    sample = samples[sid]
    key = (sample['composition_id'], row['condition'])
    if (sample['composition_id'] not in excluded and key not in seen
            and not audit[sid]['baseline_scored'] and audit[sid]['alternative_scored']):
        seen.add(key)
        selected.append(row)
target = root/'rescued-review'
target.mkdir(exist_ok=True)
for row in selected:
    out = target/'references'/row['id']
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(root/'references'/row['id']/'result.json', out/'result.json')
(target/'results.json').write_text(json.dumps(selected, indent=2))
(target/'selection.json').write_text(json.dumps(dict(
    policy='First rescued system per retained composition and condition, in manifest order; diagnostic, non-random',
    n=len(selected), ids=[r['id'] for r in selected]), indent=2))
build_report(target, list(samples.values()), selected)
print(target/'review.html')
