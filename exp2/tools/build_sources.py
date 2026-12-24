"""W1 Step 2：建立來源集——每個樣本是「原始樂譜圖 + 正確編碼（GT）」的配對。

    kern-P      SMB 鋼琴譜 region，從實驗一 v1 測試集（120 個 region、120 首曲子）再抽
    kern-M      SMB 單聲部 region，只取純單旋律（見 is_melody），每個曲目至多 2 個
    musicxml-P  OLiMPiC scanned test 的 system；同一批 system 也是 lmx-P（.lmx 同時存在）

（MusicXML-M、ABC-P、ABC-M 要先確認資料下載與授權，尚未納入。）

抽樣：每集 20 個、每首曲子至多 1 個（kern-M 曲目不夠，至多 2 個；seed 固定）。GT 必須本身合格，否則工具轉失敗會變成冤案：
- kern：spine 欄數要合規——用實驗一的 normalize_kern 檢查，**需要修補的直接排除，不修**；
  還要 Verovio（kern 的原生渲染器）載入得了。
- SMB 只取 rotation = 0 的 region（與實驗一相同），避免裁切切到音符。

用法（在 exp2/ 底下）：.venv/bin/python tools/build_sources.py
產出：
    data/sources/<集>/<id>.{krn,musicxml,lmx} + <id>.png   （gitignored；SMB 衍生資料不可散布）
    data/sources/sources.json                              （完整中繼資料，含 GT）
    results/source_ids.json                                （只有 id，可版控、供重現）
"""
import argparse
import importlib.util
import json
import random
import re
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download
from PIL import Image

EXP2 = Path(__file__).resolve().parents[1]
ROOT = EXP2.parent
sys.path.insert(0, str(EXP2))
from tools.render import render_abc, render_musicxml  # noqa: E402

