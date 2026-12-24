"""Step 4（spec 的 Stage 2 前半）：把 GT 與每個轉換結果都畫成 PNG。

每張圖在獨立子程序裡畫（tools/render.py），並設逾時：轉換結果可能是壞檔，
渲染器當掉或卡住都只影響那一張。

    GT：用來源格式的原生渲染器。musicxml-P 的 LMX 來源（olimpic:delinearize 的輸入）
        也用同一個 system 的 GT MusicXML 來畫——OLiMPiC 的 LMX 與 MusicXML 是官方配對的，
        這樣不必拿受測的 delinearizer 去畫 GT。
    轉換結果：用目標格式的原生渲染器。只渲染第 3 步狀態為 ok 的輸出；
        畫不出來的記為 render_fail，同樣是自動判定的失敗、不送人工。

用法（在 exp2/ 底下）：.venv/bin/python tools/render_all.py [--workers 4]
產出：
    data/renders/<集>/gt/<id>.png、data/renders/<集>/<工具>/<id>.png   （gitignored）
    results/renders.json                                              （每張圖的狀態）
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import EXT, TOOLS  # noqa: E402

PY = EXP2 / ".venv/bin/python"
GT_FORMAT = {"kern-P": "kern", "kern-M": "kern", "musicxml-P": "musicxml",
             "musicxml-M": "musicxml", "abc-M": "abc"}


def render(fmt, src, png, timeout=180):
    png.parent.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.run([str(PY), "-I", str(EXP2 / "tools/render.py"), fmt, str(src), str(png)],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "render_fail", "why": f"逾時（{timeout}s）"}
    if p.returncode == 0 and png.exists():
        return {"status": "ok", "pages": p.stdout.strip()}
    return {"status": "render_fail",
            "why": (p.stdout.strip() or p.stderr.strip().split("\n")[-1])[-160:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    ids = json.load(open(EXP2 / "results/source_ids.json", encoding="utf8"))["ids"]
    conv = json.load(open(EXP2 / "results/conversions.json", encoding="utf8"))["runs"]
    jobs = []      # (key, 格式, 輸入檔, 輸出 png)
    for set_name, fmt in GT_FORMAT.items():
        for sid in ids[set_name]:
            jobs.append((f"{set_name}/gt/{sid}", fmt,
                         EXP2 / "data/sources" / set_name / f"{sid}.{EXT[fmt]}",
                         EXP2 / "data/renders" / set_name / "gt" / f"{sid}.png"))
    for key, run in conv.items():
        set_name, tool = run["set"], run["tool"]
        dst = TOOLS[tool].dst
        for sid, item in run["items"].items():
            if item["status"] == "ok":
                jobs.append((f"{key}/{sid}", dst,
                             EXP2 / "data/conversions" / set_name / tool / f"{sid}.{EXT[dst]}",
                             EXP2 / "data/renders" / set_name / tool / f"{sid}.png"))
    print(f"共 {len(jobs)} 張圖，{args.workers} 個同時畫", flush=True)

    results = {}
    with ThreadPoolExecutor(args.workers) as pool:
        for (key, *_), res in zip(jobs, pool.map(lambda j: render(*j[1:]), jobs)):
            results[key] = res
            if len(results) % 50 == 0:
                print(f"  {len(results)}/{len(jobs)}", flush=True)

    by_group = {}
    for key, res in results.items():
        group = key.rsplit("/", 1)[0]
        by_group.setdefault(group, Counter())[res["status"]] += 1
    for g, c in sorted(by_group.items()):
        print(f"  {g:40s} " + "  ".join(f"{k}:{v}" for k, v in sorted(c.items())))
    json.dump({"note": "gt = 來源 GT 的渲染；其餘為各工具輸出的渲染（只含轉換成功者）",
               "renders": results}, open(EXP2 / "results/renders.json", "w", encoding="utf8"),
              ensure_ascii=False, indent=1)
    print("→ data/renders/、results/renders.json")


if __name__ == "__main__":
    main()
