"""Restore the fixed exclusive-interpretation header omitted during SMT training.
The official data.py uses parse_kern(...)[4:] for grandstaff targets, and the
checkpoint vocabulary has no **kern token. Preserve the predicted body verbatim;
only prepend the explicitly configured two-spine header. No error repairs.
"""
import argparse
from pathlib import Path
import converter21
import music21
from omrbench.kern import describe
p=argparse.ArgumentParser()
p.add_argument('--spines',type=int,required=True)
p.add_argument('input')
p.add_argument('output')
a=p.parse_args()
body=Path(a.input).read_text()
# Per-output name: prediction and gold roundtrip share a directory.
restored=Path(a.output).with_suffix('.restored.krn')
if not body.lstrip().startswith('**'):
    body='\t'.join(['**kern']*a.spines)+'\n'+body
restored.write_text(body,encoding='utf-8')
converter21.register()
try:
    score=music21.converter.parse(str(restored),format='humdrum',forceSource=True,acceptSyntaxErrors=False)
    if not score.recurse().notesAndRests:
        raise ValueError('No notes/rests after fixed-header restoration')
    score.write('musicxml',fp=a.output)
except Exception as error:
    # Diagnosis only: the outcome is unchanged, the log names the first structural error.
    raise RuntimeError(f'{error}; kern structure: {describe(body,a.spines)}') from error
