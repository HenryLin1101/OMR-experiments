"""Phase 1（方案 B）：頁面層級的測試集。

方案 B 讓每個模型在自己的原生粒度運作，評估單位是**頁面**：

    SMT++   整頁圖                 原生（`PRAIG/smt-fp-grandstaff` 是 full-page 權重）
    LEGATO  整頁圖                 原生
    Zeus    依 bbox 裁出的 system   原生（沒有 layout analysis，不能餵整頁），
                                    逐 system 的 LMX 串接後與整頁 GT 比

所以每個樣本要同時產出**整頁圖**與**逐 region 的裁切圖**，GT 用 `page.kern`／`page.ekern`。

與 region 版（`build_smb_testset.py`，方案 A）的三個差別：

1. **不要求 region 的 kern 齊全。** 頁面層級計分只用 `page.kern`（685 頁全有），
   Zeus 從 bbox 裁圖預測、串接後跟整頁 GT 比，用不到 region kern。
   實測 74 個 null-kern region 的 bbox 全部可用。
2. **排除含旋轉 region 的整頁**（14 頁）——只要有一個 region 旋轉就整頁排除，
   因為 Zeus 要吃每一個 region。
3. **限制 node 數 ≤ 6000。** TEDn 的記憶體約 n^2.5，6000 node 約 46GB；
   不設限的話最大頁（12027 node）約需 263GB，連遠端 128GB 都跑不動 →
   Round 1 會有缺值 → 四輪測試集不一致 → 排名不可比，直接傷到論文主張。

⚠️ node 數必須用 **olimpic-icdar24/.venv 的 music21 10.5.0** 算（legato/venv 是 9.9.1，
數字會對不上）。這個 venv 的 huggingface_hub 由 `setup.sh` 裝。
"""
import argparse, json, random, sys
from collections import Counter
from pathlib import Path

from huggingface_hub import hf_hub_download
from PIL import Image

REPO = "PRAIG/SMB"


def _rotated(region):
    r = region["bbox"].get("rotation", 0.0)
    return abs(((r + 180) % 360) - 180) > 1e-6


def load_pages(texture):
    """整頁候選：指定 texture、無旋轉 region、page.kern 非空。"""
    meta = hf_hub_download(REPO, "metadata.jsonl", repo_type="dataset")
    out = []
    for line in open(meta, encoding="utf8"):
        pg = json.loads(line)
        if texture and pg["page_texture"] != texture:
            continue
        if any(_rotated(r) for r in pg["regions"]):
            continue
        page = json.loads(pg["page"])
        if page.get("kern") and page.get("ekern"):
            out.append((pg, page))
    return out


