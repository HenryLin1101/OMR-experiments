"""Strict Humdrum **kern structure check, used for read-only failure diagnosis.

Reports the first structural error; never repairs. Headerless SMT output gets
the same fixed **kern header as convert_smt_kern.py.
"""
import re

NOTE = re.compile(r'^[\[(&{]*(?:\d+%?\d*\.*q*|q+)[a-gA-G]+[-#n]*.*$|^[\[(&{]*\d+%?\d*\.*r+.*$')


def check(text, spines=2):
    lines = text.rstrip('\n').split('\n')
    if not text.lstrip().startswith('**'):
        lines = ['\t'.join(['**kern'] * spines)] + lines
    active, found = None, {}
    def flag(kind, no, line):
        found.setdefault(kind, dict(line=no, text=line[:80]))
    notes = rests = 0
    for no, line in enumerate(lines, 1):
        if line.startswith('!!'):
            continue
        if not line.strip():
            flag('blank_line', no, line)
            continue
        fields = line.split('\t')
        if active is None:
            active = len(fields)
            continue
        if len(fields) != active:
            flag('field_count_mismatch', no, f'expected {active}, found {len(fields)}: {line}')
            return found, dict(lines=len(lines), notes=notes, rests=rests, terminated=False)
        if '' in fields:
            flag('empty_field', no, line)
        stars = [f.startswith('*') for f in fields]
        if any(stars) and not all(stars):
            flag('mixed_interpretation_line', no, line)
            continue
        if all(stars):
            ts = {f for f in fields if re.fullmatch(r'\*M\d+/\d+', f)}
            if len(ts) > 1:
                flag('meter_mismatch', no, line)
            nxt, i = 0, 0
            while i < len(fields):
                f = fields[i]
                if f == '*v':
                    j = i
                    while j < len(fields) and fields[j] == '*v':
                        j += 1
                    if j - i == 1:
                        flag('lone_merge', no, line)
                    nxt, i = nxt + 1, j
                    continue
                nxt += {'*^': 2, '*-': 0}.get(f, 1)
                i += 1
            active = nxt
            if active == 0:
                return found, dict(lines=len(lines), notes=notes, rests=rests, terminated=True)
            continue
        if fields[0].startswith('='):
            if not all(f.startswith('=') for f in fields):
                flag('mixed_barline', no, line)
            continue
        if fields[0].startswith('!'):
            continue
        for f in fields:
            if f in ('.', ''):
                continue
            for tok in f.split(' '):
                if not NOTE.match(tok):
                    flag('invalid_token', no, tok)
                elif 'r' in re.sub(r'[^a-gA-Gr]', '', tok)[:1]:
                    rests += 1
                else:
                    notes += 1
    return found, dict(lines=len(lines), notes=notes, rests=rests, terminated=False)


ORDER = ['field_count_mismatch', 'empty_field', 'mixed_interpretation_line', 'lone_merge', 'mixed_barline', 'invalid_token', 'blank_line']


def primary(found, stats, meta):
    for kind in ORDER:
        if kind in found:
            return kind
    if not stats['terminated']:
        return 'truncated_at_cap' if meta.get('hit_length_cap') else 'unterminated'
    if 'meter_mismatch' in found:
        return 'meter_mismatch_only'
    if stats['notes'] == 0:
        return 'rests_only'
    return 'structurally_valid'


def describe(text, spines=2, meta=None):
    found, stats = check(text, spines)
    cause = primary(found, stats, meta or {})
    detail = found.get(cause)
    return cause + (f" at line {detail['line']}: {detail['text']}" if detail else "")
