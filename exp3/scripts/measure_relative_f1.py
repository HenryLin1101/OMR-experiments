"""Recompute measure_f1 (onsets relative to each measure) for runs made before it
was added to the pipeline; uses the same omrbench.core definition. One early
rhythm error shifts every later absolute onset and can collapse note_f1 although
almost every note is right; measure_f1 contains that cascade to one measure. A
missed or extra measure still shifts the rest of that part.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from omrbench.core import measure_events as events


p = argparse.ArgumentParser()
p.add_argument('run')
p.add_argument('manifest')
a = p.parse_args()
manifest = Path(a.manifest)
refs = {}
for line in manifest.read_text(encoding='utf-8').splitlines():
    if line.strip():
        row = json.loads(line)
        refs[row['id']] = manifest.parent / row['reference']
groups, gold = defaultdict(list), {}
for r in json.loads((Path(a.run) / 'results.json').read_text(encoding='utf-8')):
    if r.get('metric_status') != 'ok':
        continue
    g = gold.setdefault(r['id'], events(refs[r['id']]))
    pred = events(r['converted'])
    total = sum(pred.values()) + sum(g.values())
    f1 = 2 * sum((pred & g).values()) / total if total else 1.0
    groups[(r['model'], r['condition'])].append((r['note_f1'], f1))
for (model, condition), values in sorted(groups.items()):
    print(f'{model:<20} {condition:<20} n={len(values):<3} '
          f'note_f1={sum(x for x, _ in values) / len(values):.3f} '
          f'measure_f1={sum(y for _, y in values) / len(values):.3f}')
