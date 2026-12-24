"""把 ABC 過一次 `abc2xml → xml2abc`，讓四邊使用同一套 ABC 慣例。

**為什麼一定要做：** ABC 沒有唯一的正規形式，同一段音樂可以有多種合法寫法。
`L:`（單位音長）是最大的差異來源——它定義基準長度，音符後面的數字是相對倍數：

    GT      f2c2f2     （L:1/16，四分音符寫成 f2）
    LEGATO  fcf        （L:1/8，四分音符寫成 f）

音高完全相同，但字元編輯距離看到的是「6 個字要改成 3 個」。實測 40 頁：
**LEGATO 永遠用 `L:1/8`**（PDMX-Synth 訓練資料的慣例），而 `xml2abc` 會依每首曲子
的音符內容自動挑，所以 GT 三種都有。

不正規化的話，Round 3 量到的是**誰的轉換管線跟 GT 比較像**，不是辨識能力：
第一次計分時 SMT++ 拿到最好的 CER（59.5%），純粹因為它和 GT 都走 `xml2abc`，
連 `T:Music21 Fragment` 這個標題都一字不差；而 LEGATO 在自己零轉換的主場拿 77%。

**代價：LEGATO 失去「零轉換」的主場地位。** 這要在論文揭露——
原生輸出格式的優勢會被評估管線的正規化需求抵銷。

驗證（LEGATO 的 118 頁）：`abc2xml` 可解析 117/118；完整來回音高記號保留率
median **100%**；`L:` 從全部 `1/8` 變成與 GT 相同的混合分佈。

🔴 **但正規化會掩蓋 repetition collapse，這點必須在論文揭露。**
實測崩壞樣本的 CER 從 **253.6% 掉到 93.5%**（正常樣本只從 79.8 → 72.6）。
原因是編輯距離的懲罰主要來自多出來的垃圾（insertion），正規化把垃圾丟掉後
變成「內容缺很多」（deletion），而缺漏的上限是 100%——分數被壓回天花板以下。
所以 Round 3 要**分開報告 `ok` 與 `truncated` 兩組**，否則讀者會低估這個失敗模式。
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # repo root（本檔在 exp1/tools/）
LEGATO = ROOT / "legato"


def canonicalize_abc(abc: str, use_cleanup: bool = True):
    """ABC → abc2xml → xml2abc → ABC。回傳 (正規化後的 ABC, meta)。

    `use_cleanup` 會先跑 LEGATO 官方管線的 `cleanup_abc`（補括號、補未完成的聲部、
    移除歌詞）。對 GT 與其他模型也一併套用才對等——實測它對已經合規的 ABC 是無害的。
    """
    src = abc
    if use_cleanup:
        sys.path.insert(0, str(LEGATO))
        from utils.convert import cleanup_abc
        src = cleanup_abc(abc) or abc

    r = subprocess.run([str(LEGATO / "venv/bin/python"), "utils/abc2xml.py", "-"],
                       input=src.encode(), capture_output=True, cwd=LEGATO)
    if r.returncode != 0 or b"score-partwise" not in r.stdout:
        return None, {"path": "failed@abc2xml",
                      "error": (r.stderr.decode().strip().split("\n")[-1] or "無 score-partwise")[:100]}

    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as f:
        f.write(r.stdout.decode())
        path = f.name

    from abc_xml_converter.xml2abc import convert_xml2abc
    # 🐛 convert_xml2abc 內部用 OptionParser 解析 sys.argv，會吃掉呼叫端的 CLI 參數
    saved = sys.argv
    sys.argv = [sys.argv[0]]
    try:
        out = convert_xml2abc(output_directory="", file_to_convert=path)
    except Exception as e:
        return None, {"path": "failed@xml2abc", "error": f"{type(e).__name__}: {e}"[:100]}
    finally:
        sys.argv = saved

    if not out or "X:" not in out:
        return None, {"path": "failed@xml2abc", "error": "無有效輸出"}
    return out, {"path": "abc2xml→xml2abc"}
