"""Use LEGATO's bundled abc2xml rather than the limited music21 ABC importer."""
import argparse
import subprocess
import sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--repo",required=True)
p.add_argument("input")
p.add_argument("output")
a=p.parse_args()
script=Path(a.repo).resolve()/"utils"/"abc2xml.py"
result=subprocess.run([sys.executable,str(script),str(Path(a.input).resolve())],capture_output=True,text=True,check=True)
if not result.stdout.lstrip().startswith("<?xml") and "<score-partwise" not in result.stdout:
    raise ValueError("abc2xml did not return MusicXML on stdout")
Path(a.output).write_text(result.stdout,encoding="utf-8")
