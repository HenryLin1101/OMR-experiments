"""kern → 單一 part 的 MusicXML（olimpic TEDn 要求的結構）。

music21 的 humdrum parser 把大譜表轉成 **2 個 Part**，但 olimpic 的 GT 與
`app/evaluation/TEDn_lmx_xml.py` 的 `assert len(gold_parts) == 1` 都要求
**1 個 part + `<staff>1</staff>`/`<staff>2</staff>`**。

不手刻 `<backup>` 的時值記帳——改用 music21 自己的 PartStaff 合併邏輯
（`musicxml/partStaffExporter.py`），把 Part 轉成 PartStaff 再包進 StaffGroup，
匯出時就會併成單一 part。

    from tools.kern_to_musicxml import kern_to_xml
    root = kern_to_xml(smb_page_kern)      # <score-partwise>，1 個 part

⚠️ music21 的 humdrum parser 對 `*^`/`*v`（spine 分裂合併）會拋
`HumdrumException: Could not determine spineType`，實測 405 頁中有 6 頁失敗。
呼叫端要自己處理，這裡不吞例外。
"""
import xml.etree.ElementTree as ET

from music21 import converter, layout, stream
from music21.musicxml.m21ToXml import ScoreExporter


def _to_partstaff(part: stream.Part) -> stream.PartStaff:
    ps = stream.PartStaff()
    ps.mergeAttributes(part)
    for el in part:
        ps.insert(part.elementOffset(el), el)
    return ps


def merge_staves(score: stream.Score) -> stream.Score:
    """把多個 Part 併成一組 PartStaff，讓匯出器輸出單一 part。"""
    parts = list(score.parts)
    if len(parts) < 2:
        return score
    merged = stream.Score()
    staves = [_to_partstaff(p) for p in parts]
    for ps in staves:
        merged.insert(0, ps)
    merged.insert(0, layout.StaffGroup(staves, symbol="brace"))
    return merged


def kern_to_xml(kern: str) -> ET.Element:
    """SMB 的 kern（page 或 region 皆可）→ `<score-partwise>`，保證單一 part。"""
    score = merge_staves(converter.parse(kern, format="humdrum"))
    root = ScoreExporter(score).parse()
    parts = root.findall("part")
    if len(parts) != 1:
        raise ValueError(f"合併後仍有 {len(parts)} 個 part，TEDn 要求恰好 1 個")
    return root
