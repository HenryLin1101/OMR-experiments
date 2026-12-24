"""Resume completed cached-output cases into a fresh run; score the rest on CPUs.

All cases call the existing benchmark runner unchanged. Never performs inference.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import multiprocessing
from pathlib import Path
import shutil
from omrbench.core import run, csv_write
from omrbench.report import build_report


def rewrite(value, old, new):
    if isinstance(value, str):
        return value.replace(str(old), str(new))
    if isinstance(value, list):
        return [rewrite(v, old, new) for v in value]
    if isinstance(value, dict):
        return {k:rewrite(v, old, new) for k,v in value.items()}
    return value


def merge_case(source, target, sid, model):
    for relative in (Path('predictions')/model/sid, Path('references')/sid):
        shutil.copytree(source/relative, target/relative)
        result = target/relative/'result.json'
        data = rewrite(json.loads(result.read_text()), source, target)
        result.write_text(json.dumps(data, indent=2))
    return json.loads((target/'predictions'/model/sid/'result.json').read_text())


def worker(task):
    manifest, config, destination = task
    run(manifest, config, destination)
    return destination


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--previous', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--config', required=True)
    p.add_argument('--workers', type=int, default=4)
    a = p.parse_args()
    previous, target = Path(a.previous).resolve(), Path(a.output).resolve()
    if target.exists():
        raise ValueError('Fresh output required')
    if not 1 <= a.workers <= 4:
        raise ValueError('Use at most four CPU workers')
    config = Path(a.config).resolve()
    provenance = json.loads((previous/'provenance.json').read_text())
    samples = provenance['samples']
    model = provenance['config']['models'][0]['id']
    target.mkdir(parents=True)
    provenance['execution'] = dict(inference_performed=False, workers=a.workers,
                                   completed_cases_reused_from=str(previous))
    (target/'provenance.json').write_text(json.dumps(provenance, indent=2))
    for filename in ('installed-decoder-snapshot.json',):
        if (previous/filename).exists():
            shutil.copy2(previous/filename, target/filename)
    shutil.copytree(previous/'current-decoder-verification', target/'current-decoder-verification')
    results, pending = {}, []
    manifests = target/'case-manifests'
    manifests.mkdir()
    for sample in samples:
        sid = sample['id']
        record = previous/'predictions'/model/sid/'result.json'
        if record.exists():
            results[sid] = merge_case(previous, target, sid, model)
        else:
            path = manifests/(sid+'.jsonl')
            path.write_text(json.dumps(sample)+'\n')
            pending.append((str(path), str(config), str(target/'cases'/sid)))
    print(f'Reused {len(results)} completed cases; {len(pending)} pending; workers={a.workers}', flush=True)
    with ProcessPoolExecutor(max_workers=a.workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        futures = {pool.submit(worker, task):Path(task[2]).name for task in pending}
        for future in as_completed(futures):
            source = Path(future.result())
            sid = futures[future]
            results[sid] = merge_case(source, target, sid, model)
            print(f'Completed {len(results)}/{len(samples)}', flush=True)
    ordered = [results[s['id']] for s in samples]
    (target/'results.json').write_text(json.dumps(ordered, indent=2))
    fields = ['id','model','dataset','score_id','texture','condition','scope','native_format',
              'inference_status','conversion_status','render_status','metric_status',
              'omr_ned','note_f1','measure_f1','pipeline_seconds']
    csv_write(target/'results.csv', ordered, fields)
    summary = []
    for condition in sorted({r['condition'] for r in ordered}):
        group = [r for r in ordered if r['condition']==condition]
        good = [r for r in group if r['metric_status']=='ok']
        summary.append(dict(model=model, condition=condition, n=len(group), evaluated_n=len(good),
            conversion_success_rate=sum(r['conversion_status']=='ok' for r in group)/len(group),
            mean_omr_ned_success_only=sum(r['omr_ned'] for r in good)/len(good) if good else None,
            mean_omr_ned_failure_as_1=sum(r['omr_ned'] if r['metric_status']=='ok' else 1 for r in group)/len(group)))
    (target/'summary.json').write_text(json.dumps(summary, indent=2))
    csv_write(target/'summary.csv', summary, list(summary[0]))
    build_report(target, samples, ordered)
    print(target, flush=True)


if __name__ == '__main__':
    main()