# 實驗一的 spine 欄數檢查。兩個實驗的程式資料夾都叫 tools，放進 sys.path 會互相遮蔽，所以用路徑載入
_spec = importlib.util.spec_from_file_location("exp1_normalize_kern",
                                               ROOT / "exp1/tools/normalize_kern.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
normalize_kern = _mod.normalize_kern

SMB = "PRAIG/SMB"
OLIMPIC = ROOT / "olimpic-icdar24/datasets/scanned"


def kern_ok(kern):
    """GT 合格：spine 欄數不需修補、Verovio 載入得了。回傳 (是否合格, 原因)。"""
    try:
        _, fixes = normalize_kern(kern)
    except ValueError as e:
        return False, f"spine 欄數不合規：{e}"[:120]
    if fixes:
        return False, f"spine 欄數不合規（{len(fixes)} 行需補欄）"
    import verovio
    verovio.enableLog(verovio.LOG_OFF)
    tk = verovio.toolkit()
    loaded, err = _capture_fd2(lambda: tk.loadData(kern) and tk.getPageCount() >= 1)
    if not loaded:
        return False, "Verovio 無法載入"
    # Verovio 內部的 humlib 發現節奏加總不對時只印到 stderr、照樣載入，畫出來可能是錯的
    if "Inconsistent rhythm" in err:
        return False, "節奏加總不一致（humlib：Inconsistent rhythm analysis）"
    return True, ""


def _capture_fd2(fn):
    """執行 fn，並攔下這段期間 C++ 直接寫到 fd 2 的訊息（Python 的 sys.stderr 攔不到）。"""
    import os
    import tempfile
    sys.stderr.flush()
    saved = os.dup(2)
    with tempfile.TemporaryFile() as tmp:
        os.dup2(tmp.fileno(), 2)
        try:
            result = fn()
        finally:
            os.dup2(saved, 2)
            os.close(saved)
        tmp.seek(0)
        return result, tmp.read().decode("utf8", "replace")


def per_piece(items, key, n, rng, max_per=1):
    """依曲目分層抽 n 個：先每首各取 1 個，不夠再各取第 2 個……至多 max_per 個。"""
    by_piece = {}
    for it in items:
        by_piece.setdefault(key(it), []).append(it)
    pieces = sorted(by_piece)
    rng.shuffle(pieces)
    pools = []
    for p in pieces:
        pool = by_piece[p][:]
        rng.shuffle(pool)
        pools.append(pool)
    picked = []
    for k in range(max_per):
        for pool in pools:
            if len(pool) > k:
                picked.append(pool[k])
                if len(picked) == n:
                    return picked
    return picked


def is_melody(kern):
    """純單旋律：沒有和弦（資料 token 內有空白）、沒有 spine 分裂。

    SMB 的「Monophonic」其實是鋼琴譜的單手聲部：173 個可用 region 中
    113 個有和弦、58 個有 spine 分裂，所以要另外過濾。
    """
    data = [l for l in kern.split("\n") if l and not l.startswith(("*", "=", "!"))]
    return "*^" not in kern and not any(" " in l for l in data)


def mono_piece(original_score):
    """SMB 單聲部的 original_score 是「頁」（例如 ..._KV_533_116_right_hand.png），
    要還原成曲目：拿掉左右手，KV 編號的曲子再拿掉頁碼。sonataNN_M 的 M 是樂章，保留。"""
    p = re.sub(r"_(left|right)_hand\.png$", "", original_score)
    return re.sub(r"(_KV_\d+)_\d+$", r"\1", p)


def crop_region(pg, region):
    """與實驗一 build_smb_testset.crop 相同：bbox 是百分比，以 PNG 自身尺寸換算。"""
    img = Image.open(hf_hub_download(SMB, pg["file_name"], repo_type="dataset")).convert("RGB")
    W, H = img.size
    if (W, H) != (pg["original_width"], pg["original_height"]):
        raise ValueError(f"{pg['file_name']}: PNG {W}x{H} 與 metadata 不符")
    b = region["bbox"]
    box = (round(b["x"] / 100 * W), round(b["y"] / 100 * H),
           round((b["x"] + b["width"]) / 100 * W), round((b["y"] + b["height"]) / 100 * H))
    return img.crop(box)


def build_kern_p(n, rng, out):
    """沿用實驗一 v1（已是 Pianoform、rotation = 0、每首曲子 1 個 region、已裁好圖）。"""
    v1 = ROOT / "exp1/data/phase1"
    samples = json.load(open(v1 / "test_set.json", encoding="utf8"))["samples"]
    good, dropped = [], []
    for s in samples:
        ok, why = kern_ok(s["kern"])
        (good if ok else dropped).append(s if ok else (s["id"], why))
    rows = []
    for s in per_piece(good, lambda s: s["original_score"], n, rng):
        (out / f"{s['id']}.krn").write_text(s["kern"], encoding="utf8")
        shutil.copy(v1 / s["image"], out / f"{s['id']}.png")
        rows.append({"id": s["id"], "piece": s["original_score"], "format": "kern"})
    return rows, len(samples), dropped


def build_kern_m(n, rng, out):
    meta = hf_hub_download(SMB, "metadata.jsonl", repo_type="dataset")
    cands = []
    for line in open(meta, encoding="utf8"):
        pg = json.loads(line)
        if pg["page_texture"] != "Monophonic":
            continue
        for i, r in enumerate(pg["regions"]):
            rot = abs(((r["bbox"].get("rotation", 0.0) + 180) % 360) - 180)
            if r.get("kern") and rot < 1e-6 and is_melody(r["kern"]):
                cands.append((pg, i, r))
    good, dropped = [], []
    for c in cands:
        ok, why = kern_ok(c[2]["kern"])
        sid = f"{c[0]['file_name'].rsplit('.', 1)[0].replace('/', '_')}__r{c[1]}"
        (good if ok else dropped).append(c if ok else (sid, why))
    rows = []
    for pg, i, r in per_piece(good, lambda c: mono_piece(c[0]["original_score"]), n, rng, max_per=2):
        sid = f"{pg['file_name'].rsplit('.', 1)[0].replace('/', '_')}__r{i}"
        (out / f"{sid}.krn").write_text(r["kern"], encoding="utf8")
        crop_region(pg, r).save(out / f"{sid}.png")
        rows.append({"id": sid, "piece": mono_piece(pg["original_score"]), "format": "kern"})
    return rows, len(cands), dropped


def build_musicxml_p(n, rng, out):
    """OLiMPiC scanned test。同一個 system 的 .lmx 一併複製，給 lmx-P 用。

    GT 合格：MuseScore（MusicXML 的原生渲染器）畫得出來。依抽樣順序檢查，不合格就換下一首。
    """
    ids = [l.strip() for l in open(OLIMPIC / "samples.test.txt") if l.strip()]
    ordered = per_piece(ids, lambda s: s.split("/")[1], len(ids), rng)
    rows, dropped = [], []
    for s in ordered:
        sid = s.replace("samples/", "").replace("/", "_")
        ok, why = render_musicxml(OLIMPIC / f"{s}.musicxml", out / f"{sid}.gt-render.png")
        if not ok:
            dropped.append((sid, why))
            continue
        for ext in ("musicxml", "lmx", "png"):
            shutil.copy(OLIMPIC / f"{s}.{ext}", out / f"{sid}.{ext}")
        rows.append({"id": sid, "piece": s.split("/")[1], "format": "musicxml+lmx"})
        if len(rows) == n:
            break
    return rows, len(ids), dropped


NMD = EXP2 / "data/nmd/dl"      # Nottingham Music Database（ABC 版），不含 Ashover 集


def nmd_tunes():
    """拆出每首曲子：(檔名, X 編號, 全文)。"""
    for f in sorted(NMD.glob("*.txt")):
        chunks = re.split(r"\n(?=X:)", f.read_text(encoding="latin-1"))
        for c in chunks:
            m = re.match(r"X:\s*(\d+)", c)
            if m:
                yield f.stem, int(m.group(1)), c.strip() + "\n"


def abc_excerpt(tune):
    """表頭 + 第一行旋律（約 4 小節，與 SMB 一個 region 相當），在原文的行邊界切開、不改內容。

    行尾的 `\\` 是續行，要連下一行一起取。回傳 None 表示找不到旋律行。
    """
    out, in_music = [], False
    for line in tune.split("\n"):
        is_field = re.match(r"^[A-Za-z]:", line) or line.startswith("%") or not line.strip()
        if in_music and is_field:
            break
        out.append(line)
        if not is_field:
            in_music = True
            if not line.rstrip().endswith("\\"):
                break
    return "\n".join(out) + "\n" if in_music else None


def build_abc_m(n, rng, out):
    tunes = [(f, x, ex) for f, x, t in nmd_tunes() if (ex := abc_excerpt(t))]
    rng.shuffle(tunes)
    rows, dropped = [], []
    for f, x, ex in tunes:
        sid = f"nmd_{f}_{x:03d}"
        ok, why = render_abc(ex, out / f"{sid}.png", strict=True)   # GT 必須乾淨
        if not ok:
            dropped.append((sid, f"abcm2ps 無法正常渲染：{why}"))
            continue
        (out / f"{sid}.abc").write_text(ex, encoding="utf8")
        rows.append({"id": sid, "piece": f"{f}/{x}", "format": "abc"})
        if len(rows) == n:
            break
    return rows, len(tunes), dropped


PDMX = EXP2 / "data/pdmx"       # mxl.tar.gz 與作者提供的子集清單（subset_paths/）
PDMX_POOL = 4000                # 先隨機挑這麼多首再逐首檢查；單聲部只佔一小部分


def mono_xml(root):
    """純單旋律、無歌詞：1 個 part、1 個譜表、單一聲部、沒有和弦、不是打擊樂或 TAB。"""
    parts = root.findall("part")
    if len(parts) != 1:
        return False
    part = parts[0]
    if any((s.text or "1").strip() != "1" for s in part.iter("staves")):
        return False
    if any(part.find(f".//{t}") is not None for t in ("chord", "backup", "lyric")):
        return False
    if len({(v.text or "").strip() for v in part.iter("voice")}) > 1:
        return False
    if any((c.findtext("sign") or "") in ("percussion", "TAB") for c in part.iter("clef")):
        return False
    return sum(1 for n in part.iter("note") if n.find("rest") is None) >= 8


_SPANNERS = ("slur", "tied", "wedge", "octave-shift", "dashes", "bracket", "pedal")


def xml_excerpt(root, n_measures=4):
    """取前 n 小節（第一小節是弱起時多取 1 小節），刪掉其後的小節。

    切點處若有沒結束的連結線、圓滑線、漸強等跨小節記號，回傳 None（換下一首），
    避免 GT 本身就帶著懸空的記號。
    """
    part = root.find("part")
    measures = part.findall("measure")
    keep = n_measures + (1 if measures and measures[0].get("implicit") == "yes" else 0)
    if len(measures) < keep:
        return None
    for m in measures[keep:]:
        part.remove(m)
    for tag in _SPANNERS:
        types = [e.get("type") for e in part.iter(tag)]
        if sum(t == "stop" for t in types) != sum(t not in ("stop", "continue", "change") for t in types):
            return None
    return root


def _mxl_xml(data):
    """mxl（zip）裡的主 MusicXML：照 META-INF/container.xml 的 rootfile，沒有就取第一個 .xml。"""
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        main = None
        if "META-INF/container.xml" in names:
            rf = ET.fromstring(z.read("META-INF/container.xml")).find(".//{*}rootfile")
            main = rf.get("full-path") if rf is not None else None
        main = main or next(n for n in names if n.endswith(".xml") and not n.startswith("META-INF"))
        return z.read(main)


def build_musicxml_m(n, rng, out):
    import tarfile
    import xml.etree.ElementTree as ET
    sub = PDMX / "subset_paths/subset_paths"
    stem = lambda p: Path(p.strip()).stem  # noqa: E731
    ids = sorted({stem(l) for l in open(sub / "no_license_conflict.txt")}
                 & {stem(l) for l in open(sub / "deduplicated.txt")})
    rng.shuffle(ids)
    order = {sid: k for k, sid in enumerate(ids[:PDMX_POOL])}
    found = {}
    with tarfile.open(PDMX / "dl/mxl.tar.gz", "r|gz") as tar:      # 串流讀取，不解壓到磁碟
        for m in tar:
            sid = Path(m.name).stem
            if m.isfile() and m.name.endswith(".mxl") and sid in order:
                try:
                    root = ET.fromstring(_mxl_xml(tar.extractfile(m).read()))
                except Exception:
                    continue
                if root.tag == "score-partwise" and mono_xml(root):
                    found[sid] = root
    rows, dropped = [], []
    for sid in sorted(found, key=order.get):
        root = xml_excerpt(found[sid])
        if root is None:
            dropped.append((sid, "切點處有懸空的跨小節記號，或小節不足"))
            continue
        path = out / f"pdmx_{sid}.musicxml"
        path.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
        ok, why = render_musicxml(path, out / f"pdmx_{sid}.png")   # 原圖 = MuseScore 畫的
        if not ok:
            path.unlink()
            dropped.append((sid, why))
            continue
        rows.append({"id": f"pdmx_{sid}", "piece": sid, "format": "musicxml"})
        if len(rows) == n:
            break
    return rows, len(ids), dropped


BUILDERS = {"kern-P": build_kern_p, "kern-M": build_kern_m, "musicxml-P": build_musicxml_p,
            "musicxml-M": build_musicxml_m, "abc-M": build_abc_m}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261009)
    ap.add_argument("--sets", default=",".join(BUILDERS))
    args = ap.parse_args()

    root = EXP2 / "data/sources"
    meta_path = root / "sources.json"
    meta = json.load(open(meta_path, encoding="utf8")) if meta_path.exists() else {}
    for name in args.sets.split(","):
        out = root / name
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        rows, n_cand, dropped = BUILDERS[name](args.n, random.Random(f"{args.seed}:{name}"), out)
        meta[name] = {"n": len(rows), "candidates": n_cand, "seed": args.seed,
                      "dropped_invalid_gt": dropped, "samples": rows}
        print(f"{name:11s} 候選 {n_cand:4d}  GT 不合格排除 {len(dropped):3d}  抽出 {len(rows)}"
              f"（來自 {len({r['piece'] for r in rows})} 首曲子）", flush=True)
        for sid, why in dropped[:5]:
            print(f"    ✗ {sid[:60]}  {why}")
    json.dump(meta, open(meta_path, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    ids = {k: [r["id"] for r in v["samples"]] for k, v in meta.items()}
    json.dump({"seed": args.seed, "ids": ids},
              open(EXP2 / "results/source_ids.json", "w", encoding="utf8"),
              ensure_ascii=False, indent=1)
    print("→ data/sources/、results/source_ids.json")


if __name__ == "__main__":
    main()
