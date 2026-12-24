"""Phase 3：跨表示法的轉換管線。

四輪各用一種 representation，但每個模型只有一種原生輸出，所以要互轉。
每個轉換都回傳 `(結果, 中繼資料)`，中繼資料記錄**用了哪條路徑、修補了什麼**——
計畫書要求每條路徑一份誤差報告，這些欄位就是報告的原料。

🔴 **核心原則：先試原樣，失敗才修補。**

實測 SMT++ 的 118 頁預測轉 MusicXML：

| 策略 | 成功 |
|---|---|
| 完全不修補 | 54（46%）|
| 一律修補 | 85（72%），但**弄壞 9 個本來可用的頁面** |
| **先試原樣、失敗才修補** | **94（80%）** |

一律修補會弄壞本來可用的頁面，因為 music21 在某些地方比 Humdrum 規格寬容，
修補層會去「修」它本來能接受的東西。先試原樣保證單調改善。

⚠️ **修補只用在預測，不用在 GT。** GT 走 `normalize_kern`（只補 SMB 標註的欄數缺陷）。
實測修補層對 GT 是 no-op（0/118 被修改），但那是安全性驗證，不是使用方式。
"""
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # repo root（本檔在 exp1/tools/）
HUM2ABC = ROOT / "humextra/bin/hum2abc"          # humextra（舊版工具集）
MUSICXML2HUM = ROOT / "humlib/bin/musicxml2hum"  # humlib（同作者的現代版）


def kern_to_musicxml(kern, is_prediction=True):
    """kern → `<score-partwise>`（單一 part）。回傳 (root, meta)。

    `is_prediction=False` 時不做修補——GT 應該本來就合法，
    需要修補代表資料或前處理有問題，該讓它拋出來而不是靜默修掉。
    """
    from tools.kern_to_musicxml import kern_to_xml
    from tools.repair_kern import add_header, repair_kern

    text = kern if kern.lstrip().startswith("**") else add_header(kern)
    try:
        return kern_to_xml(text), {"path": "music21", "repaired": False}
    except Exception as first:
        if not is_prediction:
            raise
        fixed, stats = repair_kern(text)
        try:
            return kern_to_xml(fixed), {"path": "music21+repair", "repaired": True,
                                        "repair_stats": stats}
        except Exception as second:
            return None, {"path": "failed", "repaired": True, "repair_stats": stats,
                          "error_before": str(first)[:120], "error_after": str(second)[:120]}


def lmx_to_musicxml(lmx, olimpic=ROOT / "olimpic-icdar24"):
    """LMX → MusicXML，用 olimpic 自帶的 delinearizer。

    ⚠️ 一律走 stdin：`app/linearization/__main__.py` 的非 stdin 路徑是壞的
    （`os.path.splitext(filename) + ".musicxml"` —— splitext 回傳 tuple 不能加字串）。
    """
    p = subprocess.run([str(olimpic / ".venv/bin/python"), "-m", "app.linearization",
                        "delinearize", "-"],
                       input=lmx.encode(), capture_output=True, cwd=olimpic)
    if p.returncode != 0 or b"score-partwise" not in p.stdout:
        return None, {"path": "failed", "error": p.stderr.decode()[:120]}
    return ET.fromstring(p.stdout), {"path": "olimpic-delinearizer", "repaired": False}


def abc_to_musicxml(abc, legato=ROOT / "legato", venv="venv"):
    """ABC → MusicXML，用 LEGATO 官方管線的 `cleanup_abc` + 內建 `abc2xml.py`。

    `cleanup_abc` 是 LEGATO 自己論文管線的一部分（補括號、補未完成的聲部、
    移除歌詞與 strings 屬性），沿用它才對等——SMT++ 的對等物是 `repair_kern`。
    """
    import sys
    sys.path.insert(0, str(legato))
    from utils.convert import cleanup_abc

    clean = cleanup_abc(abc)
    if not clean:
        return None, {"path": "failed", "error": "cleanup_abc 回傳空字串"}
    p = subprocess.run([str(legato / venv / "bin/python"), "utils/abc2xml.py", "-"],
                       input=clean.encode(), capture_output=True, cwd=legato)
    if p.returncode != 0 or b"score-partwise" not in p.stdout:
        return None, {"path": "failed", "error": p.stderr.decode()[:120]}
    return ET.fromstring(p.stdout), {"path": "abc2xml", "repaired": clean != abc}


