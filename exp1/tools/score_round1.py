"""Round 1 計分：MusicXML + TEDn。

用 olimpic 的 `TEDn`（純樹編輯距離）直接比兩棵 `<part>` 樹。
不走 `TEDn_lmx_xml`，因為那支的輸入是 **LMX 字串**（它內含 delinearizer），
而我們四邊都已經是 MusicXML 檔案了。

🔴 **必須在遠端跑，理由是記憶體不是 GPU。**
TEDn 的記憶體約 n^2.5：median 4470 node ≈ 22GB、6000 node ≈ 46GB。
24GB 的 Mac 只跑得動 55% 的頁面（實測 6000 node 那階直接 SIGKILL）；
遠端 kai 的 128GB 可跑 99.7%。測試集已限制 node ≤ 6000 正是為此。

**圓滑線**：四邊的 MusicXML 都用 `strip_slurs`（`app/symbolic/Pruner.py`，
`patches/olimpic-local.patch`）剪除，與其他輪次一致。

TEDn 回傳 `edit_cost` 與 `gold_cost`，報告用 `normalized_edit_cost = edit/gold`。
"""
import argparse, json, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/phase3/round1")
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--olimpic", default="../olimpic-icdar24")
    ap.add_argument("--out", default="results/round1_scores.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--shard", default="0/1",
                    help="平行分片，格式 i/n。⚠️ 見下方 --max-nodes 的說明，"
                         "**不要開超過 2 路**。各分片寫各自的 --out，跑完再合併。")
    ap.add_argument("--min-nodes", type=int, default=0,
                    help="只跑較大那棵樹 > 此節點數的配對。與 --max-nodes 合成尺寸區間，"
                         "讓小配對多路平行、大配對單獨跑——記憶體是瓶頸，"
                         "而配對大小的分佈右尾很長（median 4498、max 10215）。")
    ap.add_argument("--max-nodes", type=int, default=6500,
                    help="跳過較大那棵樹超過此節點數的配對，標記為 too_large。"
                         "TEDn 記憶體約 n^2.5（實測錨點 3607 node → 12.94GB）："
                         "6500 ≈ 57GB、8000 ≈ 95GB、10215 ≈ 175GB。"
                         "實測 284 個配對中 94%% 在 60GB 以內。")
    ap.add_argument("--merge", nargs="+", metavar="SHARD_JSON",
                    help="不計算，只合併分片結果並以 micro-average 產出 --out。"
                         "分尺寸排程會產生多個分片檔，見 tools/run_round1.sh")
    args = ap.parse_args()

    if args.merge:
        return merge(args.merge, args.test_set, Path(args.out))

    sys.path.insert(0, str(Path(args.olimpic).resolve()))
    from app.evaluation.TEDn import TEDn
    from app.symbolic.Pruner import strip_slurs

    root = Path(args.dir)
    ids = [s["id"] for s in json.load(open(args.test_set, encoding="utf8"))["samples"]]
    ids = [i for i in ids if (root / "gt" / f"{i}.musicxml").exists()]
    if args.limit:
        ids = ids[:args.limit]
    si, sn = (int(x) for x in args.shard.split("/"))
    if sn > 1:
        ids = [i for n, i in enumerate(ids) if n % sn == si]
        print(f"分片 {si}/{sn}：{len(ids)} 頁", flush=True)
    models = ["smt", "zeus", "legato"]

    def load(path):
        part = ET.parse(path).getroot().find("part")
        if part is None:
            return None
        strip_slurs(part)          # 與其他輪次一致：四輪都不評估圓滑線
        return part

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    per_page = {m: {} for m in models}
    if out_path.exists():          # 續跑——TEDn 很慢，中斷要能接續
        prev = json.load(open(out_path, encoding="utf8")).get("per_page", {})
        for m in models:
            per_page[m] = prev.get(m, {})
        print(f"續跑：已完成 {sum(len(v) for v in per_page.values())} 筆", flush=True)

    for i in ids:
        gold = load(root / "gt" / f"{i}.musicxml")
        if gold is None:
            continue
        for m in models:
            if i in per_page[m]:
                continue
            f = root / m / f"{i}.musicxml"
            if not f.exists():
                per_page[m][i] = None          # 轉換失敗 → 主表計為最差分
                continue
            t0 = time.time()
            try:
                pred = load(f)
                big = max(sum(1 for _ in pred.iter()), sum(1 for _ in gold.iter()))
                if big <= args.min_nodes:
                    continue                    # 不屬於這個尺寸區間，留給別的批次
                if args.max_nodes and big > args.max_nodes:
                    # 🔴 **測試集的 node ≤ 6000 只限制了 GT，預測可以更大。**
                    #    實測有配對到 10215 node（估 175GB），足以拖垮整台機器。
                    #    先前 4 路平行時單一分片吃到 73GB、swap 31GB，
                    #    一個分片被 OOM killer 殺掉，其餘因 swap thrashing 幾乎停滯。
                    per_page[m][i] = None
                    print(f"  {i[:40]:40s} {m:7s}  跳過（{big} node，估 "
                          f"{12.94 * (big / 3607) ** 2.5:.0f}GB）", flush=True)
                    continue
                r = TEDn(pred, gold)
                per_page[m][i] = {"edit": r.edit_cost, "gold": r.gold_cost,
                                  "tedn": r.normalized_edit_cost * 100,
                                  "seconds": round(time.time() - t0, 1)}
            except Exception as e:
                per_page[m][i] = None
            print(f"  {i[:40]:40s} {m:7s} "
                  f"{per_page[m][i]['tedn']:7.1f}%  {time.time()-t0:6.1f}s"
                  if per_page[m][i] else f"  {i[:40]:40s} {m:7s}  失敗", flush=True)
        json.dump({"metric": "TEDn", "per_page": per_page}, open(out_path, "w"),
                  ensure_ascii=False, indent=2)

    print(f"\n→ {out_path}（原始逐頁結果；用 --merge 產出最終分數）")


