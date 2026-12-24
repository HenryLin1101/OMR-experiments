"""Phase 6：跨輪的排名比較與相關係數。

這支回答本實驗的核心問題：**同一批預測，換 (representation, metric) 之後排名會不會翻盤？**

🔴 **比較必須在同一批頁面上做。** 各輪的可計分頁面不同（SMT++ 在 Round 1/3 只有 49 頁
轉得出來、Round 2 只有 49 頁解析得了），若各自用各自的子集聚合再比排名，
差異會混入「考題不同」這個變因。所以預設只取**所有輪次都完整計分**的共同頁面。

同時輸出兩個視角，因為它們回答不同的問題：

    main   全部 118 頁，無法計分者計最差分
           → 「把評估管線當黑箱使用時，看到的排名是什麼」
    common 所有輪次都完整計分的共同頁面
           → 「排除轉換失敗的干擾後，純粹由 (representation, metric) 造成的排名差異」

⚠️ common 子集是**有偏的**——能被所有輪次評估的頁面通常較短較簡單，
且偏向 SMT++ 轉得出來的那些。報告時要標明頁數與偏誤方向。

**聚合方式是 micro-average**（所有頁面的錯誤加總 ÷ 所有頁面的總長度），與四個指標的
原始實作一致：olimpic `zeus/tedn_metric.py:41`、musicdiff `diff_ml_training`、
SMT `eval_functions.py:29-37`、LEGATO `legato/metrics/error_rates.py:19`。

先前用的逐頁中位數四個原作者都沒用，且有斷崖：失敗頁超過一半，分數直接變 100%。
實測聚合方式本身會改變排名——Round 3 主表用中位數是 LEGATO、Zeus、SMT++，
用平均數或 micro 則是 LEGATO、SMT++、Zeus。

三輪的結果檔共用同一格式：

    {"metrics": {名稱: {"gold_size": {頁: GT 大小},
                         "per_page": {模型: {頁: {"num": 錯誤, "den": 長度} | null}}}}}

無法計分的頁（`null`）算成「GT 全部漏掉」：num = den = 該頁 GT 的大小。
"""
import argparse, itertools, json
from pathlib import Path

MODELS = ["smt", "zeus", "legato"]
ROUNDS = [("round1_scores.json", "tedn", "R1 TEDn"),
          ("round2_scores.json", "omr_ned", "R2 OMR-NED"),
          ("round3_scores.json", "cer", "R3 CER"),
          ("round3_scores.json", "ser", "R3 SER"),
          ("round3_scores.json", "ler", "R3 LER")]


def micro(block, model, pages):
    """總錯誤 ÷ 總長度（%）。無法計分的頁算成 GT 全漏：num = den = GT 的大小。"""
    num = den = 0.0
    for i in pages:
        v = block["per_page"][model].get(i)
        if v is None:
            num += block["gold_size"][i]
            den += block["gold_size"][i]
        else:
            num += v["num"]
            den += v["den"]
    return num / den * 100


def load_scores(results: Path):
    """回傳 {輪次名: metric block}。"""
    out = {}
    for fname, key, label in ROUNDS:
        f = results / fname
        if f.exists():
            out[label] = json.load(open(f, encoding="utf8"))["metrics"][key]
    return out


def spearman(a, b):
    """三個模型的排名相關係數。n=3 時 rho 只有 4 種取值：1, 0.5, -0.5, -1。"""
    n = len(a)
    d2 = sum((a[i] - b[i]) ** 2 for i in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


def kendall(a, b):
    n = len(a)
    c = d = 0
    for i, j in itertools.combinations(range(n), 2):
        s = (a[i] - a[j]) * (b[i] - b[j])
        c += s > 0
        d += s < 0
    return (c - d) / (n * (n - 1) / 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--out", default="results/rank_analysis.json")
    args = ap.parse_args()

    ids = [s["id"] for s in json.load(open(args.test_set, encoding="utf8"))["samples"]]
    rounds = load_scores(Path(args.results))
    if not rounds:
        raise SystemExit("找不到任何 round*_scores.json")
    print(f"載入的輪次：{', '.join(rounds)}\n")

    common = [i for i in ids
              if all(rounds[r]["per_page"][m].get(i) for r in rounds for m in MODELS)]
    print(f"所有輪次都完整計分的共同頁面：{len(common)}/{len(ids)}"
          f"（{len(common)/len(ids)*100:.0f}%）")
    print("⚠️ 這是有偏子集——能被所有輪次評估的頁面通常較短較簡單\n")

    views = {}
    for view, pages in (("main", ids), ("common", common)):
        if not pages:
            continue
        agg = {r: {m: micro(b, m, pages) for m in MODELS} for r, b in rounds.items()}
        views[view] = {"n_pages": len(pages), "scores": agg, "ranks": {}}

        print(f"{'='*72}\n{view}（{len(pages)} 頁，micro-average，越低越好）\n{'='*72}")
        print(f"  {'輪次':14s} " + " ".join(f"{m:>9s}" for m in MODELS)
              + "   第 1 名 / 第 2 名 / 第 3 名")
        for r in rounds:
            row = agg[r]
            order = [m for _, m in sorted((row[m], m) for m in MODELS)]
            views[view]["ranks"][r] = order
            print(f"  {r:14s} " + " ".join(f"{row[m]:8.1f}%" for m in MODELS)
                  + "   " + " / ".join(order))

        rs = list(rounds)
        if len(rs) > 1:
            print(f"\n  排名相關係數（n=3 個模型）")
            print(f"  {'':26s} {'Spearman':>9s} {'Kendall':>9s}")
            pairs = {}
            for x, y in itertools.combinations(rs, 2):
                rx = [views[view]["ranks"][x].index(m) for m in MODELS]
                ry = [views[view]["ranks"][y].index(m) for m in MODELS]
                sp, kd = spearman(rx, ry), kendall(rx, ry)
                pairs[f"{x} vs {y}"] = {"spearman": sp, "kendall": kd}
                flag = "  ← 排名不同" if views[view]["ranks"][x] != views[view]["ranks"][y] else ""
                print(f"  {x+' vs '+y:26s} {sp:9.2f} {kd:9.2f}{flag}")
            views[view]["correlations"] = pairs
        print()

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"note": "micro-average，越低越好；無法計分的頁算成 GT 全漏",
               "n_all": len(ids), "n_common": len(common),
               "common_pages": common, "views": views},
              open(args.out, "w"), ensure_ascii=False, indent=2)
    print(f"→ {args.out}")


if __name__ == "__main__":
    main()
