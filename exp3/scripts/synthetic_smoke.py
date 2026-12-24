"""Create a tiny original grandstaff input for adapter compatibility testing."""
import json
from pathlib import Path
import cairosvg
from music21 import stream, note, meter, clef, layout
from omrbench.core import render

root=Path(__file__).resolve().parents[1]
output=root/'data'/'synthetic-grandstaff-smoke'
if output.exists():
    raise ValueError('Destination exists')
output.mkdir(parents=True)
s=stream.Score()
parts=[]
for key,pitches in [('upper',['C5','D5','E5','F5']),('lower',['C3','G3','C3','G3'])]:
    p=stream.PartStaff(id=key)
    m=stream.Measure(number=1)
    m.append(clef.TrebleClef() if key=='upper' else clef.BassClef())
    m.append(meter.TimeSignature('4/4'))
    for pitch in pitches:
        m.append(note.Note(pitch,quarterLength=1))
    p.append(m);s.append(p);parts.append(p)
s.insert(0,layout.StaffGroup(parts,symbol='brace',barTogether=True))
xml=output/'gold.musicxml'
s.write('musicxml',fp=str(xml))
svg=render(xml,output/'render')[0]
cairosvg.svg2png(url=svg,write_to=str(output/'image.png'))
row={'id':'synthetic-grandstaff','score_id':'original-smoke-001','dataset':'original-synthetic-SMOKE-NOT-BENCHMARK','revision':'1','split':'test','texture':'piano','condition':'synthetic-smoke','scope':'system','image':'image.png','reference':'gold.musicxml','training_overlap':'original fixture'}
(output/'manifest.jsonl').write_text(json.dumps(row)+'\n')
print(output/'manifest.jsonl')
