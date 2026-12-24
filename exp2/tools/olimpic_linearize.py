"""MusicXML → LMX，用 olimpic 官方的 Linearizer（由 converters.py 以 olimpic 的 venv 呼叫）。

為什麼不直接用官方 CLI（`python -m app.linearization linearize`）：
它不論走 stdin 或檔案都只讀**第一行**（`sys.stdin.readline()`／`f.readline()`），
任何多行的 MusicXML（包括 OLiMPiC 自己的 GT）都會解析失敗。這是 CLI 前端的缺陷，記為發現。
olimpic 產生資料集時（`app/datasets/prepare_corpus_lmx_and_musicxml.py`）是直接呼叫
`Linearizer().process_part(part)`，這裡照做；取聲部的方式與 CLI 相同（先找鋼琴聲部，找不到用第一個）。

用法：<olimpic venv python> -I tools/olimpic_linearize.py <輸入.musicxml>  （LMX 印到 stdout）
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "olimpic-icdar24"))
from app.linearization.Linearizer import Linearizer  # noqa: E402
from app.symbolic.MxlFile import MxlFile  # noqa: E402

mxl = MxlFile(ET.parse(sys.argv[1]))
try:
    part = mxl.get_piano_part()
except Exception:
    part = mxl.tree.find("part")
if part is None:
    sys.exit("No <part> element found.")
linearizer = Linearizer(errout=sys.stderr)
linearizer.process_part(part)
print(" ".join(linearizer.output_tokens))
