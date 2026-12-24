"""修補模型生成的 kern，讓它能被解析——**只修結構，不碰音樂內容**。

為什麼需要這層：三個模型裡只有 SMT++ 是「生成文字形式的目標表示法」，
另外兩個結構上不可能出錯或本來就有修補層——

    Zeus    delinearizer 是程式建構 XML 樹，不是生成文字 → 不可能不合法
    LEGATO  `legato/utils/convert.py:cleanup_abc` 是它**官方管線的一部分**
            （補括號、補未完成的聲部、移除歌詞），我們照用
    SMT++   原本沒有 → 這個不對稱是我們造成的，不是模型差異

實測 118 頁的 SMT++ 預測（只依 Humdrum 規格判斷，不經 music21）：
602 個 spine 根因、145 個非法 token（佔 0.63%），但因為 kern 的解析是**全有全無**，
一頁 300 行有 2 行壞掉整頁就報廢——直接轉 MusicXML 只有 54/118 成功。

修補四種情況，全部計數以供誤差報告：

1. **spine 操作誤判**——若回退上一個改變 spine 數的操作正好能解釋這次不符，就把它中性化成 `*`
2. **少欄**（多半是漏打 tab）——向右補 null（資料行 `.`／interpretation `*`／小節線 `=`）
3. **多欄**——截掉多的。⚠️ **這會丟失內容**，是唯一有損的一項，但相對於整頁報廢是較小的代價
4. **非法資料 token**（如 `8.`、`16` 這種只有時值沒有音高的）——換成 null `.`
5. **孤立的 `*v`**——合併至少要相鄰兩個 spine，單獨一個不合法。GT 從未出現（0/118），
   模型的 44 個轉換失敗裡有 32 個是這個原因。中性化成 `*`。

⚠️ 不要用在 **GT** 上。GT 走 `tools/normalize_kern.py`——那支只補 SMB 標註的欄數缺陷，
遇到模型亂生的 spine 操作反而會放大問題（實測 54 → 37）。
"""
import re

from tools.normalize_kern import _spine_count_after

_PITCH = re.compile(r"[a-gA-Gr]")


def _fix_lone_merges(toks: list) -> int:
    """把孤立的 `*v` 換成 `*`，回傳修掉幾個。

    Humdrum 的合併要相鄰 k>=2 個 `*v` 才成立；單獨一個沒有合併對象，
    music21 會抱怨 `Could not determine spineType`。
    """
    fixed, i = 0, 0
    while i < len(toks):
        if toks[i] == "*v":
            k = 0
            while i + k < len(toks) and toks[i + k] == "*v":
                k += 1
            if k == 1:
                toks[i] = "*"
                fixed += 1
            i += k
        else:
            i += 1
    return fixed


def _null_for(line: str) -> str:
    if line.startswith("*"):
        return "*"
    if line.startswith("="):
        return "="
    return "."


def _neutralize(line: str, width: int) -> str:
    """把 spine 操作換成 `*`，其餘保留，並調整成 width 欄。"""
    toks = [("*" if t in ("*^", "*v", "*-", "*+") else t) for t in line.split("\t")]
    toks = (toks + ["*"] * width)[:width]
    return "\t".join(toks)


def repair_kern(kern: str) -> tuple:
    """回傳 (修補後的 kern, 統計)。輸入需已含 `**kern` 表頭。"""
    stats = dict(spine_ops_neutralized=0, lines_padded=0, lines_truncated=0,
                 tokens_nulled=0, cols_added=0, cols_removed=0, lone_merges_fixed=0)
    out, n = [], 0
    last_change_at, count_before_change = None, None

    for line in kern.split("\n"):
        if not line or line.startswith("!!"):
            out.append(line)
            continue
        toks = line.split("\t")
        if line.startswith("**"):
            n = len(toks)
            out.append(line)
            continue

        if len(toks) != n and n:
            # (1) 上一個 spine 操作是誤判？
            if count_before_change is not None and len(toks) == count_before_change:
                out[last_change_at] = _neutralize(out[last_change_at], count_before_change)
                stats["spine_ops_neutralized"] += 1
                n = count_before_change
                last_change_at, count_before_change = None, None
            elif len(toks) < n:                       # (2) 少欄 → 補 null
                stats["lines_padded"] += 1
                stats["cols_added"] += n - len(toks)
                toks = toks + [_null_for(line)] * (n - len(toks))
            else:                                     # (3) 多欄 → 截掉（有損）
                stats["lines_truncated"] += 1
                stats["cols_removed"] += len(toks) - n
                toks = toks[:n]

        # (4) 非法資料 token → null
        if n and not line.startswith("*") and not line.startswith("=") and not line.startswith("!"):
            for i, t in enumerate(toks):
                if t == "." or t.startswith("!"):
                    continue
                if not all(_PITCH.search(s) for s in t.split(" ") if s):
                    toks[i] = "."
                    stats["tokens_nulled"] += 1

        if line.startswith("*") and not line.startswith("**"):
            stats["lone_merges_fixed"] += _fix_lone_merges(toks)

        out.append("\t".join(toks))
        if n:
            new_n = _spine_count_after(toks, n)
            if new_n != n:
                last_change_at, count_before_change = len(out) - 1, n
            n = new_n

    return "\n".join(out), stats


def add_header(kern: str) -> str:
    """SMT++ 的輸出不含 `**kern` 表頭（`gt_of()` 與 tokenizer 都把它切掉了），補回來。

    欄數由第一行推得。結尾的 `*-` 終止符模型會自己吐，不要重複補。
    """
    n = len(kern.split("\n")[0].split("\t"))
    return "\t".join(["**kern"] * n) + "\n" + kern.rstrip("\n") + "\n"