def kern_to_abc(kern):
    """kern → ABC，用 `hum2abc`（LEGATO 論文引用的工具，且它處理圓滑線）。

    ⚠️ **只能走檔案輸入**：同一份資料走 stdin 會拋
    `Error: accessing invalid array location 0 Maximum is -1`。
    """
    with tempfile.NamedTemporaryFile("w", suffix=".krn", delete=False) as f:
        f.write(kern if kern.endswith("\n") else kern + "\n")
        path = f.name
    p = subprocess.run([str(HUM2ABC), path], capture_output=True, text=True)
    if p.returncode != 0 or len(p.stdout) < 200:
        return None, {"path": "failed", "error": (p.stderr.split("\n")[0] or "空輸出")[:120]}
    return p.stdout, {"path": "hum2abc", "repaired": False}


def musicxml_to_kern(root):
    """MusicXML → kern，用 humlib 的 `musicxml2hum`。

    ⚠️ **不要用 humextra 的 `xml2hum`**——實測它連 olimpic 自己的正規 GT 檔都轉不了
    （`Error: accessing invalid array location`），是壞的。
    ⚠️ verovio 讀得進 MusicXML，但 `getHumdrumFile()` 會 **segfault**，也不能用。

    實測 118 頁：GT 117、Zeus 117、LEGATO 116。失敗多半是預測本身的時值不一致
    （`ERROR: Negative duration`），GT 不會有。
    """
    x = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as f:
        f.write(x)
        path = f.name
    p = subprocess.run([str(MUSICXML2HUM), path], capture_output=True, text=True)
    if p.returncode != 0 or "**kern" not in p.stdout:
        return None, {"path": "failed", "error": (p.stderr.split("\n")[0] or "無 **kern")[:120]}
    # 🐛 musicxml2hum 會把內部 slice 的除錯訊息混進 stdout（例如
    #    `(v0:) "(16ggLL" (v0:) "16ccc" ...`），要切到第一行 `**kern` 才是真正的輸出。
    # 🐛 musicxml2hum 把內部 slice 的除錯訊息寫進 stdout，而且**會與 `**kern` 表頭同一行**：
    #    `(v0:) "(16ggLL" (v0:) "16ccc" ... **kern\t**kern`
    #    所以不能只找「以 **kern 開頭的行」，要切到該行內 `**kern` 出現的位置。
    #    （21/118 頁是這種情形。）
    lines = p.stdout.split("\n")
    start = next((i for i, l in enumerate(lines) if "**kern" in l), None)
    if start is None:
        return None, {"path": "failed", "error": "輸出無 **kern"}
    lines = lines[start:]
    col = lines[0].index("**kern")
    lines[0] = lines[0][col:]
    return "\n".join(lines), {"path": "musicxml2hum", "repaired": start > 0 or col > 0,
                               "debug_stripped": {"lines": start, "chars": col}}


def lmx_to_kern(lmx):
    """LMX → kern（Round 2 的 Zeus）。經 MusicXML 兩手。"""
    root, m1 = lmx_to_musicxml(lmx)
    if root is None:
        return None, {"path": "failed@lmx→xml", **m1}
    return musicxml_to_kern(root)


def abc_to_kern(abc):
    """ABC → kern（Round 2 的 LEGATO）。經 MusicXML 兩手。"""
    root, m1 = abc_to_musicxml(abc)
    if root is None:
        return None, {"path": "failed@abc→xml", **m1}
    return musicxml_to_kern(root)


