"""Cluster-bootstrap confidence intervals, resampling compositions, not samples.

Systems and pages of one composition share engraving, key and style, so they are
not independent observations. Each statistic is a ratio of per-composition sums
(sum / count), recomputed on compositions drawn with replacement; intervals are
percentile intervals. Failures are kept: success-only statistics count only
scored samples, failure-as-1 OMR-NED counts every eligible sample.
"""
import argparse
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import numpy as np


def clusters(rows, value):
    """Per-composition (sum, count) of value(row), skipping rows where it is None."""
    out = defaultdict(lambda: [0.0, 0])
    for row in rows:
        v = value(row)
        if v is not None:
            out[row['composition']][0] += v
            out[row['composition']][1] += 1
    return out


def interval(cluster, names, draws):
    sums = np.array([cluster[n][0] if n in cluster else 0.0 for n in names])
    counts = np.array([cluster[n][1] if n in cluster else 0 for n in names])
    if counts.sum() == 0:
        return None
    total_s, total_c = draws @ sums, draws @ counts
    keep = total_c > 0
    boot = total_s[keep] / total_c[keep]
    return dict(estimate=float(sums.sum() / counts.sum()), low=float(np.percentile(boot, 2.5)),
                high=float(np.percentile(boot, 97.5)), n=int(counts.sum()),
                compositions=int((counts > 0).sum()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('run')
    p.add_argument('manifest')
    p.add_argument('--resamples', type=int, default=10000)
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--exclude', nargs='*', default=[], help='composition ids to drop, e.g. training overlap')
    p.add_argument('--output')
    a = p.parse_args()
    manifest = {}
    for line in Path(a.manifest).read_text(encoding='utf-8').splitlines():
        if line.strip():
            row = json.loads(line)
            manifest[row['id']] = row['composition_id']
    unknown = set(a.exclude) - set(manifest.values())
    if unknown:
        raise ValueError(f'Unknown compositions: {sorted(unknown)}')
    rows = [r for r in json.loads((Path(a.run) / 'results.json').read_text(encoding='utf-8'))
            if r['inference_status'] != 'unsupported_scope' and manifest[r['id']] not in a.exclude]
    for r in rows:
        r['composition'] = manifest[r['id']]
        r['pair'] = r['id'].replace('-' + r['condition'], '', 1)
        r['scored'] = r['metric_status'] == 'ok'
    names = sorted({r['composition'] for r in rows})
    rng = np.random.default_rng(a.seed)
    # Multiplicity of each composition in each resample.
    draws = np.stack([np.bincount(rng.integers(0, len(names), len(names)), minlength=len(names))
                      for _ in range(a.resamples)])
    ok = lambda key: (lambda r: r[key] if r['scored'] else None)
    stats = {
        'conversion_success_rate': lambda r: float(r['conversion_status'] == 'ok'),
        'scored_rate': lambda r: float(r['scored']),
        'omr_ned_success_only': ok('omr_ned'),
        'omr_ned_failure_as_1': lambda r: r['omr_ned'] if r['scored'] else 1.0,
        'note_f1_success_only': ok('note_f1'),
        'measure_f1_success_only': ok('measure_f1'),
    }
    report = dict(run=Path(a.run).name, resamples=a.resamples, seed=a.seed, unit='composition',
                  compositions=len(names), excluded=sorted(a.exclude), cells=[], paired_conditions=[], model_contrasts=[])
    models = sorted({r['model'] for r in rows})
    conditions = sorted({r['condition'] for r in rows})
    for model in models:
        for condition in conditions:
            group = [r for r in rows if r['model'] == model and r['condition'] == condition]
            if group:
                report['cells'].append(dict(model=model, condition=condition, **{
                    k: interval(clusters(group, f), names, draws) for k, f in stats.items()}))
    # Same system, typeset minus source-pdf; only pairs scored in both.
    if {'typeset', 'source-pdf'} <= set(conditions):
        for model in models:
            pairs = defaultdict(dict)
            for r in rows:
                if r['model'] == model:
                    pairs[r['pair']][r['condition']] = r
            both = [v for v in pairs.values() if set(v) == {'typeset', 'source-pdf'}]
            scored = [v for v in both if v['typeset']['scored'] and v['source-pdf']['scored']]
            diff = lambda key: [dict(composition=v['typeset']['composition'],
                                     d=v['typeset'][key] - v['source-pdf'][key]) for v in scored]
            entry = dict(model=model, pairs=len(both), both_scored=len(scored))
            for key in ('note_f1', 'measure_f1', 'omr_ned'):
                entry[f'typeset_minus_source_{key}'] = interval(clusters(diff(key), lambda r: r['d']), names, draws)
            report['paired_conditions'].append(entry)
    # Same sample, model A minus model B: failure-as-1 OMR-NED over all samples,
    # and success-only metrics over samples both models scored.
    for condition in conditions:
        by = defaultdict(dict)
        for r in rows:
            if r['condition'] == condition:
                by[r['id']][r['model']] = r
        for m1, m2 in combinations(models, 2):
            shared = [v for v in by.values() if m1 in v and m2 in v]
            both = [v for v in shared if v[m1]['scored'] and v[m2]['scored']]
            def diff(items, value):
                return [dict(composition=v[m1]['composition'], d=value(v[m1]) - value(v[m2])) for v in items]
            fail1 = lambda r: r['omr_ned'] if r['scored'] else 1.0
            report['model_contrasts'].append(dict(
                condition=condition, a=m1, b=m2, samples=len(shared), both_scored=len(both),
                a_minus_b_omr_ned_failure_as_1=interval(clusters(diff(shared, fail1), lambda r: r['d']), names, draws),
                a_minus_b_omr_ned_both_scored=interval(clusters(diff(both, lambda r: r['omr_ned']), lambda r: r['d']), names, draws),
                a_minus_b_measure_f1_both_scored=interval(clusters(diff(both, lambda r: r['measure_f1']), lambda r: r['d']), names, draws)))
    fmt = lambda c: '-' if c is None else f"{c['estimate']:.3f} [{c['low']:.3f}, {c['high']:.3f}] n={c['n']}/{c['compositions']}c"
    for c in report['cells']:
        print(f"{c['model']:<20} {c['condition']:<11} " + '  '.join(f"{k}={fmt(c[k])}" for k in
              ('scored_rate', 'omr_ned_success_only', 'omr_ned_failure_as_1', 'measure_f1_success_only')))
    for c in report['paired_conditions']:
        print(f"pair {c['model']:<20} typeset-source note_f1={fmt(c['typeset_minus_source_note_f1'])} "
              f"measure_f1={fmt(c['typeset_minus_source_measure_f1'])} omr_ned={fmt(c['typeset_minus_source_omr_ned'])}")
    for c in report['model_contrasts']:
        print(f"{c['condition']:<11} {c['a']} - {c['b']}: ned_fail1={fmt(c['a_minus_b_omr_ned_failure_as_1'])} "
              f"ned_both={fmt(c['a_minus_b_omr_ned_both_scored'])}")
    if a.output:
        Path(a.output).write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
