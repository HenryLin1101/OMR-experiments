"""把圓滑線從 ABC 剪掉，讓 GT 與三個模型的預測對等。

**為什麼四輪一律不評估圓滑線**（這是橫跨所有輪次的限制，不是兩個各自的補丁）：

沒有任何一條端到端管線能把 `**kern` 的圓滑線帶到別的表示法。GT 側 `kern → MusicXML`
必定掉光——music21 的 humdrum parser 明寫 `pass  # slur start`，humextra 的 `hum2xml`
原始碼整份沒有 "slur" 這個字，verovio 讀得到但只出 MEI 而 music21 的 MEI importer 又丟掉。
既然基準是空的，就不該對任何模型計分。

實測 Round 3 的 118 頁：

    GT       0 個圓滑線
    SMT++    0
    Zeus     2559（111/117 頁）
    LEGATO   4710（118/118 頁）—— 而 Round 3 正是它的主場

不剪的話，Zeus 與 LEGATO 每一個**正確的**圓滑線都變成對空 GT 的多餘插入。
Round 1 已用 `patches/olimpic-local.patch` 的 `prune_slurs` 處理過同一件事。

⚠️ ABC 的括號有三種意義，剪的時候都要避開：

1. **`(3` 是三連音**（`(3abc` = 三連音），不是圓滑線 → 只剪後面不接數字的 `(`
2. **表頭行**（`X:` `M:` `K:` `V:` …）與 `%%` 指示行，其中 `%%score { ( 1 3 ) | 2 }`
   用括號做譜表分組 → 整行跳過
3. **引號內的文字標註**可能含括號（如 `"(cresc.)"`）→ 先遮蔽再處理

還有一個細節：`.(` 是虛線圓滑線。只拿掉 `(` 會留下 `.`，而單獨的 `.` 在 ABC 裡是
**斷奏**——等於把圓滑線變成另一個演奏記號。所以 `.(` 要整組拿掉。
"""
import re

_HEADER = re.compile(r"^[A-Za-z]:")
_QUOTED = re.compile(r'("[^"]*")')
_SLUR_OPEN = re.compile(r"\.?\((?!\d)")     # `.(` 或 `(`，但不含 `(3` 這種三連音


def _strip_line(line: str) -> tuple:
    parts = _QUOTED.split(line)
    n = 0
    for i, part in enumerate(parts):
        if part.startswith('"'):
            continue                        # 引號內的文字標註原封不動
        n += len(_SLUR_OPEN.findall(part)) + part.count(")")
        parts[i] = _SLUR_OPEN.sub("", part).replace(")", "")
    return "".join(parts), n


def strip_abc_slurs(abc: str) -> tuple:
    """回傳 (剪除後的 ABC, 剪掉幾個標記)。表頭與 `%%` 指示行不動。"""
    out, total = [], 0
    for line in abc.split("\n"):
        s = line.strip()
        if not s or s.startswith("%") or _HEADER.match(s):
            out.append(line)
            continue
        fixed, n = _strip_line(line)
        out.append(fixed)
        total += n
    return "\n".join(out), total


def count_abc_slurs(abc: str) -> int:
    """只計數不修改，供驗證用。"""
    return strip_abc_slurs(abc)[1]
