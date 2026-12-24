"""Audit Lieder test compositions against Zeus (OLiMPiC) and LEGATO (PDMX-Synth) training data.

Matching is by score identity, not content:
- OLiMPiC splits list every OpenScore Lieder song with its MuseScore id and
  IMSLP publication; a test composition overlaps Zeus when its song is in train.
- PDMX-Synth `filename` is the MuseScore id; a song overlaps LEGATO when its
  OpenScore MuseScore id is in the train split. Other users' uploads of the
  same song are not detected, so this is a lower bound on LEGATO overlap.
Songs are identified by IMSLP publication plus the movement titles of every
page's reference MusicXML, because one publication can hold several songs. When
a title does not match, all songs of that publication count (conservative).
"""
import argparse
import glob
import json
import re
import urllib.request
from pathlib import Path

SPLITS = 'https://raw.githubusercontent.com/ufal/olimpic-icdar24/{rev}/app/datasets/splits/data/{split}_scores.yaml'


def norm(text):
    return re.sub(r'[^a-z0-9]', '', text.lower().replace('’', "'"))


p = argparse.ArgumentParser()
p.add_argument('manifest', help='page-level Lieder manifest')
p.add_argument('--pdmx-synth', required=True, help='directory with PDMX-Synth parquet shards')
p.add_argument('--olimpic-revision', default='master')
p.add_argument('--output')
a = p.parse_args()
import yaml
import pyarrow.parquet as pq
songs = {}
for split in ('train', 'dev', 'test'):
    with urllib.request.urlopen(SPLITS.format(rev=a.olimpic_revision, split=split)) as response:
        for sid, v in yaml.safe_load(response.read()).items():
            songs[str(sid)] = dict(olimpic_split=split, name=v['name'], imslp=str(v.get('imslp', '')).lstrip('#'))
pdmx = {}
for shard in sorted(glob.glob(str(Path(a.pdmx_synth) / '*.parquet'))):
    split = Path(shard).name.split('-')[0]
    for name in pq.read_table(shard, columns=['filename']).column('filename').to_pylist():
        pdmx.setdefault(str(name), set()).add(split)
manifest = Path(a.manifest)
compositions = {}
for line in manifest.read_text(encoding='utf-8').splitlines():
    if line.strip():
        row = json.loads(line)
        entry = compositions.setdefault(row['composition_id'], dict(pages=set(), references=set()))
        entry['pages'].add(row['source_filename'])
        entry['references'].add(manifest.parent / row['reference'])
report = []
for cid, info in sorted(compositions.items()):
    imslp = re.match(r'IMSLP(\d+)', cid).group(1)
    titles = set()
    for reference in info['references']:
        titles.update(re.findall(r'<movement-title>([^<]*)<', reference.read_text(encoding='utf-8')))
    candidates = {sid: s for sid, s in songs.items() if s['imslp'] == imslp}
    matched = {sid: s for sid, s in candidates.items() if any(norm(s['name']) == norm(t) for t in titles)}
    match = 'title'
    if not matched:
        matched, match = candidates, ('single song' if len(candidates) == 1 else 'all songs of publication')
    entry = dict(composition_id=cid, pages=len(info['pages']), movement_titles=sorted(titles),
                 musescore_ids=sorted(matched), song_names=sorted(s['name'] for s in matched.values()), match=match)
    entry['zeus_olimpic_train'] = any(s['olimpic_split'] == 'train' for s in matched.values())
    entry['olimpic_splits'] = sorted({s['olimpic_split'] for s in matched.values()})
    entry['legato_pdmx_synth_train'] = any('train' in pdmx.get(sid, ()) for sid in matched)
    report.append(entry)
summary = dict(compositions=len(report),
               lieder_songs_in_olimpic=len(songs),
               lieder_songs_in_pdmx_synth_train=sum('train' in pdmx.get(sid, ()) for sid in songs),
               zeus_overlap=[e['composition_id'] for e in report if e['zeus_olimpic_train']],
               legato_overlap=[e['composition_id'] for e in report if e['legato_pdmx_synth_train']],
               conservative_matches=[e['composition_id'] for e in report if e['match'] != 'title'],
               note='Identity match only; LEGATO overlap is a lower bound (other uploads of the same song are not detected). SMT++ trains on GrandStaff/FP-GrandStaff solo piano (KernScores), not checked by identity.')
for e in report:
    print(f"{e['composition_id']:<55} pages={e['pages']:<3} zeus_train={e['zeus_olimpic_train']!s:<5} legato_train={e['legato_pdmx_synth_train']!s:<5} {e['match']}: titles={e['movement_titles']} songs={e['song_names']}")
print(json.dumps(summary, indent=2, ensure_ascii=False))
if a.output:
    Path(a.output).write_text(json.dumps(dict(summary=summary, compositions=report), indent=2, ensure_ascii=False), encoding='utf-8')
