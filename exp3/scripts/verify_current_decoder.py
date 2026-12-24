"""Reconvert saved LMX with installed Decoder; verify the historical baseline.

Run in the Zeus environment. No model load, inference or score recomputation.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
from zeus.musicxml.lmx_to_musicxml import lmx_to_musicxml

p = argparse.ArgumentParser()
p.add_argument('--baseline', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
root = Path(a.output)
root.mkdir(exist_ok=False, parents=True)
rows = [r for r in json.loads((Path(a.baseline)/'results.json').read_text()) if r['model']=='zeus-lmx']
records = []
for r in rows:
    native = Path(r['native']).read_bytes()
    if hashlib.sha256(native).hexdigest() != r['native_sha256']:
        raise ValueError('Native changed')
    destination = root/r['id']
    destination.mkdir()
    log = io.StringIO()
    record = dict(id=r['id'], baseline_conversion=r['conversion_status'])
    try:
        xml = lmx_to_musicxml(native.decode('utf-8'), errout=log).encode('utf-8')
        (destination/'prediction.musicxml').write_bytes(xml)
        record['api_status'] = 'ok'
        if r['conversion_status']=='ok':
            record['identical_xml_bytes'] = xml == Path(r['converted']).read_bytes()
    except Exception as e:
        record.update(api_status='failed', error_type=type(e).__name__)
        (destination/'exception.log').write_text(str(e))
    (destination/'diagnostics.log').write_text(log.getvalue())
    record['status_matches_baseline'] = record['api_status']==r['conversion_status']
    records.append(record)
report = dict(inference_performed=False, n=len(records),
              statuses_matching=sum(r['status_matches_baseline'] for r in records),
              successful_xml_identical=sum(r.get('identical_xml_bytes', False) for r in records),
              baseline_conversion_success=sum(r['baseline_conversion']=='ok' for r in records),
              records=records)
(root/'verification.json').write_text(json.dumps(report, indent=2)+'\n')
print({k:v for k,v in report.items() if k!='records'})
