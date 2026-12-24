"""Round 3 計分：ABC + CER/SER/LER。

前提是四邊都已經過 `tools/canonical_abc.py` 正規化到同一套 ABC 慣例，
否則量到的是方言差異而非辨識能力（見該模組的 docstring）。

**計分政策**

1. **micro-average**（總編輯距離 ÷ 總 GT 長度），與 SMT 和 LEGATO 的原始實作一致。
2. **轉換失敗的頁面不排除，算成「GT 全部漏掉」**（num = den = 該頁 GT 長度）。
   四輪必須用同一批樣本，否則排名不可比——SMT++ 只有 49/118 頁轉得出 ABC，
   若排除另外 69 頁，它等於只考較短較簡單的題目。
3. 同時輸出附錄 A（僅三模型都成功的頁面），
   讓讀者區分「不會認譜」與「認得出但寫不出合法格式」。
4. **分開報告 `ok` 與 `truncated`**——正規化會丟棄 repetition collapse 產生的垃圾，
   使崩壞樣本的 CER 從 253.6% 掉到 93.5%，**低估**了這個失敗模式。

CER/SER/LER 三者的差別只在「符號」怎麼切，這本身就是實驗一的論點之一：
字元 / 空白分隔的 token / 換行分隔的行。
"""
import argparse, json, sys
from pathlib import Path

import re

import Levenshtein

MIN_TOKENS = 10        # 少於這個量視同空檔——見 has_content()

_HEADER = re.compile(r"^\s*[A-Za-z]:")
_QUOTED = re.compile(r'"[^"]*"')


def has_content(abc: str) -> bool:
    """檔案存在不代表有內容。

    Round 2 的教訓：`musicdiff` 內部的 converter21 對讀不懂的 kern **靜默回傳空樂譜**，
    而 musicdiff 照常給分（85% 左右，看起來很合理），把解析失敗偽裝成辨識錯誤。
    Round 3 的 `abc2xml` 目前是明確報錯而非回空，但同樣的防呆該有，
    以免日後換工具時重蹈覆轍。
    """
    body = "\n".join(l for l in abc.split("\n")
                     if l.strip() and not l.startswith("%") and not _HEADER.match(l))
    return len(re.findall(r"[A-Ga-gz]", _QUOTED.sub("", body))) >= MIN_TOKENS


SPLIT = {"cer": list, "ser": str.split, "ler": lambda t: t.split("\n")}


def score_one(pred: str, gold: str) -> dict:
    """每個指標回傳 {num: 編輯距離, den: GT 長度}，由呼叫端做 micro 加總。"""
    out = {}
    for k, cut in SPLIT.items():
        p, g = cut(pred), cut(gold)
        out[k] = {"num": Levenshtein.distance(p, g), "den": len(g)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/phase3/round3_canonical")
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--legato-pred", default="data/phase2/legato.json")
    ap.add_argument("--out", default="results/round3_scores.json")
    args = ap.parse_args()

    root = Path(args.dir)
    ids = [s["id"] for s in json.load(open(args.test_set, encoding="utf8"))["samples"]]
    status = {r["id"]: r["status"]
              for r in json.load(open(args.legato_pred, encoding="utf8"))["predictions"]}

    gold = {i: (root / "gt" / f"{i}.abc").read_text(encoding="utf8")
            for i in ids if (root / "gt" / f"{i}.abc").exists()}
    models = ["smt", "zeus", "legato"]
    per_page = {m: {} for m in models}
    for m in models:
        for i in gold:
            f = root / m / f"{i}.abc"
            if not f.exists():
                per_page[m][i] = None
                continue
            text = f.read_text(encoding="utf8")
            per_page[m][i] = score_one(text, gold[i]) if has_content(text) else None

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from rank_analysis import micro

    metrics = {k: {"gold_size": {i: len(SPLIT[k](gold[i])) for i in gold},
                   "per_page": {m: {i: (v[k] if v else None) for i, v in per_page[m].items()}
                                for m in models}}
               for k in SPLIT}

    allids = list(gold)
    convertible = [i for i in allids if all(per_page[m].get(i) for m in models)]
    ok_ids = [i for i in allids if status.get(i) == "ok"]
    tr_ids = [i for i in allids if status.get(i) == "truncated"]

    views = {}
    for name, pages in (("main（全部 118 頁）", allids),
                        ("附錄A（僅三模型都可轉換）", convertible),
                        ("附錄B_LEGATO_ok", ok_ids),
                        ("附錄B_LEGATO_truncated", tr_ids)):
        views[name] = {"n_pages": len(pages),
                       "scores": {m: {k: round(micro(metrics[k], m, pages), 2) for k in SPLIT}
                                  for m in models},
                       "n_missing": {m: sum(1 for i in pages if per_page[m].get(i) is None)
                                     for m in models}}
        t = views[name]
        print(f"\n=== {name}  n={len(pages)}（micro，越低越好）===")
        print(f"  {'模型':8s} {'CER':>8s} {'SER':>8s} {'LER':>8s}  {'缺漏':>5s}")
        for m in models:
            r = t["scores"][m]
            print(f"  {m:8s} {r['cer']:7.1f}% {r['ser']:7.1f}% {r['ler']:7.1f}% "
                  f"{t['n_missing'][m]:6d}")
        order = [m for _, m in sorted((t["scores"][m]["cer"], m) for m in models)]
        print(f"  → CER 第 1 / 2 / 3 名：{' / '.join(order)}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"note": "micro-average；無法計分的頁算成 GT 全漏；"
                       "四邊已過 abc2xml→xml2abc 正規化；圓滑線已剪除",
               "n_all": len(allids), "n_convertible": len(convertible),
               "views": views, "metrics": metrics},
              open(args.out, "w"), ensure_ascii=False, indent=2)
    print(f"\n→ {args.out}")


if __name__ == "__main__":
    main()
