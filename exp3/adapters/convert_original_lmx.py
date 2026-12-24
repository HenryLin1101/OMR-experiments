"""Use the original OLiMPiC Delinearizer, without hand-written repairs."""
import argparse
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

p = argparse.ArgumentParser()
p.add_argument('--repo', required=True)
p.add_argument('input')
p.add_argument('output')
a = p.parse_args()
sys.path.insert(0, str(Path(a.repo).resolve()))
from app.linearization.Delinearizer import Delinearizer
from app.symbolic.part_to_score import part_to_score

decoder = Delinearizer(errout=sys.stderr)
decoder.process_text(Path(a.input).read_text(encoding='utf-8'))
tree = part_to_score(decoder.part_element)
Path(a.output).write_bytes(ET.tostring(tree.getroot(), encoding='utf-8', xml_declaration=True))
