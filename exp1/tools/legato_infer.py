"""Phase 2：LEGATO 對整頁測試集推論（方案 B）。

生成參數沿用 repo 的 `scripts/inference.py`（`num_beams=10`、`repetition_penalty=1.1`），
**只改一個**：`max_length` 從 2048 提高到 **3072**。

為什麼是提高而不是降低——實測 118 頁的 GT 經 `hum2abc` 轉成 ABC 後，
用 LEGATO 自己的 tokenizer 數：

    min 414 / median 1284 / p90 1666 / **max 2348**

**2048 會截斷測試集中最長的那頁 GT**（0.9%），3072 涵蓋 100% 且有約 30% 餘裕。
上限來自測試集的**整體分布**而非個別樣本，所以不是推論時洩漏答案長度。

repetition collapse 用 **wall-clock timeout** 處理，不用長度上限處理：

- pilot 有 3/8 崩壞，崩壞樣本會一路生到上限（CPU 上最長 51 分鐘）
- timeout 是**計算預算**不是建模選擇，沒有方法論問題，揭露即可
- ⚠️ **不要用「偵測重複」提早中止**——音樂本來就有反覆段落，會誤判真實的反覆

🔴 **崩壞與逾時的樣本一律保留並計分，絕不丟棄。**
丟掉等於把 LEGATO 最差的案例移除，會系統性灌高它的分數。崩壞率本身就是一個發現。
輸出的 `status` 欄位標記 ok / truncated / timeout，供論文報告失敗率。
"""
import argparse, json, signal, sys, time
from pathlib import Path


class _Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--model", default="guangyangmusic/legato")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--fp16", action="store_true")
    ap.add_argument("--beam-size", type=int, default=10,
                    help="repo 預設 10。改它等於引入另一個變因，除非時間真的撐不住，否則不要動")
    ap.add_argument("--max-length", type=int, default=3072,
                    help="見模組 docstring。repo 預設 2048 會截斷本測試集最長的 GT")
    ap.add_argument("--timeout", type=int, default=600,
                    help="每頁的 wall-clock 上限（秒）。逾時標記為 timeout 但仍保留輸出")
    ap.add_argument("--out", default="data/phase2/legato.json")
    ap.add_argument("--limit", type=int, default=0,
                    help="只跑前 N 頁，0 = 全部。用於試跑")
    args = ap.parse_args()

    import torch
    from PIL import Image
    from transformers import AutoProcessor, GenerationConfig
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "legato"))
    from legato.models import LegatoModel

    root = Path(args.test_set).parent
    samples = json.load(open(args.test_set, encoding="utf8"))["samples"]
    if args.limit:
        samples = samples[:args.limit]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if out.exists():                       # 續跑：SMT++/LEGATO 都可能跑好幾小時
        done = {r["id"]: r for r in json.load(open(out, encoding="utf8"))["predictions"]}
        print(f"續跑：已完成 {len(done)}/{len(samples)}", flush=True)

    print(f"載入 {args.model} …", flush=True)
    model = LegatoModel.from_pretrained(
        args.model, torch_dtype=torch.float16 if args.fp16 else None).to(args.device).eval()
    processor = AutoProcessor.from_pretrained(args.model)
    gen = GenerationConfig(max_length=args.max_length, num_beams=args.beam_size,
                           repetition_penalty=1.1)
    tok = getattr(processor, "tokenizer", processor)
    signal.signal(signal.SIGALRM, _alarm)

    records = list(done.values())
    for i, s in enumerate(samples, 1):
        if s["id"] in done:
            continue
        img = Image.open(root / s["page_image"]).convert("RGB")
        inputs = processor(images=img, return_tensors="pt").to(args.device)
        t0, status = time.time(), "ok"
        signal.alarm(args.timeout)
        try:
            with torch.no_grad():
                ids = model.generate(**inputs, generation_config=gen, use_model_defaults=False)
            abc = tok.decode(ids[0], skip_special_tokens=True)
            if len(ids[0]) >= args.max_length - 1:
                status = "truncated"        # 生到上限沒吐 eos —— 多半是 repetition collapse
        except _Timeout:
            abc, status = "", "timeout"     # 保留空輸出並計分，不丟棄
        finally:
            signal.alarm(0)
        el = time.time() - t0
        records.append({"id": s["id"], "abc": abc, "seconds": el, "status": status,
                        "abc_chars": len(abc), "gt_kern_chars": len(s["kern"])})
        print(f"  {i}/{len(samples)} {s['id'][:48]:48s} {el:7.1f}s  "
              f"ABC {len(abc):6d} 字元  {status}", flush=True)
        json.dump({"model": args.model, "design": "方案 B：整頁輸入",
                   "generation": {"max_length": args.max_length, "num_beams": args.beam_size,
                                  "repetition_penalty": 1.1, "timeout_s": args.timeout},
                   "predictions": records}, open(out, "w"), ensure_ascii=False)

    n = len(records)
    from collections import Counter
    c = Counter(r["status"] for r in records)
    print(f"\n{n} 頁完成 → {out}")
    print(f"狀態：{dict(c)}  失敗率 {(n - c['ok']) / n * 100:.1f}%（⚠️ 這些**必須**計分，不可丟棄）")


if __name__ == "__main__":
    main()
