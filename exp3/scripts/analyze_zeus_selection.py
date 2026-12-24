"""Use LEGATO scores as a proxy for the difficulty of Zeus-unscorable systems.

No model inference. Input cohort and exclusions match the published main analysis.
Intervals resample compositions jointly across the two disjoint outcome groups.
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

root = Path('docs/results/lieder-all-64/systems')
excluded = set(json.loads((root / 'bootstrap-clean.json').read_text())['excluded'])
manifest = {r['id']: r for r in map(json.loads, (root / 'manifest.jsonl').read_text().splitlines())}
by = defaultdict(dict)
for row in csv.DictReader((root / 'results.csv').open(encoding='utf-8-sig', newline='')):
    if manifest[row['id']]['composition_id'] not in excluded:
        by[row['id']][row['model']] = row
names = sorted({manifest[sid]['composition_id'] for sid in by})
rng = np.random.default_rng(0)
draws = np.stack([np.bincount(rng.integers(len(names), size=len(names)), minlength=len(names))
                  for _ in range(10000)])

def values(group, metric):
    sums, counts = np.zeros(len(names)), np.zeros(len(names))
    for sid, rows in group:
        legato = rows['legato-abc']
        if legato['metric_status'] != 'ok':
            continue
        k = names.index(manifest[sid]['composition_id'])
        sums[k] += float(legato[metric])
        counts[k] += 1
    boot_s, boot_n = draws @ sums, draws @ counts
    boot = np.divide(boot_s, boot_n, out=np.full(len(draws), np.nan), where=boot_n > 0)
    return sums, counts, boot

report = dict(source_results_sha256=hashlib.sha256((root/'results.csv').read_bytes()).hexdigest(),
              excluded=sorted(excluded), compositions=len(names), resamples=10000, seed=0,
              definition='Zeus success means metric_status=ok; LEGATO means omit its own unscorable rows.',
              caveat='LEGATO performance is a model-specific difficulty proxy. Groups are not randomized. Bootstrap intervals do not remove selection or composition confounding.',
              conditions=[])
for condition in ('typeset', 'source-pdf'):
    groups = {label: [(sid, r) for sid, r in by.items()
                      if r['zeus-lmx']['condition'] == condition
                      and (r['zeus-lmx']['metric_status'] == 'ok') == success]
              for label, success in [('zeus_scored', True), ('zeus_unscorable', False)]}
    entry = dict(condition=condition, groups={}, contrasts={})
    for label, group in groups.items():
        valid = [r for _, r in group if r['legato-abc']['metric_status'] == 'ok']
        entry['groups'][label] = dict(n=len(group), legato_scored=len(valid),
            zeus_stages=dict(Counter(
                r['zeus-lmx']['conversion_status'] + '/' + r['zeus-lmx']['metric_status'] for _, r in group)),
            legato_means={k: float(np.mean([float(r['legato-abc'][k]) for r in valid]))
                          for k in ('omr_ned', 'note_f1', 'measure_f1')})
    for metric in ('omr_ned', 'note_f1', 'measure_f1'):
        good_s, good_n, good_boot = values(groups['zeus_scored'], metric)
        bad_s, bad_n, bad_boot = values(groups['zeus_unscorable'], metric)
        delta = bad_boot - good_boot
        both = (good_n > 0) & (bad_n > 0)
        entry['contrasts'][metric] = dict(
            definition='LEGATO mean on Zeus-unscorable minus Zeus-scored systems',
            estimate=float(bad_s.sum()/bad_n.sum()-good_s.sum()/good_n.sum()),
            low=float(np.nanpercentile(delta, 2.5)), high=float(np.nanpercentile(delta, 97.5)),
            valid_resamples=int(np.isfinite(delta).sum()),
            compositions_with_both_legato_scored_groups=int(both.sum()),
            equal_weight_within_composition_difference=float(np.mean(bad_s[both]/bad_n[both]-good_s[both]/good_n[both])))
    report['conditions'].append(entry)
target = root / 'zeus-selection-analysis.json'
target.write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
