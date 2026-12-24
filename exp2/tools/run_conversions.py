"""Step 3（spec 的 Stage 1）：每個工具 × 對應的來源集，全部轉一次。

    kern     → kern-P、kern-M
    musicxml → musicxml-P、musicxml-M
    abc      → abc-M（ABC 只有單聲部，見 spec §2）
    lmx      → musicxml-P 裡的 .lmx（OLiMPiC 同一個 system 同時有 MusicXML 與 LMX）

失敗分成五種，都**自動記錄、不送人工**：
    crash    子程序結束碼不為 0
    timeout  超過時間上限
    empty    沒有輸出或輸出為空
    invalid  MusicXML 不是合法的 XML，或 kern 的表頭被破壞
    no_notes 有輸出但數不到任何音符——**靜默失敗**（實驗一的教訓：有輸出不代表有內容）

音符數用每種格式自己的簡單計數器算（count_notes），**不用受測的轉換工具去檢查輸出**，
否則等於讓受測者當裁判。這只是「有沒有內容」的檢查，不是評分。

用法（在 exp2/ 底下）：.venv/bin/python tools/run_conversions.py
產出：
    data/conversions/<集>/<工具>/<id>.<副檔名>   （gitignored）
    results/conversions.json                    （每筆的狀態、耗時、音符數；不含樂譜內容）
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import EXT, TOOLS, convert  # noqa: E402

SOURCES = EXP2 / "data/sources"
SETS_BY_FORMAT = {"kern": ["kern-P", "kern-M"], "musicxml": ["musicxml-P", "musicxml-M"],
                  "abc": ["abc-M"], "lmx": ["musicxml-P"]}
PIANO_ONLY = {"olimpic:linearize", "olimpic:delinearize"}   # LMX 與 Zeus 只做鋼琴譜（spec §2）


def count_notes(text, fmt):
    """數音符（不含休止符）。回傳 None 表示格式本身就不合法（MusicXML 解析失敗、kern 表頭被破壞）。"""
    if fmt == "musicxml":
        try:
            root = ET.fromstring(text.encode("utf8"))
        except ET.ParseError:
            return None
        return sum(1 for n in root.iter() if n.tag.split("}")[-1] == "note"
                   and not any(c.tag.split("}")[-1] == "rest" for c in n))
    if fmt == "kern":
        # Humdrum 的第一個非全域註解行必須是 ** 開頭的表頭；被雜訊破壞（例如 musicxml2hum
        # 把除錯訊息寫進 stdout、跟表頭擠在同一行）就是不合法的 kern
        first = next((l for l in text.split("\n") if l.strip() and not l.startswith("!!")), "")
        if not first.startswith("**"):
            return None
        n, kern_cols = 0, None
        for line in text.split("\n"):
            cols = line.split("\t")
            if line.startswith("**"):
                kern_cols = [i for i, c in enumerate(cols) if c == "**kern"]
            elif kern_cols and line and not line.startswith(("*", "=", "!")):
                for i in kern_cols:
                    if i < len(cols):
                        n += sum(1 for tok in cols[i].split(" ")
                                 if re.search(r"[a-gA-G]", tok) and "r" not in tok)
        return n
    if fmt == "abc":
        n = 0
        for line in text.split("\n"):
            s = line.strip()
            if not s or s.startswith("%") or re.match(r"^[A-Za-z]:", s):
                continue
            s = re.sub(r'"[^"]*"|![^!]*!|\[[A-Za-z]:[^\]]*\]|%.*$', "", s)   # 和弦記號、裝飾、行內欄位、註解
            n += len(re.findall(r"[A-Ga-g]", s))
        return n
    if fmt == "lmx":
        return len(re.findall(r"(?<!\S)[A-G][#b]*-?\d(?!\S)", text))
    raise ValueError(fmt)


def source_text(set_name, sid, fmt):
    return (SOURCES / set_name / f"{sid}.{EXT[fmt]}").read_text(encoding="utf8")


def main():
    ids = json.load(open(EXP2 / "results/source_ids.json", encoding="utf8"))["ids"]
    report = {"note": "每筆的狀態與音符數；音符數由 count_notes 計算，只用來判斷有沒有內容", "runs": {}}
    for name, tool in TOOLS.items():
        for set_name in SETS_BY_FORMAT[tool.src]:
            if name in PIANO_ONLY and not set_name.endswith("-P"):
                continue
            out_dir = EXP2 / "data/conversions" / set_name / name
            out_dir.mkdir(parents=True, exist_ok=True)
            rows = {}
            for sid in ids[set_name]:
                src = source_text(set_name, sid, tool.src)
                out, meta = convert(name, src)
                row = {"status": meta["status"], "seconds": meta["seconds"],
                       "gt_notes": count_notes(src, tool.src)}
                if out is not None:
                    (out_dir / f"{sid}.{EXT[tool.dst]}").write_text(out, encoding="utf8")
                    notes = count_notes(out, tool.dst)
                    row["out_notes"] = notes
                    if notes is None:
                        row["status"] = "invalid"
                    elif notes == 0:
                        row["status"] = "no_notes"
                else:
                    row["stderr_tail"] = (meta["steps"][-1]["stderr"][-200:]
                                          if meta["steps"] else "")
                rows[sid] = row
            report["runs"][f"{set_name}/{name}"] = {
                "tool": name, "direction": f"{tool.src} → {tool.dst}", "engine": tool.engine,
                "set": set_name, "status": dict(Counter(r["status"] for r in rows.values())),
                "items": rows}
            c = Counter(r["status"] for r in rows.values())
            print(f"{set_name:11s} {name:24s} {tool.src:>8s} → {tool.dst:8s} "
                  + "  ".join(f"{k}:{v}" for k, v in sorted(c.items())), flush=True)
    json.dump(report, open(EXP2 / "results/conversions.json", "w", encoding="utf8"),
              ensure_ascii=False, indent=1)
    print("→ data/conversions/、results/conversions.json")


if __name__ == "__main__":
    main()
