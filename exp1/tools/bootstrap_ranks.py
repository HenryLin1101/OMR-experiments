"""Phase 6：對頁面做 paired bootstrap，判斷名次差距與跨輪翻盤是不是雜訊。

**為什麼需要**：三個模型的排名相關係數只有四種取值（n=3），不是統計檢定；而且
好幾組名次只差不到一個百分點（R3 CER 主表 SMT++ 83.3% vs Zeus 83.7%）。
要知道這些差距能不能當結論，得看**頁面抽樣的變異**有多大。

**做法**：從頁面中有放回地重抽 B 次，每次都用**同一組**抽到的頁面，
對三輪五個指標、三個模型各自重算 micro-average。配對很重要——
同一頁的難度會同時影響所有模型與所有輪次，配對才能把這個共變抵掉。

頁面近似獨立的前提成立：測試集**每首曲子只取一頁**（118 頁來自 118 首曲子），
沒有同曲多頁造成的相關。

輸出三件事：

1. 每個模型每輪的 95% 信賴區間（percentile）
2. 同一輪內「A 贏 B 的機率」——≥ 0.975 或 ≤ 0.025 才算差距站得住
3. **跨輪翻盤機率**：同一次重抽中，A、B 的先後在兩輪相反的比例。
   ≥ 0.975 視為翻盤穩定存在，接近 0 表示兩輪其實同序，中間值表示雜訊

**門檻一律 0.975**（對應雙尾 α = 0.05）。最初翻盤用 0.95、兩兩勝負用 0.975，
結果同一件事被判成兩種結論：參照輪的順序幾乎確定時，翻盤機率 ≈ 另一輪的勝負機率，
例如 R3 LER 的 SMT++ 對 LEGATO 是 0.950——勝負判「分不出」、翻盤卻判「穩定」。

四個視角 = 兩個因素交叉：

    轉換失敗 \ LEGATO 崩壞頁    納入              排除
    計分（GT 全漏）             ① all           ③ no_collapse
    排除                        ② no_failure     ④ neither

① 是主結果，②③④ 是敏感度分析。**排除哪一邊就偏向哪個模型**：
轉換失敗主要是 SMT++ 的 69 頁，排除它對 SMT++ 有利；崩壞頁是 LEGATO 的 14 頁，
排除它對 LEGATO 有利。兩者都是「依某個模型自己的失敗挑題目」。
而且崩壞是**模型本身**的辨識失敗（不像轉換失敗是評估管線的問題），更不該進主結果。

⚠️ 比較很多組（5 個指標 × 3 對模型 × 4 個視角），偶然有幾組跨過 0.975 並不意外。
報告時看的是整體型態，不是單一組的顯著與否。
"""
import argparse, itertools, json, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank_analysis import MODELS, load_scores, micro

FLIP = 0.975          # 翻盤門檻，與兩兩勝負的 0.975／0.025 一致