def crop_box(bbox, W, H):
    return (round(bbox["x"] / 100 * W), round(bbox["y"] / 100 * H),
            round((bbox["x"] + bbox["width"]) / 100 * W),
            round((bbox["y"] + bbox["height"]) / 100 * H))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--texture", default="Pianoform")
    ap.add_argument("--max-nodes", type=int, default=6000,
                    help="TEDn 的記憶體上限，見模組 docstring。0 = 不限制")
    ap.add_argument("--per-piece", type=int, default=1,
                    help="每首曲子取幾頁。1 = 最大多樣性，同一首的不同頁高度相關")
    ap.add_argument("--seed", type=int, default=20260905)
    ap.add_argument("--out", default="data/phase1_page")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.kern_to_musicxml import kern_to_xml
    from tools.normalize_kern import normalize_kern

    cands = load_pages(args.texture)
    print(f"{args.texture} 且無旋轉 region：{len(cands)} 頁", flush=True)

    kept, dropped, n_fixed = [], Counter(), 0
    for pg, page in cands:
        # SMB 有極少數 interpretation 行欄數不符，hum2abc 會直接拒收（Round 3 用得到）。
        # 欄數「多於」spine 數的頁面修不了，直接排除——實測那些頁 music21 本來也轉不動。
        try:
            for field in ("kern", "ekern"):
                page[field], fixes = normalize_kern(page[field])
                n_fixed += len(fixes)
        except ValueError as e:
            dropped[f"kern 結構缺陷: {str(e)[:40]}"] += 1
            continue
        try:
            nodes = sum(1 for _ in kern_to_xml(page["kern"]).find("part").iter())
        except Exception as e:
            dropped[f"music21: {type(e).__name__}"] += 1
            continue
        if args.max_nodes and nodes > args.max_nodes:
            dropped[f"node > {args.max_nodes}"] += 1
            continue
        kept.append((pg, page, nodes))
    print(f"可用 {len(kept)} 頁 / 涵蓋 {len({p[0]['original_score'] for p in kept})} 首曲子")
    print(f"  補齊畸形的 Humdrum 行：{n_fixed} 行（見 tools/normalize_kern.py）")
    for k, v in dropped.most_common():
        print(f"  排除 {v:3d}：{k}")

    # 依曲目分層，每首取 per_piece 頁
    rng = random.Random(args.seed)
    by_piece = {}
    for item in kept:
        by_piece.setdefault(item[0]["original_score"], []).append(item)
    for pool in by_piece.values():
        rng.shuffle(pool)
    picked = [it for pool in by_piece.values() for it in pool[:args.per_piece]]
    picked.sort(key=lambda it: (it[0]["original_score"], it[0]["file_name"]))
    print(f"\n抽出 {len(picked)} 頁（seed {args.seed}，每首 {args.per_piece} 頁）", flush=True)

    out = Path(args.out)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "systems").mkdir(parents=True, exist_ok=True)

    samples = []
    for i, (pg, page, nodes) in enumerate(picked, 1):
        png = hf_hub_download(REPO, pg["file_name"], repo_type="dataset")
        img = Image.open(png).convert("RGB")
        W, H = img.size
        if (W, H) != (pg["original_width"], pg["original_height"]):
            raise ValueError(f"{pg['file_name']}: PNG {W}x{H} != metadata "
                             f"{pg['original_width']}x{pg['original_height']}")
        sid = pg["file_name"].replace("/", "_").rsplit(".", 1)[0]
        img.save(out / "pages" / f"{sid}.png")

        regions = []
        for ri, r in enumerate(pg["regions"]):
            box = crop_box(r["bbox"], W, H)
            if box[2] <= box[0] or box[3] <= box[1]:
                raise ValueError(f"{pg['file_name']} r{ri}: 退化的 bbox {r['bbox']}")
            name = f"{sid}__r{ri}.png"
            img.crop(box).save(out / "systems" / name)
            regions.append({"index": ri, "image": f"systems/{name}",
                            "crop_box_px": list(box), "bbox": r["bbox"],
                            "has_region_kern": bool(r.get("kern") and r.get("ekern"))})

        samples.append({"id": sid, "original_score": pg["original_score"],
                        "page_image": f"pages/{sid}.png", "size_px": [W, H],
                        "musicxml_nodes": nodes, "n_regions": len(regions),
                        "regions": regions, "kern": page["kern"], "ekern": page["ekern"]})
        print(f"  {i}/{len(picked)} {sid[:52]:52s} {W}x{H} {nodes:5d} node "
              f"{len(regions)} region", flush=True)

    json.dump({"dataset": REPO, "license": "CC-BY-NC-4.0（gated，不可重新散布）",
               "design": "方案 B：各模型原生粒度，評估單位為頁面",
               "filters": {"texture": args.texture, "rotation": 0,
                           "max_musicxml_nodes": args.max_nodes,
                           "note": "不要求 region kern 齊全——頁面層級計分只用 page.kern"},
               "seed": args.seed, "per_piece": args.per_piece,
               "music21": "10.5.0（node 數與此版本綁定）",
               "kern_normalized": "interpretation 行欄數不符者向右補 * —— tools/normalize_kern.py",
               "n": len(samples), "samples": samples},
              open(out / "test_set.json", "w"), ensure_ascii=False)
    (out / "sample_ids.txt").write_text("\n".join(s["id"] for s in samples) + "\n")

    npages = len(samples); nsys = sum(s["n_regions"] for s in samples)
    print(f"\n{npages} 頁 / {nsys} 個 system 寫到 {out}")
    print(f"作曲家：{dict(Counter(s['original_score'].split('/')[0] for s in samples).most_common())}")


if __name__ == "__main__":
    main()
