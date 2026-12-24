"""Stage 4：自動指標（musicdiff 5.2 的 OMR-NED＋結構檢查）。計畫見 實驗二_stage4_plan.md。

兩種 parser 方案（指標的 parser 本身就是受測工具的一部分，所以兩種都算、由分析標出循環）：
    C   converter21.register()（musicdiff 預設會註冊的那一套；2026-10-17 起為主，見 實驗二_stage4_plan.md）
    M   music21 內建的 Humdrum／ABC／MusicXML parser（spec 原訂；實測會讀錯合格的 ABC 與移調的 kern，改作對照）
converter21.register() 會全域替換 parser，所以每個（item, 方案）都在獨立子程序裡算。

計分對象：
    gt                 100 個 GT 自己比自己（健全檢查：應為 0）
    control:identity   恆等控制＝GT 本身（應為 0）
    control:planted    植入錯誤（應 > 0）
    <工具>             第 4 步渲染成功的 531 個輸出
LMX 輸出先用 olimpic 的 delinearizer（受測工具 olimpic:delinearize）轉回 MusicXML，
和渲染時一樣，要揭露。

musicdiff 遇到 parse 失敗會靜默換成空樂譜（omr_ned = 1.0），所以每個檔案先自己 parse、
確認音符數 > 0；不通過的記為 unparseable_pred／unparseable_gt，不讓它拿到看似正常的分數。
讀出空聲部（沒有任何音符或休止符的 part）的記為 misparsed_pred／misparsed_gt：music21 內建的 ABC reader
會把 ABC 2.1 標準的表頭聲部宣告（`V:1 treble` 後內文再寫 `V:1`）讀成多一個空聲部，鋼琴譜還會把聲部拆成多個 part，
musicdiff 依序配對 part，結果是 omr_ned = 1.0（2026-10-17 發現；GT 與 converter21 方案都沒有這個現象）。
parse 得過、但 musicdiff 建立註解時拋例外的（例如 music21 讀 ABC 的空和弦記號 `" "`，
abc-M/nmd_reelsd-g_056）記為 unscorable_gt／unscorable_pred。GT 端讀不了的 system 在該方案下
整列排除、另外報告（計畫 §2），不算健全檢查失敗。

用法（在 exp2/ 底下）：.venv/bin/python tools/auto_metrics.py [--workers 4]
產出：results/auto_metrics.json（只有數字）；LMX 轉回的 MusicXML 暫存在 data/metrics/（gitignored）
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import EXT, TOOLS, convert  # noqa: E402

PY = EXP2 / ".venv/bin/python"
VARIANTS = ("M", "C")
GT_FORMAT = {"kern-P": "kern", "kern-M": "kern", "musicxml-P": "musicxml",
             "musicxml-M": "musicxml", "abc-M": "abc"}
DETAILS = ("Default", "NoSlurs", "NotesAndRests")    # 主要、與實驗一相同、只看音符


def _detail(name):
    from musicdiff import DetailLevel
    return {"Default": DetailLevel.Default,
            "NoSlurs": DetailLevel.AllObjects & ~DetailLevel.Slurs,
            "NotesAndRests": DetailLevel.NotesAndRests}[name]


def _parse(path, gt):
    """與 musicdiff 相同的呼叫方式；回傳 Score 或錯誤訊息。"""
    import music21 as m21
    try:
        s = m21.converter.parse(path, forceSource=True, acceptSyntaxErrors=not gt)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:300]
    if isinstance(s, m21.stream.Opus):
        s = s.scores[0]
    if not s.recurse().notes:
        return None, "沒有音符"
    empty = sum(1 for part in s.parts if not part.recurse().notesAndRests)
    if empty:      # music21 的 ABC reader 會把表頭的 `V:1` 宣告讀成一個空聲部（xml2abc 風格的 ABC 全中）
        return None, f"misparsed：{len(s.parts)} 個聲部中 {empty} 個是空的"
    return s, None


def _structure(s):
    pitches = Counter(p.midi for n in s.recurse().notes for p in n.pitches)
    measures = max((len(p.getElementsByClass("Measure")) for p in s.parts), default=0)
    return pitches, measures


def worker(variant, pred, gt):
    if variant == "C":
        import converter21
        converter21.register()
    import musicdiff
    ps, perr = _parse(pred, gt=False)
    gs, gerr = _parse(gt, gt=True)
    if gs is None:
        return {"status": ("misparsed_gt" if gerr.startswith("misparsed") else "unparseable_gt"), "why": gerr}
    if ps is None:
        return {"status": ("misparsed_pred" if perr.startswith("misparsed") else "unparseable_pred"), "why": perr}
    from musicdiff.annotation import AnnScore
    for side, s in (("gt", gs), ("pred", ps)):     # musicdiff 自己處理不了的內容（例如空的和弦記號）
        try:
            AnnScore(s, _detail("Default"))
        except Exception as e:
            return {"status": f"unscorable_{side}", "why": f"{type(e).__name__}: {e}"[:300]}
    pp, pm = _structure(ps)
    gp, gm = _structure(gs)
    common = sum((pp & gp).values())
    out = {"status": "ok", "measures_pred": pm, "measures_gt": gm,
           "pitches_pred": sum(pp.values()), "pitches_gt": sum(gp.values()),
           "pitch_f1": 2 * common / (sum(pp.values()) + sum(gp.values())), "detail": {}}
    for d in DETAILS:
        r = musicdiff._diff_omr_ned_metrics(pred, gt, _detail(d))
        if r is None:
            raise RuntimeError(f"musicdiff 回傳 None：{pred} vs {gt}（{d}）")
        out["detail"][d] = {"omr_ned": r.omr_ned, "edit": r.omr_edit_distance,
                            "gt_syms": r.gt_numsyms, "pred_syms": r.pred_numsyms,
                            "edits": dict(sorted(r.edit_distances_dict.items()))}
    return out


def run_job(variant, pred, gt, timeout=300):
    try:
        p = subprocess.run([str(PY), "-I", __file__, "--worker", variant, str(pred), str(gt)],
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    if p.returncode != 0:
        return {"status": "crash", "why": p.stderr.strip()[-300:]}
    return json.loads(p.stdout.strip().splitlines()[-1])


def jobs():
    """(key, pred 檔, gt 檔)；key = 集/工具/sid。"""
    ids = json.load(open(EXP2 / "results/source_ids.json", encoding="utf8"))["ids"]
    rend = json.load(open(EXP2 / "results/renders.json", encoding="utf8"))["renders"]
    key = json.load(open(EXP2 / "results/rating_key.json", encoding="utf8"))
    gt = {(s, sid): EXP2 / "data/sources" / s / f"{sid}.{EXT[f]}"
          for s, f in GT_FORMAT.items() for sid in ids[s]}
    out = [(f"{s}/gt/{sid}", p, p) for (s, sid), p in gt.items()]
    for it in key["items"].values():
        pg = key["pages"][it["page"]]
        g = gt[(pg["set"], pg["sid"])]
        if it["tool"] == "control:identity":
            out.append((f"{pg['set']}/control:identity/{pg['sid']}", g, g))
        elif it["tool"] == "control:planted":
            out.append((f"{pg['set']}/control:planted/{pg['sid']}",
                        EXP2 / "data/controls" / pg["set"] / f"{pg['sid']}.{EXT[GT_FORMAT[pg['set']]]}", g))
    lmx_dir = EXP2 / "data/metrics/lmx"
    lmx_dir.mkdir(parents=True, exist_ok=True)
    for k, v in sorted(rend.items()):
        s, tool, sid = k.split("/", 2)
        if tool == "gt" or v["status"] != "ok":
            continue
        dst = TOOLS[tool].dst
        pred = EXP2 / "data/conversions" / s / tool / f"{sid}.{EXT[dst]}"
        if dst == "lmx":
            xml, meta = convert("olimpic:delinearize", pred.read_text(encoding="utf8"))
            if xml is None:
                raise RuntimeError(f"delinearizer 轉不回 MusicXML：{pred}（{meta['status']}）")
            pred = lmx_dir / f"{sid}.musicxml"
            pred.write_text(xml, encoding="utf8")
        out.append((k, pred, gt[(s, sid)]))
    return sorted(out)


def checks(items):
    """計畫 §3 的健全檢查；GT 自比或恆等控制不為 0 時回傳錯誤。"""
    bad, report = [], {}
    for v, rows in items.items():
        r = Counter()
        for k, rec in rows.items():
            kind = k.split("/")[1]
            if kind in ("gt", "control:identity", "control:planted"):
                if rec["status"] in ("unparseable_gt", "unscorable_gt", "misparsed_gt"):
                    r[f"{kind} GT 指標讀不了"] += 1
                    continue
                ok = rec["status"] == "ok"
                ned = rec["detail"]["Default"]["omr_ned"] if ok else None
                good = ok and (ned > 0 if kind == "control:planted" else ned == 0)
                r[f"{kind} {'通過' if good else '不通過'}"] += 1
                if not good and kind != "control:planted":
                    bad.append(f"{v} {k}: {rec['status']} {ned}")
        report[v] = dict(sorted(r.items()))
    return report, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    js = jobs()
    tasks = [(v, *j) for v in VARIANTS for j in js]
    print(f"{len(js)} 個比較 × {len(VARIANTS)} 個方案 = {len(tasks)} 個子程序", flush=True)
    items = {v: {} for v in VARIANTS}
    with ThreadPoolExecutor(args.workers) as pool:
        for n, ((v, k, *_), res) in enumerate(zip(tasks, pool.map(lambda t: run_job(t[0], t[2], t[3]), tasks)), 1):
            items[v][k] = res
            if n % 100 == 0:
                print(f"  {n}/{len(tasks)}", flush=True)
    report, bad = checks(items)
    for v in VARIANTS:
        print(f"  {v}: {dict(Counter(r['status'] for r in items[v].values()))}  健全檢查 {report[v]}")
    json.dump({"note": "Stage 4 自動指標，由 tools/auto_metrics.py 產生；計畫見 實驗二_stage4_plan.md",
               "versions": {m: version(m) for m in ("musicdiff", "music21", "converter21")},
               "variants": {"M": "music21 內建 parser", "C": "converter21.register()"},
               "details": {"Default": "DetailLevel.Default（AllObjects）", "NoSlurs": "AllObjects & ~Slurs",
                           "NotesAndRests": "DetailLevel.NotesAndRests"},
               "checks": report, "items": items},
              open(EXP2 / "results/auto_metrics.json", "w", encoding="utf8"),
              ensure_ascii=False, indent=1, sort_keys=True)
    print("→ results/auto_metrics.json")
    if bad:
        sys.exit("健全檢查不通過：\n" + "\n".join(bad[:20]))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        print(json.dumps(worker(*sys.argv[2:5])))
    else:
        main()
