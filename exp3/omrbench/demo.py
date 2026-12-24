"""Synthetic fixtures demonstrate the harness, never model accuracy."""
import json
import sys
from pathlib import Path


def create_demo(output):
    from music21 import stream, note, meter
    from .core import render, run, write_json
    output = Path(output).resolve()
    fixtures = output.parent / (output.name + "-fixtures")
    fixtures.mkdir(parents=True, exist_ok=True)
    score = stream.Score()
    part = stream.Part()
    measure = stream.Measure(number=1)
    measure.append(meter.TimeSignature("4/4"))
    for pitch in ("C4","D4","E4","F4"):
        measure.append(note.Note(pitch, quarterLength=1))
    part.append(measure)
    score.append(part)
    gold = fixtures / "gold.musicxml"
    score.write("musicxml", fp=str(gold))
    origin = render(gold, fixtures / "input")[0]
    wrong = score.transpose(2)
    wrong.write("musicxml", fp=str(fixtures/"wrong.musicxml"))
    (fixtures/"invalid.musicxml").write_text("<broken>")
    rows = [{"id":"demo-melody","score_id":"demo-composition","dataset":"synthetic-demo-NOT-A-MODEL","revision":"1","split":"test","texture":"monophonic","condition":"synthetic","scope":"system","image":origin,"reference":str(gold)}]
    manifest = fixtures / "manifest.jsonl"
    manifest.write_text("".join(json.dumps(r)+"\n" for r in rows))
    models=[]
    for name,file in [("fixture-perfect","gold.musicxml"),("fixture-wrong","wrong.musicxml"),("fixture-invalid","invalid.musicxml")]:
        models.append({"id":name,"format":"musicxml","scopes":["system"],"command":[sys.executable,"-c","import shutil,sys; shutil.copyfile(sys.argv[1],sys.argv[2])",str(fixtures/file),"{output}"]})
    config = fixtures / "config.json"
    write_json(config,{"split":"test","models":models})
    return run(manifest,config,output)
