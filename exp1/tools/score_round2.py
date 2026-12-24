"""Round 2 計分：kern + OMR-NED。

OMR-NED 是 SMB 論文提出的指標，定義是 `(I + D) / (N1 + N2)`——
I/D 是插入與刪除的音樂符號數，N1/N2 是預測與 GT 的符號總數。
實作用 musicdiff（SMB 論文引用的就是它）。

**這一輪 SMT++ 是原生免轉**（kern 是它的輸出格式），GT 也是 SMB 原生的 kern——
是四輪裡唯一 GT 不需製造的一輪。

**圓滑線用 `DetailLevel & ~Slurs` 排除**，與其他輪次一致（見 `tools/strip_slurs.py`）。

**聚合是 micro-average**：總 edit distance ÷（總預測符號 + 總 GT 符號），
與 `musicdiff.diff_ml_training` 的批次聚合相同。逐頁用 `musicdiff._diff_omr_ned_metrics`
（`diff_ml_training` 每頁呼叫的就是它），取出 `omr_edit_distance`、`gt_numsyms`、
`pred_numsyms` 三個計數，Phase 6 的 bootstrap 才能對頁面重抽樣再加總。

⚠️ **musicdiff 自己的批次聚合會悄悄排除解析失敗的頁**（`if metrics is None: continue`），
而不是計為錯誤。這裡不照做：無法計分的頁算成「GT 全部漏掉」
（num = den = 該頁的 GT 符號數），四輪才是同一批樣本。
GT 符號數由 GT 對 GT 比一次取得。

🔴 **跑 musicdiff 前必須先驗證解析結果非空。**

`musicdiff` 原始碼強制 `converter21.register()`（註解：「Use the Humdrum/MEI importers
from converter21 in place of the ones in music21」），而 **converter21 對 SMT++ 的 kern
靜默回傳空樂譜**——實測 113/118 頁。musicdiff 不會報錯，它拿空樂譜跟 GT 比，
給出 85% 左右看起來很合理的分數。

第一版沒做這個檢查，SMT++ 的 84.19% 大部分不是辨識錯誤而是解析失敗，
而它是 kern 的**原生模型、零轉換**，「主場最差」的結論完全是假的。

所以解析為空的頁面標記為 `unparseable`，與轉換失敗同等處理：
主表算成 GT 全漏、附錄排除。**不要讓工具對它讀不懂的東西給分。**
"""
import argparse, json, sys, tempfile
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/phase3/round2")
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--out", default="results/round2_scores.json")
    ap.add_argument("--per-page", action="store_true", default=True,
                    help="逐頁計分（Phase 6 的 bootstrap 需要）")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import musicdiff
    from musicdiff import DetailLevel
    from rank_analysis import micro
    import converter21
    from music21 import converter as m21converter
    from tools.repair_kern import repair_kern

    # 🔴 **停用 musicdiff 內建的 converter21，改用 music21 的 Humdrum parser。**
    #
    # musicdiff 開頭就呼叫 `converter21.register()`（原始碼註解：「Comment out this
    # line to go back to music21's built-in Humdrum/MEI importers」）。但對**模型生成的**
    # kern，converter21 全面較差，而且**靜默回傳空樂譜**而非拋例外——
    # musicdiff 照常拿空樂譜計分，把解析失敗偽裝成 85% 左右的辨識錯誤。
    #
    # 實測四邊的可解析頁數（含 repair 階梯）：
    #
    #            converter21   music21 內建
    #     GT        117/118       118/118
    #     SMT++      16/118        49/118
    #     Zeus      105/117       117/117
    #     LEGATO    104/116       116/116
    #
    # **沒有取捨——四邊都更好**，所以不是拿一個模型的改善去換另一個的退步。
    # converter21 在 GT 上的優勢（保得住圓滑線）與本輪無關：圓滑線四輪都不評估。
    musicdiff.converter21.register = lambda *a, **k: None
    try:
        m21converter.unregisterSubConverter(converter21.HumdrumConverter)
    except Exception:
        pass
    m21converter.registerSubConverter(m21converter.subConverters.ConverterHumdrum)

    detail = DetailLevel.AllObjects & ~DetailLevel.Slurs

    def _parses(text):
        try:
            return len(m21converter.parse(text, format="humdrum").recurse().notes) > 0
        except Exception:
            return False

    def prepare(path):
        """回傳可餵給 musicdiff 的 kern 文字，或 None（解析不了）。

        **先試原樣、失敗才修補**——與 Round 1 同一策略。實測 SMT++ 的 118 頁：
        原樣 18、一律修補 42、**先試原樣再修補 49**。一律修補會弄壞本來就能解析的頁。

        ⚠️ musicdiff 內部用 converter21 而它**沒有 unregister()**，
        所以這裡的驗證是在**同一個 process、converter21 已註冊**的狀態下做的，
        與 musicdiff 實際會看到的一致。
        """
        text = Path(path).read_text(encoding="utf8")
        if _parses(text):
            return text
        fixed, _ = repair_kern(text)
        return fixed if _parses(fixed) else None

    root = Path(args.dir)
    ids = [s["id"] for s in json.load(open(args.test_set, encoding="utf8"))["samples"]]
    ids = [i for i in ids if (root / "gt" / f"{i}.krn").exists()]
    models = ["smt", "zeus", "legato"]

    per_page = {m: {} for m in models}
    unparseable = {m: {} for m in models}
    for m in models:
        for n, i in enumerate(ids, 1):
            f = root / m / f"{i}.krn"
            if not f.exists():
                per_page[m][i] = None            # 轉換失敗 → 主表計為最差分
                unparseable[m].setdefault("missing", 0)
                unparseable[m]["missing"] += 1
                continue
            text = prepare(f)
            if text is None:
                per_page[m][i] = None            # 解析成空樂譜 → 同樣不給分
                unparseable[m].setdefault("empty_parse", 0)
                unparseable[m]["empty_parse"] += 1
                continue
            if text != Path(f).read_text(encoding="utf8"):
                unparseable[m].setdefault("repaired", 0)
                unparseable[m]["repaired"] += 1
            with tempfile.NamedTemporaryFile("w", suffix=".krn", delete=False,
                                             encoding="utf8") as tmp:
                tmp.write(text)
            r = musicdiff._diff_omr_ned_metrics(tmp.name, root / "gt" / f"{i}.krn", detail)
            per_page[m][i] = None if r is None else {
                "num": r.omr_edit_distance, "den": r.gt_numsyms + r.pred_numsyms}
            if n % 20 == 0:
                print(f"  {m} {n}/{len(ids)}", flush=True)
        done = [v for v in per_page[m].values() if v is not None]
        print(f"  {m:7s} 可計分 {len(done)}/{len(ids)}  排除 {dict(unparseable[m])}", flush=True)

    # 無法計分的頁要知道 GT 的符號數：GT 對 GT 比一次，gt_numsyms 即是
    gold_size = {}
    for i in ids:
        g = root / "gt" / f"{i}.krn"
        r = musicdiff._diff_omr_ned_metrics(g, g, detail)
        if r is None:
            raise ValueError(f"GT 本身解析失敗，無法取得符號數：{g}")
        gold_size[i] = r.gt_numsyms
    block = {"gold_size": gold_size, "per_page": per_page}

    convertible = [i for i in ids if all(per_page[m].get(i) is not None for m in models)]
    views = {}
    for name, pages in (("main（全部 118 頁）", ids), ("附錄A（僅三模型都可計分）", convertible)):
        views[name] = {"n_pages": len(pages),
                       "scores": {m: round(micro(block, m, pages), 2) for m in models},
                       "n_missing": {m: sum(1 for i in pages if per_page[m].get(i) is None)
                                     for m in models}}
        t = views[name]
        print(f"\n=== {name}  n={len(pages)}（micro，越低越好）===")
        for m in models:
            print(f"  {m:8s} OMR-NED {t['scores'][m]:6.2f}%  缺漏 {t['n_missing'][m]}")
        order = [m for _, m in sorted((t["scores"][m], m) for m in models)]
        print(f"  → 第 1 / 2 / 3 名：{' / '.join(order)}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"metric": "OMR-NED", "tool": "musicdiff._diff_omr_ned_metrics",
               "aggregation": "micro：總 edit ÷ (總預測符號 + 總 GT 符號)",
               "detail": "AllObjects & ~Slurs", "unparseable": unparseable, "n_all": len(ids),
               "n_convertible": len(convertible), "views": views,
               "metrics": {"omr_ned": block}}, open(args.out, "w"), ensure_ascii=False, indent=2)
    print(f"\n→ {args.out}")


if __name__ == "__main__":
    main()
