"""Phase 3：把三個模型的預測與 GT 都轉成各輪需要的表示法，並產出轉換誤差報告。

四輪各用一種 representation，每個模型只有一種原生輸出，所以要互轉：

    Round 1  MusicXML   GT: kern→XML   SMT++: kern→XML   Zeus: 原生*   LEGATO: ABC→XML
    Round 2  kern       GT: 原生       SMT++: 原生       Zeus: LMX→XML→kern   LEGATO: ABC→XML→kern
    Round 3  ABC        GT: kern→ABC   SMT++: kern→ABC   Zeus: LMX→XML→kern→ABC   LEGATO: 原生

    * Zeus 的 LMX 要經 delinearizer 才是 MusicXML，但那是 olimpic 官方的無損互轉，
      不是「轉換」意義上的有損步驟。

**手數不對等是這個實驗的固有性質，不是缺陷**——它正是「MusicXML 系工具鏈比 kern/ABC
成熟」這個 finding 的具體形式。報告時每條路徑都要標明手數。

產出：
    data/phase3/round{1,2,3}/{gt,smt,zeus,legato}/<id>.{musicxml,krn,abc}
    results/phase3_conversion_report.json   —— 純統計，可版控
"""
import argparse, json, sys
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET

ROUNDS = {
    1: ("musicxml", {"gt": ("kern_to_musicxml", 1), "smt": ("kern_to_musicxml", 1),
                     "zeus": ("lmx_to_musicxml", 1), "legato": ("abc_to_musicxml", 1)}),
    2: ("krn", {"gt": ("native", 0), "smt": ("native", 0),
                "zeus": ("lmx_to_kern", 2), "legato": ("abc_to_kern", 2)}),
    3: ("abc", {"gt": ("kern_to_abc_via_xml", 2), "smt": ("kern_to_abc_via_xml", 2),
                "zeus": ("lmx_to_abc_via_xml", 2), "legato": ("native", 0)}),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default="data/phase1_page/test_set.json")
    ap.add_argument("--phase2", default="data/phase2")
    ap.add_argument("--out", default="data/phase3")
    ap.add_argument("--report", default="results/phase3_conversion_report.json")
    ap.add_argument("--rounds", default="1,2,3")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools import convert as C
    from tools.strip_slurs import strip_abc_slurs

    ts = {s["id"]: s for s in json.load(open(args.test_set, encoding="utf8"))["samples"]}
    p2 = Path(args.phase2)
    preds = {m: {r["id"]: r for r in json.load(open(p2 / f"{m}.json", encoding="utf8"))["predictions"]}
             for m in ("smt", "zeus", "legato")}
    ids = sorted(ts)

    def source(model, i):
        if model == "gt":
            return ts[i]["kern"]
        field = {"smt": "bekern", "zeus": "lmx", "legato": "abc"}[model]
        raw = preds[model][i][field]
        if model == "smt":
            # 🐛 SMT++ 的輸出**不含 `**kern` 表頭**（tokenizer 與 gt_of() 都把它切掉了）。
            #    少了它，下游一律讀不到 spine 型別：music21 拋例外，
            #    musicdiff 更糟——它**靜默解析成空樂譜**，於是 Round 2 的 OMR-NED
            #    117/118 頁都是滿分錯誤 100%，看起來像模型完全不會，實際是格式問題。
            from tools.repair_kern import add_header
            raw = add_header(raw)
        return raw

    # 合併既有報告，只更新這次跑的輪次——之前直接覆寫，用 --rounds 2 重跑一次
    # 就把 round1、round3 的紀錄弄丟了（fbfdec8 commit 進去的報告只剩 round2）
    rp = Path(args.report)
    report = json.load(open(rp, encoding="utf8")) if rp.exists() else {}
    for rnd in [int(x) for x in args.rounds.split(",")]:
        ext, plan = ROUNDS[rnd]
        report[f"round{rnd}"] = {"representation": ext, "models": {}}
        stats_slur = Counter()
        for model, (fn_name, hops) in plan.items():
            d = Path(args.out) / f"round{rnd}" / model
            d.mkdir(parents=True, exist_ok=True)
            stats = Counter()
            for i in ids:
                src = source(model, i)
                if fn_name == "native":
                    out, meta = src, {"path": "native"}
                else:
                    fn = getattr(C, fn_name)
                    try:
                        gt_flag = model == "gt" and fn_name in ("kern_to_musicxml",
                                                              "kern_to_abc_via_xml")
                        out, meta = fn(src, False) if gt_flag else fn(src)
                    except Exception as e:
                        out, meta = None, {"path": f"exception:{type(e).__name__}"}
                stats[meta["path"]] += 1
                if out is None:
                    continue
                text = ET.tostring(out, encoding="unicode") if isinstance(out, ET.Element) else out
                if ext == "abc":
                    # 四輪一律不評估圓滑線——GT 側 kern→MusicXML 必定掉光，
                    # 不剪的話 Zeus 與 LEGATO 每個**正確的**圓滑線都變成多餘插入。
                    # 見 tools/strip_slurs.py 與 Round 1 的 prune_slurs。
                    text, n_slur = strip_abc_slurs(text)
                    stats_slur[model] += n_slur
                (d / f"{i}.{ext}").write_text(text, encoding="utf8")
            ok = sum(v for k, v in stats.items() if not k.startswith("failed")
                     and not k.startswith("exception"))
            report[f"round{rnd}"]["models"][model] = {
                "tool": fn_name, "hops": hops, "n": len(ids), "ok": ok,
                "ok_pct": round(ok / len(ids) * 100, 1), "paths": dict(stats),
                **({"slur_marks_stripped": stats_slur[model]} if ext == "abc" else {})}
            print(f"  Round {rnd} {model:7s} {fn_name:20s} {hops} 手  {ok}/{len(ids)}"
                  f"（{ok/len(ids)*100:.0f}%）", flush=True)

    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    json.dump(report, open(args.report, "w"), ensure_ascii=False, indent=2)
    print(f"\n報告 → {args.report}")


if __name__ == "__main__":
    main()
