"""Compare a cached-output Delinearizer run with the unchanged Zeus baseline."""
import argparse
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np


def temporal_audit(path):
    """Count suspicious XML timing, without repairing or normalizing anything."""
    counts = Counter()
    for part in ET.parse(path).getroot().findall('part'):
        for measure in part.findall('measure'):
            cursor, last_onset = Fraction(0), None
            for element in measure:
                duration = Fraction(element.findtext('duration', '0'))
                if element.tag in ('backup', 'forward'):
                    cursor += duration * (-1 if element.tag == 'backup' else 1)
                    if cursor < 0:
                        counts['negative_cursor_positions'] += 1
                    last_onset = None
                elif element.tag == 'note':
                    chord = element.find('chord') is not None
                    if chord and last_onset is None:
                        counts['chords_without_preceding_note'] += 1
                    onset = last_onset if chord and last_onset is not None else cursor
                    if onset < 0:
                        counts['negative_note_positions'] += 1
                    if element.find('pitch') is None and element.find('rest') is None and element.find('unpitched') is None:
                        counts['notes_without_pitch_or_rest'] += 1
                    if not chord:
                        last_onset = onset
                        if element.find('grace') is None:
                            cursor += duration
    return dict(counts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--baseline', required=True)
    p.add_argument('--alternative', required=True)
    p.add_argument('--exclude-report', required=True)
    p.add_argument('--partial', action='store_true', help='Explicitly allow the smoke subset')
    a = p.parse_args()
    base_root, alt_root = Path(a.baseline), Path(a.alternative)
    baseline = {r['id']: r for r in json.loads((base_root/'results.json').read_text()) if r['model'] == 'zeus-lmx'}
    alternative = {r['id']: r for r in json.loads((alt_root/'results.json').read_text())}
    manifest = {r['id']: r for r in json.loads((base_root/'provenance.json').read_text())['samples']}
    alt_manifest = {r['id']: r for r in json.loads((alt_root/'provenance.json').read_text())['samples']}
    excluded = set(json.loads(Path(a.exclude_report).read_text())['excluded'])
    if set(baseline) != set(alternative):
        if not a.partial or not set(alternative) <= set(baseline):
            raise ValueError('Different image cohorts')
        baseline = {sid: baseline[sid] for sid in alternative}
    for name in ('musicdiff', 'music21', 'converter21', 'verovio', 'Pillow'):
        packages = [json.loads((r/'provenance.json').read_text())['packages'][name] for r in (base_root, alt_root)]
        if packages[0] != packages[1]:
            raise ValueError(f'Scoring package changed: {name}: {packages}')
    audit = {}
    for sid, row in alternative.items():
        for field in ('reference_sha256', 'image_sha256', 'bbox'):
            if manifest[sid].get(field) != alt_manifest[sid].get(field):
                raise ValueError(f'Input/reference changed: {sid} {field}')
        digest = hashlib.sha256(Path(baseline[sid]['native']).read_bytes()).hexdigest()
        if digest != baseline[sid]['native_sha256'] or digest != row.get('native_sha256'):
            raise ValueError(f'Native output changed: {sid}')
        if row['adapter_metadata'].get('inference_performed') is not False:
            raise ValueError('Run performed new inference')
        info = dict(baseline_scored=baseline[sid]['metric_status'] == 'ok', alternative_scored=row['metric_status'] == 'ok')
        if info['baseline_scored'] and info['alternative_scored']:
            info['metric_changes'] = {key:row[key]-baseline[sid][key] for key in ('omr_ned','note_f1','measure_f1')}
        if row['conversion_status'] == 'ok':
            info['xml_timing_flags'] = temporal_audit(row['converted'])
            log = Path(row['converted']).parent/'prediction-conversion-log/stderr.log'
            info['converter_diagnostic_lines'] = len(log.read_text().splitlines()) if log.exists() else None
        audit[sid] = info


    def summarize(ids):
        names = sorted({manifest[sid]['composition_id'] for sid in ids})
        rng = np.random.default_rng(0)
        draws = np.stack([np.bincount(rng.integers(len(names), size=len(names)), minlength=len(names)) for _ in range(10000)])
        output = []
        for condition in ('typeset', 'source-pdf'):
            group = [sid for sid in ids if baseline[sid]['condition'] == condition]
            both = [sid for sid in group if audit[sid]['baseline_scored'] and audit[sid]['alternative_scored']]
            rescued = [sid for sid in group if not audit[sid]['baseline_scored'] and audit[sid]['alternative_scored']]
            lost = [sid for sid in group if audit[sid]['baseline_scored'] and not audit[sid]['alternative_scored']]
            cell = dict(condition=condition, n=len(group), both_scored=len(both), rescued=len(rescued), regressed=len(lost),
                        rescued_with_timing_flags=sum(bool(audit[sid].get('xml_timing_flags')) for sid in rescued))
            cell['paired_changed_cases'] = {key:sum(abs(alternative[sid][key]-baseline[sid][key])>1e-12 for sid in both)
                for key in ('omr_ned','note_f1','measure_f1')}
            for label, rows in [('baseline', baseline), ('original_decoder', alternative)]:
                ok = [rows[sid] for sid in group if rows[sid]['metric_status'] == 'ok']
                cell[label] = dict(scored=len(ok), conversion_ok=sum(rows[sid]['conversion_status']=='ok' for sid in group),
                    mean_omr_ned_success_only=float(np.mean([r['omr_ned'] for r in ok])) if ok else None,
                    mean_measure_f1_success_only=float(np.mean([r['measure_f1'] for r in ok])) if ok else None,
                    mean_omr_ned_failure_as_1=float(np.mean([rows[sid]['omr_ned'] if rows[sid]['metric_status']=='ok' else 1 for sid in group])))
            for label, selected in [('both_scored', both), ('rescued', rescued)]:
                cell[label+'_means'] = {model: {metric: float(np.mean([rows[sid][metric] for sid in selected]))
                    for metric in ('omr_ned', 'note_f1', 'measure_f1')} for model, rows in [('original_decoder', alternative), ('baseline', baseline)]
                    if selected and all(rows[sid]['metric_status']=='ok' for sid in selected)}
            for metric in ('omr_ned', 'note_f1', 'measure_f1'):
                if not both:
                    continue
                sums, counts = np.zeros(len(names)), np.zeros(len(names))
                for sid in both:
                    k = names.index(manifest[sid]['composition_id'])
                    sums[k] += alternative[sid][metric]-baseline[sid][metric]
                    counts[k] += 1
                denominator = draws @ counts
                keep = denominator > 0
                boot = (draws @ sums)[keep]/denominator[keep]
                cell['paired_original_minus_baseline_'+metric] = dict(estimate=float(sums.sum()/counts.sum()),
                    low=float(np.percentile(boot, 2.5)), high=float(np.percentile(boot, 97.5)), n=len(both))
            output.append(cell)
        return dict(compositions=len(names), conditions=output)


    verification_path = alt_root/'current-decoder-verification/verification.json'
    verification = json.loads(verification_path.read_text()) if verification_path.exists() else None
    if verification is not None:
        if (verification['statuses_matching'] != verification['n']
                or verification['successful_xml_identical'] != verification['baseline_conversion_success']):
            raise ValueError('Installed Decoder no longer reproduces the stored baseline')
    report = dict(inference_performed=False, partial=a.partial, n=len(alternative), native_hashes_verified=True, inputs_and_references_verified=True,
        historical_baseline_reproduction={k:v for k,v in verification.items() if k!='records'} if verification else None,
        scoring_packages_verified=True, bootstrap=dict(unit='composition', resamples=10000, seed=0), excluded=sorted(excluded),
        caution='Scorable is not semantically valid. Original decoder and music21 may tolerate timing errors. Conditional means have different denominators; paired means isolate score changes on previously scorable cases.',
        all_compositions=summarize(list(baseline)),
        main_cohort=summarize([sid for sid in baseline if manifest[sid]['composition_id'] not in excluded]))
    (alt_root/'decoder-comparison.json').write_text(json.dumps(report, indent=2)+'\n')
    (alt_root/'temporal-audit.json').write_text(json.dumps(audit, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