def merge(shards, test_set, out_path):
    """合併分片並以 micro-average 聚合：總 edit_cost ÷ 總 gold_cost。

    與 olimpic `zeus/tedn_metric.py:41` 的聚合方式相同。無法計分的配對
    （轉換失敗、或超過 --max-nodes 而被跳過）算成「GT 全部漏掉」：
    num = den = 該頁的 gold_cost——也就是從單一節點重建整棵 GT 樹的成本。

    gold_cost 只取決於 GT 樹，任一模型算過該頁就知道。
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from rank_analysis import micro

    models = ["smt", "zeus", "legato"]
    ids = [s["id"] for s in json.load(open(test_set, encoding="utf8"))["samples"]]
    raw = {m: {} for m in models}
    for f in shards:
        for m, pages in json.load(open(f, encoding="utf8"))["per_page"].items():
            for i, v in pages.items():
                if v is not None:               # 分片會把區間外的配對記成 None
                    raw[m][i] = v
    gold = {i: v["gold"] for m in models for i, v in raw[m].items()}
    unknown = [i for i in ids if i not in gold]
    if unknown:
        raise ValueError(f"{len(unknown)} 頁沒有任何模型算出 gold_cost，無法做 micro 聚合："
                         f"{unknown[:3]}")

    block = {"gold_size": gold,
             "per_page": {m: {i: ({"num": raw[m][i]["edit"], "den": raw[m][i]["gold"]}
                                  if i in raw[m] else None) for i in ids} for m in models}}
    conv = [i for i in ids if all(i in raw[m] for m in models)]
    views = {}
    for name, pages in (("main（全部 118 頁）", ids), ("附錄A（僅三模型都可計分）", conv)):
        views[name] = {"n_pages": len(pages),
                       "scores": {m: round(micro(block, m, pages), 2) for m in models},
                       "n_missing": {m: sum(1 for i in pages if i not in raw[m]) for m in models}}
        t = views[name]
        print(f"\n=== {name}  n={len(pages)}（micro，越低越好）===")
        for m in models:
            print(f"  {m:8s} TEDn {t['scores'][m]:6.2f}%  缺漏 {t['n_missing'][m]}")
        order = [m for _, m in sorted((t["scores"][m], m) for m in models)]
        print(f"  → 第 1 / 2 / 3 名：{' / '.join(order)}")

    json.dump({"metric": "TEDn", "aggregation": "micro：總 edit_cost ÷ 總 gold_cost",
               "n_all": len(ids), "n_convertible": len(conv),
               "views": views, "metrics": {"tedn": block}},
              open(out_path, "w"), ensure_ascii=False, indent=2)
    print(f"\n→ {out_path}")


if __name__ == "__main__":
    main()
