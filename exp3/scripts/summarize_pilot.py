"""Summarize completed runs and paired image-condition changes without dropping failures."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('run')
a = p.parse_args()
root = Path(a.run)
rows = json.loads((root / 'results.json').read_text())
print((root / 'summary.json').read_text())
diagnostics = []
for model in sorted({r['model'] for r in rows}):
    group = [r for r in rows if r['model'] == model]
    diagnostics.append(dict(model=model, n=len(group),
        inference_failures=sum(r['inference_status'] == 'failed' for r in group),
        conversion_failures=sum(r['conversion_status'] == 'failed' for r in group),
        render_failures=sum(r['render_status'] == 'failed' for r in group),
        metric_failures=sum(r['metric_status'] == 'failed' for r in group),
        hit_length_cap=sum(r.get('adapter_metadata', {}).get('hit_length_cap', False) for r in group)))
pairs = defaultdict(dict)
for row in rows:
    if row['condition'] in ('source-pdf', 'typeset'):
        # Page ids end in the condition; system ids add -s<k> after it.
        stem = row['id'].replace('-' + row['condition'], '', 1)
        pairs[(row['model'], stem)][row['condition']] = row
paired = []
for model in sorted({key[0] for key in pairs}):
    complete = [v for (m, _), v in pairs.items() if m == model and set(v) == {'source-pdf', 'typeset'}]
    valid = [v for v in complete if all(r['metric_status'] == 'ok' for r in v.values())]
    paired.append(dict(model=model, paired_n=len(complete), both_evaluated_n=len(valid),
        typeset_minus_source_note_f1=(sum(v['typeset']['note_f1']-v['source-pdf']['note_f1'] for v in valid)/len(valid)) if valid else None,
        typeset_minus_source_omr_ned=(sum(v['typeset']['omr_ned']-v['source-pdf']['omr_ned'] for v in valid)/len(valid)) if valid else None))
report = dict(diagnostics=diagnostics, paired=paired,
              note='Paired means use only pairs with both metrics available; report their denominator and failures. No significance or causal claims.')
(root / 'pilot-analysis.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