def lmx_to_abc(lmx):
    """LMX → ABC（Round 3 的 Zeus）。**三手**：LMX → MusicXML → kern → ABC。

    ⚠️ 這是所有路徑裡最長的一條，誤差累積最多，報告時要標明。
    沒有更短的路可走：music21 **只能讀 ABC 不能寫**
    （`SubConverterException: no output extensions are registered`），
    所以 ABC 的唯一產出工具是 `hum2abc`——這條路徑**無法做雙工具交叉比對**。
    """
    kern, m = lmx_to_kern(lmx)
    if kern is None:
        return None, {"path": "failed@→kern", **m}
    return kern_to_abc(kern)


def musicxml_to_abc(root):
    """MusicXML → ABC，用 Wim Vree 的 `xml2abc`（`pip install abc-xml-converter`）。

    這是 Round 3 唯一可行的路。兩條死路，不要再試：

    - **`hum2abc` 只對 GT 有效**（118/118），對模型預測**一頁都過不了**。
      原因不是結構而是**節奏**：`Error on line N: problem with rhythm in **kern spine 1,
      Line min duration is measured to be: -1/12`。預測的時值在小節內加不起來，
      music21 容忍、ABC 排版不行。這修不了——修節奏等於編造音樂。
    - **music21 只能讀 ABC 不能寫**（`SubConverterException: no output extensions`）。

    `xml2abc` 與 LEGATO 用的 `abc2xml` 是同一位作者的正反向工具，輸出格式一致
    （`X:` / `%%score` / `L:` / `M:` / `I:linebreak` / `K:`），與 LEGATO 的原生輸出可比。
    """
    from abc_xml_converter.xml2abc import convert_xml2abc

    x = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as f:
        f.write(x)
        path = f.name
    # 🐛 convert_xml2abc 內部用 OptionParser 解析 **sys.argv**，會把呼叫端的 CLI 參數
    #    吃掉（`error: no such option: --rounds`）。呼叫期間要把 argv 換掉。
    import sys as _sys
    saved = _sys.argv
    _sys.argv = [_sys.argv[0]]
    try:
        abc = convert_xml2abc(output_directory="", file_to_convert=path)
    except Exception as e:
        return None, {"path": "failed", "error": f"{type(e).__name__}: {e}"[:120]}
    finally:
        _sys.argv = saved
    if not abc or "X:" not in abc:
        return None, {"path": "failed", "error": "xml2abc 無有效輸出"}
    return abc, {"path": "xml2abc", "repaired": False}


def kern_to_abc_via_xml(kern, is_prediction=True):
    """kern → ABC（Round 3 的 GT 與 SMT++）。經 MusicXML 一手。"""
    root, m1 = kern_to_musicxml(kern, is_prediction=is_prediction)
    if root is None:
        return None, {"path": "failed@kern→xml", **m1}
    return musicxml_to_abc(root)


def lmx_to_abc_via_xml(lmx):
    """LMX → ABC（Round 3 的 Zeus）。經 MusicXML 一手，比舊的三手路徑短。"""
    root, m1 = lmx_to_musicxml(lmx)
    if root is None:
        return None, {"path": "failed@lmx→xml", **m1}
    return musicxml_to_abc(root)


def kern_to_abc_normalized(kern, is_prediction=True):
    """kern → ABC，中間經 MusicXML 正規化一次。

    直接餵 `hum2abc` 只對 GT 有效（118/118）。模型生成的 kern **一頁都過不了**——
    `hum2abc` 的 spine 模型比 music21 嚴格，而 `repair_kern` 修不到那個層級
    （修完仍報 `new spine information is not the right size`）。

    這條路繞經 MusicXML：`musicxml2hum` 產出的 kern 是**由程式建構的**，
    結構必然良構，正好餵得進嚴格的 `hum2abc`。

    代價是多兩手（kern → XML → kern → ABC），誤差累積更多，報告時要標明。
    """
    root, m1 = kern_to_musicxml(kern, is_prediction=is_prediction)
    if root is None:
        return None, {"path": "failed@kern→xml", **m1}
    clean, m2 = musicxml_to_kern(root)
    if clean is None:
        return None, {"path": "failed@xml→kern", **m2}
    abc, m3 = kern_to_abc(clean)
    if abc is None:
        return None, {"path": "failed@kern→abc", **m3}
    return abc, {"path": "kern→xml→kern→abc", "repaired": m1.get("repaired", False)}
