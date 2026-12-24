"""Phase 1：從 SMB 凍結一份 system-level 測試集。

篩選條件（見 實驗一_session摘要.md）：
  - texture = Pianoform      三個模型都是 pianoform 導向，避免混入「沒訓練過的織度」這個變因
  - rotation = 0             排除裁切歪斜造成的、與研究問題無關的誤差
  - kern / ekern 皆非 None   SMB 有 76 個 region 只有 raw

GT 直接取 SMB 的 ekern：它同時帶 `·` 與 `@`，SMT 的 parse_kern 可無損導出
kern 與 bekern 兩種粒度，Round2 不需要任何格式轉換。

⚠️ SMB 是 CC-BY-NC-4.0 的 gated dataset，產出目錄不可 commit（見 .gitignore）。
"""
import argparse, hashlib, json, random
from pathlib import Path

from huggingface_hub import hf_hub_download
from PIL import Image

REPO = "PRAIG/SMB"


def load_regions():
    meta = hf_hub_download(REPO, "metadata.jsonl", repo_type="dataset")
    out = []
    for line in open(meta, encoding="utf8"):
        pg = json.loads(line)
        if pg["page_texture"] != "Pianoform":
            continue
        for i, r in enumerate(pg["regions"]):
            if not (r.get("kern") and r.get("ekern")):
                continue
            rot = r["bbox"].get("rotation", 0.0)
            if abs(((rot + 180) % 360) - 180) > 1e-6:
                continue
            out.append((pg, i, r))
    return out


def sample(regions, n, per_piece, seed):
    """依曲目分層，避免整批集中在同一首曲子。"""
    rng = random.Random(seed)
    by_piece = {}
    for item in regions:
        by_piece.setdefault(item[0]["original_score"], []).append(item)

    for pool in by_piece.values():
        rng.shuffle(pool)

    picked, pieces = [], sorted(by_piece)
    rng.shuffle(pieces)
    for k in range(per_piece):                 # 先每首取 1 個，不夠再取第 2 個…
        for p in pieces:
            if len(picked) >= n:
                return picked
            if len(by_piece[p]) > k:
                picked.append(by_piece[p][k])
    return picked


def crop(pg, region, out_dir):
    png = hf_hub_download(REPO, pg["file_name"], repo_type="dataset")
    img = Image.open(png).convert("RGB")
    W, H = img.size
    if (W, H) != (pg["original_width"], pg["original_height"]):
        raise ValueError(f"{pg['file_name']}: PNG {W}x{H} != metadata "
                         f"{pg['original_width']}x{pg['original_height']}")
    b = region["bbox"]
    box = (round(b["x"] / 100 * W), round(b["y"] / 100 * H),
           round((b["x"] + b["width"]) / 100 * W), round((b["y"] + b["height"]) / 100 * H))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError(f"{pg['file_name']}: degenerate bbox {b}")
    return img.crop(box), box


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--per-piece", type=int, default=3)
    ap.add_argument("--seed", type=int, default=20260819)
    ap.add_argument("--out", type=Path, default=Path("data/phase1"))
    args = ap.parse_args()

    regions = load_regions()
    print(f"符合條件的 region：{len(regions)}"
          f"（曲目 {len({r[0]['original_score'] for r in regions})} 首）")

    picked = sample(regions, args.n, args.per_piece, args.seed)
    print(f"抽出 {len(picked)} 個，來自 {len({p[0]['original_score'] for p in picked})} 首曲子")

    img_dir = args.out / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for pg, idx, r in picked:
        rid = f"{pg['original_score'].replace('/', '_')}__{Path(pg['file_name']).stem}__r{idx}"
        im, box = crop(pg, r, img_dir)
        path = img_dir / f"{rid}.png"
        im.save(path)
        records.append({
            "id": rid,
            "image": str(path.relative_to(args.out)),
            "source_page": pg["file_name"],
            "original_score": pg["original_score"],
            "region_index": idx,
            "crop_box_px": box,
            "size_px": list(im.size),
            "kern": r["kern"],
            "ekern": r["ekern"],
        })
        print(f"  {rid}  {im.size[0]}x{im.size[1]}  kern {len(r['kern'])} 字元")

    records.sort(key=lambda x: x["id"])
    meta = {
        "dataset": REPO,
        "license": "cc-by-nc-4.0 (gated) — 不可重新散布",
        "filters": {"page_texture": "Pianoform", "rotation": 0, "kern_and_ekern": "not null"},
        "seed": args.seed, "n": len(records), "per_piece_cap": args.per_piece,
        "gt_note": "GT 用 ekern；parse_kern(ekern, 'kern'|'bekern') 可無損導出兩種粒度",
        "samples": records,
    }
    (args.out / "test_set.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8")

    ids = "\n".join(r["id"] for r in records)
    (args.out / "sample_ids.txt").write_text(ids + "\n", encoding="utf8")
    print(f"\n寫出 {args.out/'test_set.json'}")
    print(f"sample_ids.txt sha256: {hashlib.sha256(ids.encode()).hexdigest()[:16]}")


if __name__ == "__main__":
    main()
