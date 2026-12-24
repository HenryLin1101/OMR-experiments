"""Round 3 的 ABC ground truth，並量出 LEGATO 的解碼上限該設多少。

SMB 原生只有 kern，Round 3 要跟 LEGATO 的原生 ABC 輸出比對，所以 GT 要轉成 ABC。
用 `humextra/bin/hum2abc`——LEGATO 論文自己引用的工具，而且**它處理圓滑線**
（`4c 4d 4(e 4)f` → `CD(EF) |`），這點 music21 與 `hum2xml` 都做不到。

⚠️ **`hum2abc` 只能走檔案輸入，不能用 stdin**：同一份資料走 stdin 會拋
`Error: accessing invalid array location 0 Maximum is -1`。

順便用 LEGATO 自己的 tokenizer 數 token，決定 `legato_infer.py` 的 `--max-length`：
實測 118 頁的 GT 是 min 415 / median 1282 / max **2349**，所以 repo 預設的 2048
**會截斷最長的那頁**（transformers 自己也會警告 `2349 > 2048`），要提高到 3072。

要跑在 legato/venv（有 transformers + LEGATO 的 tokenizer）。
"""
import argparse, json, statistics, subprocess, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # repo root（本檔在 exp1/tools/）
HUM2ABC = ROOT / "humextra/bin/hum2abc"


def kern_to_abc(kern: str) -> str:
    """⚠️ 一定要寫成檔案再餵，hum2abc 的 stdin 路徑是壞的。"""
    with tempfile.NamedTemporaryFile("w", suffix=".krn", delete=False) as f:
        f.write(kern if kern.endswith("\n") else kern + "\n")
        path = f.name
    r = subprocess.run([str(HUM2ABC), path], capture_output=True, text=True)
    if r.returncode != 0 or len(r.stdout) < 200:
        raise RuntimeError(r.stderr.split("\n")[0] or "hum2abc 回傳空輸出")
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--tokenizer", default="guangyangmusic/legato")
    ap.add_argument("--out", default="data/phase1_page/abc_gt.json")
    args = ap.parse_args()

    from transformers import AutoProcessor
    proc = AutoProcessor.from_pretrained(args.tokenizer)
    tok = getattr(proc, "tokenizer", proc)

    samples = json.load(open(args.test_set, encoding="utf8"))["samples"]
    rows, fails = [], []
    for s in samples:
        try:
            abc = kern_to_abc(s["kern"])
        except RuntimeError as e:
            fails.append({"id": s["id"], "error": str(e)})
            continue
        rows.append({"id": s["id"], "abc": abc, "abc_chars": len(abc),
                     "abc_tokens": len(tok(abc)["input_ids"])})

    print(f"hum2abc：{len(rows)} 成功 / {len(fails)} 失敗（共 {len(samples)} 頁）")
    for f in fails:
        print("   ✗", f["id"], f["error"])
    t = sorted(r["abc_tokens"] for r in rows)
    print(f"\nABC GT token：min {t[0]}  median {statistics.median(t):.0f}  "
          f"p90 {t[int(.9*len(t))]}  max {t[-1]}")
    for cap in (2048, 3072, 4096):
        over = sum(1 for x in t if x > cap)
        print(f"  上限 {cap:5d} → 截斷 {over}/{len(t)} 頁 GT")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"tool": "humextra/bin/hum2abc", "n": len(rows), "failed": fails,
               "token_stats": {"min": t[0], "median": statistics.median(t), "max": t[-1]},
               "samples": rows}, open(args.out, "w"), ensure_ascii=False)
    print(f"\n寫到 {args.out}")


if __name__ == "__main__":
    main()