def arrays(block, pages):
    """回傳 (num, den)，shape = (模型數, 頁數)。無法計分的頁 num = den = GT 大小。"""
    num = np.zeros((len(MODELS), len(pages)))
    den = np.zeros_like(num)
    for a, m in enumerate(MODELS):
        for b, i in enumerate(pages):
            v = block["per_page"][m].get(i)
            g = block["gold_size"][i]
            num[a, b], den[a, b] = (g, g) if v is None else (v["num"], v["den"])
    return num, den


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--legato-pred", default="data/phase2/legato.json")
    ap.add_argument("--B", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=20260919)
    ap.add_argument("--out", default="results/bootstrap.json")
    args = ap.parse_args()

    rounds = load_scores(Path(args.results))
    ids = [s["id"] for s in json.load(open(args.test_set, encoding="utf8"))["samples"]]
    common = [i for i in ids
              if all(rounds[r]["per_page"][m].get(i) for r in rounds for m in MODELS)]
    ok = {r["id"] for r in json.load(open(args.legato_pred, encoding="utf8"))["predictions"]
          if r["status"] == "ok"}
    views = [("① all（主結果）", ids),
             ("② no_failure（排除轉換失敗）", common),
             ("③ no_collapse（排除 LEGATO 崩壞）", [i for i in ids if i in ok]),
             ("④ neither（兩者皆排除）", [i for i in common if i in ok])]
    rng = np.random.default_rng(args.seed)
    out = {"B": args.B, "seed": args.seed, "views": {}}

    for view, pages in views:
        n = len(pages)
        idx = rng.integers(0, n, size=(args.B, n))
        scores, point = {}, {}
        for r, block in rounds.items():
            num, den = arrays(block, pages)
            point[r] = num.sum(1) / den.sum(1) * 100
            for a, m in enumerate(MODELS):     # 必須與 rank_analysis 的點估計完全一致
                assert abs(point[r][a] - micro(block, m, pages)) < 1e-9, (view, r, m)
            scores[r] = num[:, idx].sum(2) / den[:, idx].sum(2) * 100   # (模型, B)

        print(f"\n{'='*78}\n{view}（{n} 頁，B={args.B}，seed={args.seed}）\n{'='*78}")
        v = out["views"][view] = {"n_pages": n, "rounds": {}, "flips": {}}

        print("\n[1] 分數與 95% CI（micro，越低越好）")
        print(f"  {'輪次':12s} " + "".join(f"{m:>24s}" for m in MODELS))
        for r in rounds:
            lo, hi = np.percentile(scores[r], [2.5, 97.5], axis=1)
            cells = "".join(f"{point[r][a]:7.1f} [{lo[a]:5.1f},{hi[a]:5.1f}]   "
                            for a in range(len(MODELS)))
            print(f"  {r:12s} {cells}")
            order = np.argsort(scores[r], axis=0).T          # 每次重抽的名次
            ranks = Counter(" / ".join(MODELS[k] for k in row) for row in order)
            v["rounds"][r] = {
                "point": dict(zip(MODELS, point[r].round(3).tolist())),
                "ci95": {m: [round(lo[a], 3), round(hi[a], 3)] for a, m in enumerate(MODELS)},
                "p_better": {f"{MODELS[a]}<{MODELS[b]}":
                             float((scores[r][a] < scores[r][b]).mean())
                             for a, b in itertools.combinations(range(len(MODELS)), 2)},
                "rank_freq": {k: c / args.B for k, c in ranks.most_common()}}

        print("\n[2] 同一輪內 A 贏 B 的機率（≥0.975 或 ≤0.025 才算站得住）")
        pairs = list(itertools.combinations(range(len(MODELS)), 2))
        print(f"  {'輪次':12s} " + "".join(f"{MODELS[a]+' 贏 '+MODELS[b]:>18s}" for a, b in pairs)
              + "     最常見名次（出現比例）")
        for r in rounds:
            pb = v["rounds"][r]["p_better"]
            cells = ""
            for a, b in pairs:
                p = pb[f"{MODELS[a]}<{MODELS[b]}"]
                cells += f"{p:14.3f}{' ✓' if p >= .975 or p <= .025 else ' ?'}  "
            top, freq = next(iter(v["rounds"][r]["rank_freq"].items()))
            print(f"  {r:12s} {cells}   {top}（{freq:.1%}）")

        print("\n[3] 跨輪翻盤機率：同一次重抽中，兩個模型的先後在兩輪相反的比例")
        rs = list(rounds)
        print(f"  {'輪次配對':26s} " + "".join(f"{MODELS[a]+'/'+MODELS[b]:>16s}" for a, b in pairs))
        for x, y in itertools.combinations(rs, 2):
            cells = ""
            for a, b in pairs:
                dx = scores[x][a] < scores[x][b]
                dy = scores[y][a] < scores[y][b]
                p = float((dx != dy).mean())
                v["flips"].setdefault(f"{x} vs {y}", {})[f"{MODELS[a]}/{MODELS[b]}"] = p
                cells += f"{p:14.3f}{' ◆' if p >= FLIP else '  '}"
            print(f"  {x+' vs '+y:26s} {cells}")
        print("  （◆ = 翻盤機率 ≥ 0.975，即翻盤在重抽下穩定存在）")

    print(f"\n{'='*78}\n摘要：跨輪翻盤機率在四個視角下的變化（◆ ≥ 0.975）\n{'='*78}")
    keys = [(f"{x} vs {y}", pr) for x, y in itertools.combinations(list(rounds), 2)
            if x.startswith(("R1", "R2")) for pr in ("smt/legato", "smt/zeus")]
    names = [v for v, _ in views]
    print(f"  {'':34s}" + "".join(f"{n.split('（')[0]:>14s}" for n in names))
    for k, pr in keys:
        cells = ""
        for n in names:
            p = out["views"][n]["flips"][k][pr]
            cells += f"{p:12.3f}{' ◆' if p >= FLIP else '  '}"
        print(f"  {k+'  '+pr:34s}{cells}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(args.out, "w"), ensure_ascii=False, indent=2)
    print(f"\n→ {args.out}")


if __name__ == "__main__":
    main()
