import argparse
from pathlib import Path
from zeus.musicxml.lmx_to_musicxml import lmx_to_musicxml
parser = argparse.ArgumentParser()
parser.add_argument("input")
parser.add_argument("output")
args = parser.parse_args()
Path(args.output).write_text(lmx_to_musicxml(Path(args.input).read_text()), encoding="utf-8")
