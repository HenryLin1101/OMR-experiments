"""Phase 2：SMT++ 對整頁測試集推論（方案 B）。

權重 `PRAIG/smt-fp-grandstaff`——full-page 權重，字元級 bekern（181 tokens）。
方案 B 下整頁是它的原生粒度，所以**不需要任何版面 hack**
（方案 A 要把 region 長條縮放貼進假頁面，實測 CER 差 33 個百分點）。

🔴 **必須先把超過 maxh/maxw 的頁面等比縮小，否則會靜默出錯。**

`config.json` 的 `maxh=2970 / maxw=2100` 是硬上限。`modeling_smt.py:353-356` 用
降採樣率 16 建出 185x131 的 2D positional encoding 網格，而 `modeling_smt.py:43` 是

    def get_pe_by_size(self, h, w):
        return self.pe[:, :h, :w]      # 超界時 Python 切片「靜默回傳較短的張量」

超界**不會**在這裡報錯，要等 `forward` 相加時才炸
`RuntimeError: The size of tensor a (136) must match the size of tensor b (131)`，
錯誤訊息完全看不出是圖太大。測試集有 **14/118 頁**超過上限。

生成長度：**用模型自身的 `maxlen`（4353），不另外設限。**
實測 118 頁的 bekern GT 是 min 466 / median 2038 / max **3330**，4353 涵蓋 100%
且有約 30% 餘裕。跑到上限代表不收斂，不是被截斷。

不收斂與過慢用 **wall-clock timeout** 處理，與 `legato_infer.py` 一致。
⚠️ `predict()` **沒有 KV cache**（`modeling_smt.py:401`），每產生一個 token 就把整段
序列重跑一次，成本隨長度平方成長。GPU 只把常數變小，改善不了複雜度。
"""
import argparse, json, signal, sys, time
from collections import Counter
from pathlib import Path

MAXH, MAXW = 2970, 2100


class _Timeout(Exception):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def fit_page(img, allow_upscale=True):
    """等比縮放**填滿** maxw x maxh（放大也做）。回傳 (圖, 縮放倍率)。

    🔴 **一定要放大小頁面。** 最初版本寫成「只縮不放」，理由是不想放大失真——
    那個判斷是錯的，代價很大。SMT++ 在 2100x2970 尺度的整頁上訓練，
    而 SMB 頁面中位數只有 1244x1637，等於譜線比模型期待的小 40%。

    實測（同一頁、同一模型，只改尺度）：

        sonata01_4  1213x1614  CER 90.4%  →  2100x2794  CER 30.3%
        sonata02_2  1193x1480  CER 89.0%  →  2100x2605  CER 25.8%
        sonata07_4  1217x1637  CER 71.3%  →  2100x2825  CER 35.3%

    5/5 全部改善，中位數 71.3% → 35.3%。整批的旁證：原本 14 個「因為太大而被縮到
    接近 2100」的頁面 CER median 29.2%，其餘 104 個原尺寸的頁面是 84.8%。

    `CLAUDE.md` 的舊 layout pilot 其實早就記過（「縮放置頂於完整 2100x2970 頁面 37%」
    vs「原樣長條 70%」），只是當時沒把那條教訓套用到整頁。

    `allow_upscale=False` 保留舊行為，供 ablation 對照。
    """
    w, h = img.size
    s = min(MAXW / w, MAXH / h)
    if not allow_upscale:
        s = min(s, 1.0)
    if s == 1.0:
        return img, 1.0
    from PIL import Image
    return img.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS), s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--smt", default="../SMT")
    ap.add_argument("--model", default="PRAIG/smt-fp-grandstaff")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--timeout", type=int, default=3600,
                    help="每頁的 wall-clock 上限（秒）。predict() 是 O(n^2) 且無 KV cache，"
                         "整頁在 CPU 上約 30 分鐘，GPU 上仍慢")
    ap.add_argument("--out", default="data/phase2/smt.json")
    ap.add_argument("--limit", type=int, default=0,
                    help="只跑前 N 頁，0 = 全部。用於試跑")
    ap.add_argument("--no-upscale", action="store_true",
                    help="只縮不放（舊行為）。供 ablation 對照，正式跑不要開")
    args = ap.parse_args()

    import numpy as np
    import torch
    from PIL import Image
    sys.path.insert(0, str(Path(args.smt).resolve()))
    from smt_model import SMTModelForCausalLM
    from data_augmentation.data_augmentation import convert_img_to_tensor
    from utils import parse_kern

    def gt_of(sample):
        """SMB ekern → bekern → 還原成可比對文字。

        表頭長度隨聲部數變（2/4/6/8），**不能照抄 data.py:57 寫死的 [4:]**。
        """
        toks = parse_kern(sample["ekern"], krn_format="bekern")
        toks = toks[toks.index("<b>") + 1:]
        return "".join(toks).replace("<t>", "\t").replace("<b>", "\n").replace("<s>", " ")

    root = Path(args.test_set).parent
    samples = json.load(open(args.test_set, encoding="utf8"))["samples"]
    if args.limit:
        samples = samples[:args.limit]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if out.exists():
        done = {r["id"]: r for r in json.load(open(out, encoding="utf8"))["predictions"]}
        print(f"續跑：已完成 {len(done)}/{len(samples)}", flush=True)

    print(f"載入 {args.model} …", flush=True)
    model = SMTModelForCausalLM.from_pretrained(args.model).to(args.device).eval()
    signal.signal(signal.SIGALRM, _alarm)

    records = list(done.values())
    for i, s in enumerate(samples, 1):
        if s["id"] in done:
            continue
        img, scale = fit_page(Image.open(root / s["page_image"]).convert("RGB"),
                              allow_upscale=not args.no_upscale)
        t0, status = time.time(), "ok"
        signal.alarm(args.timeout)
        try:
            with torch.no_grad():
                pred, _ = model.predict(
                    convert_img_to_tensor(np.array(img)).unsqueeze(0).to(args.device),
                    convert_to_str=True)
            if len(pred) >= model.maxlen - 1:
                status = "truncated"          # 生到 maxlen 沒吐 <eos> —— 不收斂
        except _Timeout:
            pred, status = [], "timeout"      # 保留空輸出並計分，不丟棄
        finally:
            signal.alarm(0)
        hyp = "".join(pred).replace("<t>", "\t").replace("<b>", "\n").replace("<s>", " ")
        el = time.time() - t0
        records.append({"id": s["id"], "bekern": hyp, "gt": gt_of(s), "seconds": el,
                        "status": status, "input_size": list(img.size), "scale": scale,
                        "resized": scale != 1.0,
                        "n_tokens": len(pred)})
        print(f"  {i}/{len(samples)} {s['id'][:44]:44s} {img.size[0]}x{img.size[1]}"
              f" x{scale:.2f} {el:7.1f}s {len(pred):5d} tok  {status}", flush=True)
        json.dump({"model": args.model, "design": "方案 B：整頁輸入",
                   "maxlen": model.maxlen, "timeout_s": args.timeout,
                   "predictions": records}, open(out, "w"), ensure_ascii=False)

    c = Counter(r["status"] for r in records)
    nr = sum(r["resized"] for r in records)
    print(f"\n{len(records)} 頁完成 → {out}")
    print(f"狀態：{dict(c)}   縮放過的頁：{nr}")


if __name__ == "__main__":
    main()
