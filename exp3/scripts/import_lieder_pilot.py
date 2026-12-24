"""Paired Lieder pages: one page per composition with source-aware selection (pilot),
or every page of the evaluation resource with --all-pages."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from datasets import load_dataset
from omrbench.core import read_manifest

p = argparse.ArgumentParser()
p.add_argument('--output', required=True)
p.add_argument('--limit', type=int, default=10)
p.add_argument('--all-pages', action='store_true', help='every page, dataset order; ignores --limit')
a = p.parse_args()
revision = '23aeec1819f459e22fc27e1950b19a8e5187fc33'
dataset = 'guangyangmusic/OpenScore-Lieder'
ds = load_dataset(dataset, revision=revision, split='train')
output = Path(a.output).resolve()
if output.exists():
    raise ValueError('Destination exists')
if a.limit < 1:
    raise ValueError('Limit must be positive')
candidates = []
works = set()
for i, filename in enumerate(ds['filename']):
    base = filename.rsplit(' ', 1)[0]
    composition = re.sub(r'-p\d+(?:_p\d+|-p\d+)?', '', base)
    source = re.match(r'IMSLP\d+', filename).group()
    if a.all_pages or composition not in works:
        candidates.append((i, filename, composition, source))
        works.add(composition)
# First cover each source publication; then fill with other compositions.
selected, deferred, sources = [], [], set()
for candidate in candidates:
    if candidate[3] in sources:
        deferred.append(candidate)
    else:
        selected.append(candidate)
        sources.add(candidate[3])
selected = candidates if a.all_pages else (selected + deferred)[:a.limit]
output.mkdir(parents=True)
rows = []
for i, filename, composition, source in selected:
    item = ds[i]
    stem = hashlib.sha256(filename.encode()).hexdigest()[:16]
    reference = output / f'{stem}.musicxml'
    reference.write_text(item['musicxml'], encoding='utf-8')
    for column, condition in [('image_imslp', 'source-pdf'), ('image_mscore', 'typeset')]:
        image = output / f'{stem}-{condition}.png'
        item[column].save(image)
        rows.append(dict(id=f'lieder-{stem}-{condition}', score_id=source,
                         composition_id=composition, dataset=dataset,
                         revision=revision, split='evaluation', source_split='train',
                         texture='piano', condition=condition, scope='page',
                         image=image.name, reference=reference.name,
                         source_filename=filename, source_column=column,
                         license='CC-BY-4.0', training_overlap='per-model audit required',
                         source_note='HF train is the packaging split for the public evaluation resource; source-pdf is not verified camera capture'))
manifest = output / 'manifest.jsonl'
manifest.write_text(''.join(json.dumps(r) + '\n' for r in rows))
read_manifest(manifest)
(output / 'selection.json').write_text(json.dumps(dict(
    dataset=dataset, revision=revision, source_split='train',
    policy='All pages; dataset order' if a.all_pages else 'First page per composition; cover distinct IMSLP publications before extra compositions; dataset order',
    available_compositions=len({c[2] for c in candidates}), selected_compositions=len({c[2] for c in selected}), pages=len(selected),
    source_publications=len({c[3] for c in selected}), images=len(rows),
    filenames=[c[1] for c in selected]), indent=2))
print(f'{manifest}: {len(selected)} pages, {len(rows)} paired images')
