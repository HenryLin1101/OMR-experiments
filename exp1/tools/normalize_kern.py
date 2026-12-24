"""補齊 SMB 的畸形 Humdrum 行。

Humdrum 規格要求每一行的 token 數等於當下的 spine 數。SMB 有極少數
interpretation 行少了欄位，例如 `chopin/mazurka07_3` 第 200 行是

    *Xped            ← 只有 1 欄，但當下有 2 個 spine
    *ped\t*          ← 同一頁第 197 行的正確寫法

`hum2abc` 會直接拒收（`new spine information is not the right size`），
music21 則悄悄吞掉。整個 118 頁測試集只有這 1 行，是孤立的標註缺陷。

修法是把 interpretation 行**向右補 `*`**（null interpretation）到正確欄數——
語意上正確：`*Xped` 作用於 spine 1，spine 2 無動作。

⚠️ 只補 interpretation 行（`*` 開頭）。資料行欄數不符是更嚴重的缺陷，
直接拋出而不是靜默補齊。
"""


def _spine_count_after(tokens: list, current: int) -> int:
    """套用一行的 spine 操作後的 spine 數。相鄰 k 個 `*v` 合併成 1。"""
    n, i = 0, 0
    while i < len(tokens):
        t = tokens[i]
        if t == "*v":
            k = 0
            while i + k < len(tokens) and tokens[i + k] == "*v":
                k += 1
            n += 1
            i += k
            continue
        n += 0 if t == "*-" else (2 if t in ("*^", "*+") else 1)
        i += 1
    return n


def normalize_kern(kern: str) -> tuple:
    """回傳 (修正後的 kern, [(行號, 原內容)])。"""
    out, fixes, n = [], [], 0
    for lineno, line in enumerate(kern.split("\n"), 1):
        if not line or line.startswith("!!"):
            out.append(line)
            continue
        toks = line.split("\t")
        if line.startswith("**"):
            n = len(toks)
            out.append(line)
            continue
        if n and len(toks) != n:
            if not line.startswith("*"):
                raise ValueError(f"第 {lineno} 行是資料行但欄數 {len(toks)} != spine 數 {n}：{line!r}")
            if len(toks) > n:
                raise ValueError(f"第 {lineno} 行欄數 {len(toks)} 多於 spine 數 {n}：{line!r}")
            fixes.append((lineno, line))
            toks = toks + ["*"] * (n - len(toks))
            line = "\t".join(toks)
        out.append(line)
        if n:
            n = _spine_count_after(toks, n)
    return "\n".join(out), fixes
