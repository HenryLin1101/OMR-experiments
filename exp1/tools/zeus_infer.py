"""Phase 2：Zeus 對 646 個 system 推論，再逐頁串接（方案 B）。

Zeus **不吃單張圖片也不吃整頁**：

- `zeus.py --test` 只接受 `create_pickle.py` 產生的 pickle
- `create_pickle.py` 要求每個樣本三件套：image + `.lmx` + `.musicxml`，缺檔直接拋錯
- 但**後兩者只有算 SER 時會用到，預測本身用不到**，所以塞佔位字串即可
  （`.lmx` 必須是單行，`create_pickle.py:31` 有 `assert not "\\n" in lmx`）
- 沒有 layout analysis，所以吃的是 `systems/<id>__r<i>.png`，不是整頁

流程：準備目錄 → create_pickle → zeus.py → 讀 `*.predicted.lmx` → **逐頁串接**。

串接方式是 `" ".join(...)`，與驗證 A（`tools/zeus_page_probe.py`）相同——
該驗證證實逐 system 各自 delinearize 與串接後 delinearize 得到**相同的 36 小節、
同一個 error**，串接不引入任何新錯誤。

⚠️ `samples.test.txt` 的順序決定 `predicted.lmx` 的行序，**串接時必須照
(頁, region index) 遞增**，否則會把樂譜拼錯。這裡以該順序寫入並在讀回時驗證行數相符。

⚠️ 圖片尺寸不用自己處理，`zeus.py` 會等比縮到高度 192。
"""
import argparse, json, subprocess, sys
from pathlib import Path

PLACEHOLDER_LMX = "measure"
PLACEHOLDER_XML = ("<?xml version='1.0'?><score-partwise><part id='P1'/></score-partwise>")


def prepare(samples, src_root, work):
    """建出 create_pickle.py 要的目錄結構，回傳 (basepath, page_id, region_index) 順序表。"""
    work.mkdir(parents=True, exist_ok=True)
    order = []
    for s in samples:
        for r in s["regions"]:                       # regions 已依 index 遞增
            base = f"{s['id']}__r{r['index']}"
            (work / f"{base}.png").write_bytes((src_root / r["image"]).read_bytes())
            (work / f"{base}.lmx").write_text(PLACEHOLDER_LMX + "\n", encoding="utf8")
            (work / f"{base}.musicxml").write_text(PLACEHOLDER_XML, encoding="utf8")
            order.append((base, s["id"], r["index"]))
    (work / "samples.test.txt").write_text(
        "\n".join(o[0] for o in order) + "\n", encoding="utf8")
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--olimpic", default="../olimpic-icdar24")
    ap.add_argument("--model", default="zeus-olimpic-1.0-2024-02-12.model")
    ap.add_argument("--work", default="data/phase2/zeus_work")
    ap.add_argument("--out", default="data/phase2/zeus.json")
    ap.add_argument("--skip-prepare", action="store_true")
    ap.add_argument("--skip-run", action="store_true", help="沿用既有的 predicted.lmx")
    args = ap.parse_args()

    oli = Path(args.olimpic).resolve()
    py = str(oli / ".venv/bin/python")
    src_root = Path(args.test_set).parent
    samples = json.load(open(args.test_set, encoding="utf8"))["samples"]
    work = Path(args.work).resolve()

    if args.skip_prepare:
        order = [(f"{s['id']}__r{r['index']}", s["id"], r["index"])
                 for s in samples for r in s["regions"]]
    else:
        print(f"準備 {sum(len(s['regions']) for s in samples)} 個 system …", flush=True)
        order = prepare(samples, src_root, work)
    print(f"{len(order)} 個 system，來自 {len(samples)} 頁", flush=True)

    exp = work.parent / "zeus_exp"
    if not args.skip_run:
        # --test 給的是 pickle 路徑但**不含 .pickle 副檔名**，zeus.py 自己會補
        subprocess.run([py, str(oli / "zeus/create_pickle.py"), str(work), "test"],
                       cwd=oli, check=True)
        subprocess.run([py, str(oli / "zeus/zeus.py"), "--load", args.model,
                        "--exp", str(exp), "--test", f"{work}-test"],
                       cwd=oli, check=True)

    pred_file = next(Path(exp).glob("*.predicted.lmx"))
    lines = [l.rstrip("\n") for l in open(pred_file, encoding="utf8") if l.strip()]
    if len(lines) != len(order):
        raise ValueError(f"predicted.lmx 有 {len(lines)} 行，但送進去 {len(order)} 個 system——"
                         f"順序對不上，串接會拼錯譜")

    by_page = {}
    for (base, pid, ri), lmx in zip(order, lines):
        by_page.setdefault(pid, []).append((ri, lmx))

    records = []
    for s in samples:
        parts = sorted(by_page[s["id"]])                 # 依 region index 遞增
        joined = " ".join(l for _, l in parts)
        records.append({"id": s["id"], "lmx": joined, "n_systems": len(parts),
                        "systems": [{"index": ri, "lmx": l} for ri, l in parts],
                        "n_tokens": len(joined.split()),
                        "n_measures": joined.split().count("measure")})

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"model": args.model, "design": "方案 B：逐 system 輸入，逐頁串接",
               "concat": "' '.join()——與驗證 A 相同，實測不引入新錯誤",
               "predictions": records}, open(out, "w"), ensure_ascii=False)
    tot = sum(r["n_measures"] for r in records)
    print(f"\n{len(records)} 頁 / {len(order)} 個 system → {out}")
    print(f"串接後總 measure 數 {tot}，每頁 median "
          f"{sorted(r['n_measures'] for r in records)[len(records)//2]}")


if __name__ == "__main__":
    main()
