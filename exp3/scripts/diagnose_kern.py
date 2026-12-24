"""Classify native Kern predictions by their first Humdrum structural error.

Read-only diagnosis: native outputs are never modified or repaired. The same
fixed two-spine header as convert_smt_kern.py is assumed when absent.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from omrbench.kern import check, primary

p = argparse.ArgumentParser()
p.add_argument('runs', nargs='+')
p.add_argument('--model', default='smtpp-kern')
p.add_argument('--spines', type=int, default=2)
p.add_argument('--output')
a = p.parse_args()
rows = []
for run in a.runs:
    for case in sorted((Path(run) / 'predictions' / a.model).iterdir()):
        result = json.loads((case / 'result.json').read_text(encoding='utf-8'))
        meta = result.get('adapter_metadata', {})
        found, stats = check((case / 'native.krn').read_text(encoding='utf-8'), a.spines)
        log = case / 'prediction-conversion-log' / 'stderr.log'
        err = [l for l in log.read_text(encoding='utf-8', errors='replace').splitlines() if l.strip()] if log.exists() else []
        rows.append(dict(run=Path(run).name, id=case.name, condition=result.get('condition'),
                         conversion=result.get('conversion_status'), metric=result.get('metric_status'),
                         hit_length_cap=meta.get('hit_length_cap'), scale=meta.get('preprocessing', {}).get('scale'),
                         cause=primary(found, stats, meta), issues=found, **stats,
                         converter_error=err[-1][:200] if err else None))
for r in rows:
    print(f"{r['id']:<40} {r['conversion']:<7} {r['cause']:<22} lines={r['lines']:<4} notes={r['notes']:<4} "
          f"rests={r['rests']:<4} {r['issues'].get(r['cause'], {}).get('text', '')[:50]}")
print()
for (conv, cause), n in sorted(Counter((r['conversion'], r['cause']) for r in rows).items()):
    print(f'{conv:<7} {cause:<22} {n}')
if a.output:
    Path(a.output).write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding='utf-8')
