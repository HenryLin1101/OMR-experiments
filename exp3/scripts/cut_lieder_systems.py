"""Cut Lieder piano pages into system samples with matching MusicXML excerpts.

Systems come from the reference's own layout breaks (<print new-system/new-page>),
which OpenScore keeps from the source edition. Each image's piano staves are
found from staff-line ink; a page is cut only when its detected system count
equals the reference's, otherwise it is skipped and logged, never guessed.
Image crops go in the manifest bbox so every model sees the same region.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from omrbench.core import read_manifest


def long_runs(gray, run):
    """Per-row count of ink pixels inside horizontal runs of at least `run` pixels."""
    dark = (gray < 200).astype(np.int32)
    total = np.pad(np.cumsum(dark, axis=1), ((0, 0), (1, 0)))
    return ((total[:, run:] - total[:, :-run]) == run).sum(axis=1)


def staff_lines(gray, relative=0.3):
    """Staff-line rows after a small deskew search; returns (centres, angle)."""
    run = max(20, gray.shape[1] // 40)
    image = Image.fromarray(gray)
    best = None
    for angle in np.arange(-1.5, 1.51, 0.1):
        profile = long_runs(np.asarray(image.rotate(angle, fillcolor=255)), run)
        score = float((profile.astype(np.float64) ** 2).sum())
        if best is None or score > best[0]:
            best = (score, round(float(angle), 2), profile)
    _, angle, profile = best
    rows = profile >= relative * profile.max()
    lines, start = [], None
    for y, on in enumerate(np.append(rows, False)):
        if on and start is None:
            start = y
        elif not on and start is not None:
            lines.append((start + y - 1) / 2)
            start = None
    return lines, angle


def staves(lines):
    found, i = [], 0
    while i + 4 < len(lines):
        group = lines[i:i + 5]
        gaps = np.diff(group)
        if gaps.max() <= 1.5 * gaps.min() + 2:
            found.append((group[0], group[-1]))
            i += 5
        else:
            i += 1
    return found


def systems(gray, staves_per_system=2):
    lines, angle = staff_lines(gray)
    found = staves(lines)
    if not found or len(found) % staves_per_system:
        return None, found, angle
    groups = [(found[i][0], found[i + staves_per_system - 1][1]) for i in range(0, len(found), staves_per_system)]
    height, out = gray.shape[0], []
    for k, (top, bottom) in enumerate(groups):
        space = (found[0][1] - found[0][0]) / 4
        upper = (groups[k - 1][1] + top) / 2 if k else max(0, top - 8 * space)
        lower = (bottom + groups[k + 1][0]) / 2 if k + 1 < len(groups) else min(height, bottom + 8 * space)
        out.append((int(upper), int(lower)))
    return out, found, angle


def layout_breaks(reference):
    from xml.etree import ElementTree
    part = ElementTree.parse(reference).getroot().find('part')
    starts = [0]
    for i, measure in enumerate(part.findall('measure')):
        mark = measure.find('print')
        if i and mark is not None and 'yes' in (mark.get('new-system'), mark.get('new-page')):
            starts.append(i)
    return starts, len(part.findall('measure'))


def excerpt(reference, first, last, target):
    """Write measures first..last (indices, inclusive); verify the bar count."""
    import music21
    score = music21.converter.parse(reference)
    # indicesNotNumbers makes the end bound exclusive.
    piece = score.measures(first, last + 1, indicesNotNumbers=True)
    expected = last - first + 1
    # makeNotation can fail on, or re-bar, an already notated excerpt (makeTies
    # KeyError, an extra measure); then export it as is. Bar count is verified.
    for method, options in (('music21 default export', {}), ('music21 export, makeNotation=False', {'makeNotation': False})):
        try:
            piece.write('musicxml', fp=str(target), **options)
        except Exception as error:
            problem = f'{method}: {error}'
            continue
        written = music21.converter.parse(str(target))
        counts = {len(part.getElementsByClass('Measure')) for part in written.parts}
        if counts == {expected}:
            return method
        problem = f'{method}: excerpt has {sorted(counts)} measures, expected {expected}'
    if target.exists():
        target.unlink()
    raise ValueError(problem)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--pages', required=True, help='page-level manifest to cut')
    p.add_argument('--output', required=True)
    p.add_argument('--dry-run', action='store_true')
    a = p.parse_args()
    output = Path(a.output).resolve()
    if not a.dry_run:
        if output.exists():
            raise ValueError('Destination exists')
        output.mkdir(parents=True)
    rows, skipped, methods = [], [], {}
    for page in read_manifest(Path(a.pages)):
        starts, total = layout_breaks(page['reference'])
        with Image.open(page['image']) as img:
            gray = np.asarray(img.convert('L'))
            width = img.width
        cuts, found, angle = systems(gray)
        n = len(cuts) if cuts else 0
        print(f"{page['id']:<40} staves={len(found):<3} systems={n:<2} expected={len(starts)} skew={angle}")
        if n != len(starts):
            skipped.append(dict(id=page['id'], staves=len(found), detected=n, expected=len(starts), skew=angle))
            continue
        if a.dry_run:
            continue
        bounds = starts + [total]
        page_rows = []
        try:
            for k, (top, bottom) in enumerate(cuts):
                sid = f"{page['id']}-s{k + 1}"
                reference = output / f"{page['id'].rsplit('-', 2 if page['id'].endswith('source-pdf') else 1)[0]}-s{k + 1}.musicxml"
                if reference.name not in methods:
                    methods[reference.name] = excerpt(page['reference'], bounds[k], bounds[k + 1] - 1, reference)
                page_rows.append({**{key: v for key, v in page.items() if not key.endswith('_sha256') and key not in ('image', 'reference')},
                         'id': sid, 'scope': 'system', 'image': page['image'], 'reference': reference.name,
                         'bbox': [0, top, width, bottom], 'page_id': page['id'],
                         'measure_indices': [bounds[k], bounds[k + 1] - 1], 'deskew_angle_detected': angle,
                         'excerpt_method': methods[reference.name],
                         'cut_policy': 'staff-line detection; reference layout breaks; count must match'})
        except Exception as error:
            print(f"  excerpt failed, page skipped: {error}")
            skipped.append(dict(id=page['id'], detected=n, expected=len(starts), skew=angle, excerpt_error=str(error)[:200]))
            continue
        rows.extend(page_rows)
    if not a.dry_run:
        for row in rows:
            row['image'] = str(Path(row['image']).resolve())
        (output / 'manifest.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
        (output / 'skipped.json').write_text(json.dumps(skipped, indent=2), encoding='utf-8')
        read_manifest(output / 'manifest.jsonl')
    print(f'{len(rows)} systems; {len(skipped)} pages skipped')
