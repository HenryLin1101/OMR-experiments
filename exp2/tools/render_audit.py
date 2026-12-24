"""渲染器稽核（2026-10-18）：人工看的是渲染圖，扣分可能來自渲染器沒畫出檔案裡的內容。

檢查三個渲染器，找出「檔案裡有、圖上沒有」的內容，再依規則列出可能被誤扣的 item（候選）：
    Verovio（kern）   各 spine 類型會不會畫；kern 文字裡的各類記號數 vs Verovio 讀進後的 MEI（SVG 由此畫出）
    MuseScore（MusicXML／LMX）  讀入再匯出 MusicXML，比對各類記號數
    abcm2ps（ABC）    沒有內部模型可比，只能看渲染時的警告（renders.json）
候選由使用者看圖判斷（results/render_review.json）；判斷為「只差在渲染器那一處」的，analyze.py 改成 5 分。

用法（在 exp2/ 底下）：.venv/bin/python tools/render_audit.py   （約 3 分鐘，MuseScore 佔大部分）
產出：results/render_audit.json（只有數字與 key，不含樂譜內容）
"""
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import EXT, TOOLS  # noqa: E402
from tools.render import MSCORE, OLIMPIC, strip_metadata  # noqa: E402

RES = EXP2 / "results"
MEI = "{http://www.music-encoding.org/ns/mei}"
GT_FORMAT = {"kern-P": "kern", "kern-M": "kern", "musicxml-P": "musicxml", "musicxml-M": "musicxml", "abc-M": "abc"}
# 以事件（token；和弦算一個）為單位的記號：kern 字元 → MEI @artic 值或元素名
EVENT_SIGNS = {"staccato": ("'", "stacc"), "staccatissimo": ("`", "stacciss"), "accent": ("^", "acc"),
               "tenuto": ("~", "ten"), "fermata": (";", "fermata"), "trill": ("tT", "trill"),
               "mordent": ("mMwW", "mordent"), "turn": ("S$", "turn"), "arpeggio": (":", "arpeg"),
               "grace": ("qQ", "grace")}
HARM_SPINES = ("**harm", "**mxhm", "**harte")


def source(key):
    s, tool, sid = key.split("/", 2)
    if tool == "gt":
        return GT_FORMAT[s], EXP2 / "data/sources" / s / f"{sid}.{EXT[GT_FORMAT[s]]}"
    dst = TOOLS[tool].dst
    return dst, EXP2 / "data/conversions" / s / tool / f"{sid}.{EXT[dst]}"


# ── Verovio（kern）──

def kern_counts(text):
    """kern 文字裡的記號數。追蹤 spine 分岔（*^、*v、*-），只數 **kern 與和弦記號 spine。"""
    lines = text.split("\n")
    hi = next(i for i, l in enumerate(lines) if "**" in l)
    spines = lines[hi][lines[hi].index("**"):].split("\t")
    c = Counter()
    for l in lines[hi + 1:]:
        if not l or l[0] in "!=":
            continue
        f = l.split("\t")
        if l[0] == "*":
            c["tremolo_spine"] += "*tremolo" in f
            new, j = [], 0
            while j < len(f):
                t, ty = f[j], spines[j] if j < len(spines) else "?"
                if t == "*v":
                    while j < len(f) and f[j] == "*v":
                        j += 1
                    new.append(ty)
                    continue
                new += [ty, ty] if t == "*^" else [] if t == "*-" else [t if t.startswith("**") else ty]
                j += 1
            spines = new
            continue
        for t, ty in zip(f, spines):
            if t == ".":
                continue
            if ty in HARM_SPINES:
                c["harm"] += 1
            if ty != "**kern":
                continue
            subs = [s for s in t.split(" ") if re.search(r"[a-gA-Gr]", s) and "yy" not in s]   # yy＝隱形，本來就不畫
            for s in subs:
                c["rest" if "r" in s else "note"] += 1
                c["tie"] += s.count("[") + s.count("_")
                c["slur_start"] += s.count("(")
                c["slur_end"] += s.count(")")
            for name, (chars, _) in EVENT_SIGNS.items():
                pat = r"\^(?!\^)" if name == "accent" else "[" + re.escape(chars) + "]"
                c[name] += any(re.search(pat, s) for s in subs)
    return c


def mei_counts(mei):
    root = ET.fromstring(mei.encode("utf8"))
    c = Counter()
    for e in root.iter():
        tag = e.tag.removeprefix(MEI)
        if tag == "note":
            c["note"] += 1
        elif tag in ("rest", "mRest", "multiRest"):
            c["rest"] += 1
        elif tag in ("tie", "harm"):
            c[tag] += 1
        elif tag == "slur":
            c["slur_start"] += 1
        elif tag in ("fermata", "trill", "mordent", "turn", "arpeg"):
            c[{"arpeg": "arpeggio"}.get(tag, tag)] += 1
    in_chord = {id(n) for ch in root.iter(MEI + "chord") for n in ch.iter(MEI + "note")}
    artic = {v: k for k, (_, v) in EVENT_SIGNS.items() if k in ("staccato", "staccatissimo", "accent", "tenuto")}
    for e in root.iter():
        if e.tag not in (MEI + "note", MEI + "chord", MEI + "rest") or id(e) in in_chord:
            continue
        arts = set((e.get("artic") or "").split()) | {x for a in e.iter(MEI + "artic") for x in (a.get("artic") or "").split()}
        for a in arts & set(artic):
            c[artic[a]] += 1
        c["grace"] += bool(e.get("grace") or any(n.get("grace") for n in e.iter(MEI + "note")))
        c["fermata"] += bool(e.get("fermata"))
    return c


def verovio_kern(keys):
    import verovio
    verovio.enableLog(verovio.LOG_OFF)

    def load(text):
        tk = verovio.toolkit()
        if not tk.loadData(text):
            raise RuntimeError("Verovio 讀不進")
        return mei_counts(tk.getMEI())

    files, spine_types = {}, Counter()
    for k in keys:
        text = strip_metadata(source(k)[1].read_text(encoding="utf8", errors="replace"), "kern")
        hdr = next(l for l in text.split("\n") if "**" in l)
        spine_types.update(set(hdr[hdr.index("**"):].split("\t")))
        kc, mc = kern_counts(text), load(text)
        lost = {t: kc[t] - mc.get(t, 0) for t in kc if t not in ("slur_end", "tremolo_spine") and kc[t] > mc.get(t, 0)}
        files[k] = {"lost": lost, "tremolo_spine": kc["tremolo_spine"] > 0,
                    "unmatched_slurs": abs(kc["slur_start"] - kc["slur_end"])}
    # 每種和弦記號 spine 單獨測：同一份內容只改 spine 名稱，看 Verovio 畫出幾個 <harm>
    probe = "**kern\t{}\n*M4/4\t*\n1c\tC\n=\t=\n*-\t*-\n"
    harm = {s: load(probe.format(s))["harm"] for s in HARM_SPINES}
    return {"spine_types": dict(sorted(spine_types.items())), "harm_spine_drawn": harm, "files": files}


# ── MuseScore（MusicXML／LMX）──

def xml_counts(text):
    root = ET.fromstring(text.encode("utf8"))
    c = Counter()
    for n in root.iter("note"):
        c["rest" if n.find("rest") is not None else "note"] += 1
        for e in n.findall("notations/*"):
            if e.tag in ("articulations", "ornaments", "technical"):
                c.update(f"{e.tag}:{x.tag}" for x in e)
            elif e.tag not in ("slur", "tied") or e.get("type") == "start":
                c[e.tag] += 1
    c.update(f"direction:{x.tag}" for d in root.iter("direction-type") for x in d)
    c.update(t for t in ("harmony",) for _ in root.iter(t))
    return c


def musescore_one(k):
    fmt, path = source(k)
    text = path.read_text(encoding="utf8")
    if fmt == "lmx":
        text = subprocess.run([str(OLIMPIC / ".venv/bin/python"), "-m", "app.linearization", "delinearize", "-"],
                              input=text.encode(), capture_output=True, cwd=OLIMPIC, check=True).stdout.decode()
    text = strip_metadata(text, "musicxml")
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "in.musicxml", Path(d) / "out.musicxml"
        src.write_text(text, encoding="utf8")
        subprocess.run([MSCORE, "-f", "-o", str(out), str(src)], capture_output=True, timeout=120)
        if not out.exists():
            raise RuntimeError(f"MuseScore 沒有匯出：{k}")
        a, b = xml_counts(text), xml_counts(out.read_text(encoding="utf8"))
    return k, {t: a[t] - b.get(t, 0) for t in a if a[t] > b.get(t, 0)}


# ── 候選 ──

def candidates(rend, verovio):
    """依規則列出可能被誤扣的 item；每條規則都附上可檢查的證據。"""
    import converter21
    import music21 as m21
    converter21.register()
    key = json.loads((RES / "rating_key.json").read_text(encoding="utf8"))
    cats = {}
    for f in sorted((RES / "ratings").glob("rating_R*.json")):
        for pg in json.loads(f.read_text(encoding="utf8"))["answers"].values():
            for iid, it in pg["items"].items():
                cats.setdefault(iid, []).append(it)

    def parse(p):
        return m21.converter.parse(p, forceSource=True)

    out = {}
    for iid, it in sorted(key["items"].items()):
        pg = key["pages"][it["page"]]
        s, tool, sid = pg["set"], it["tool"], pg["sid"]
        if tool.startswith("control:") or iid not in cats:
            continue
        k = f"{s}/{tool}/{sid}"
        fmt, path = source(k)
        rs = cats[iid]
        gt = source(f"{s}/gt/{sid}")[1]
        # 1. 和弦記號寫在 Verovio 不畫的 **harte，評分者只勾「內容遺失」
        if fmt == "kern" and "**harte" in path.read_text(encoding="utf8") and \
                any(r["score"] < 5 and r["cats"] == ["missing"] for r in rs):
            fig = [[c.figure for c in parse(p).recurse().getElementsByClass(m21.harmony.ChordSymbol)] for p in (gt, path)]
            out[iid] = {"key": k, "kind": "harte", "evidence": {"chords_gt": len(fig[0]), "chords_pred": len(fig[1]),
                                                                 "identical": fig[0] == fig[1]}}
        # 2. ABC 的兩音震音 !///-! abcm2ps 不支援，且是唯一的渲染警告（其他警告如 Bad tie 是工具寫壞），評分者只勾「節奏」
        warn = (rend[k].get("pages") or "").partition("abcm2ps：")[2]
        if fmt == "abc" and warn == "Decoration !///-! not defined" and any(r["cats"] == ["rhythm"] for r in rs):
            trem = [type(x).__name__ for x in parse(path).spannerBundle if "Tremolo" in type(x).__name__]
            out[iid] = {"key": k, "kind": "tremolo", "evidence": {"abcm2ps_warning": warn, "tremolo_read_back": len(trem)}}
        # 3. GT（kern，Verovio 畫）有只剩一端的圓滑線；ABC 輸出（abcm2ps 會畫這種線），評分者勾了連結線／圓滑線
        g = verovio["files"].get(f"{s}/gt/{sid}", {})
        if fmt == "abc" and g.get("lost", {}).get("slur_start") and any("tie_slur" in r["cats"] for r in rs):
            out[iid] = {"key": k, "kind": "dangling_slur",
                        "evidence": {"gt_slurs_not_drawn": g["lost"]["slur_start"], "gt_unmatched": g["unmatched_slurs"]}}
        # 4. GT 用連結線跨過中間的音（MuseScore 畫長弧、Verovio 畫成接到下一個音），kern 輸出，評分者勾了連結線／圓滑線
        if fmt == "kern" and GT_FORMAT[s] == "musicxml" and any("tie_slur" in r["cats"] for r in rs):
            skip = gapped_ties(gt)
            if skip:
                out[iid] = {"key": k, "kind": "gapped_tie", "evidence": {"gt_ties_over_other_notes": skip}}
    return out


def gapped_ties(gt_xml):
    """GT 裡連結線的起點與終點之間，同一聲部還夾著其他音的次數。"""
    root = ET.parse(gt_xml).getroot()
    n = 0
    for part in root.iter("part"):
        open_ = {}           # (staff, pitch) → 起點後經過的音數
        for note in part.iter("note"):
            p = note.find("pitch")
            if p is None:
                continue
            pk = (note.findtext("staff"), p.findtext("step"), p.findtext("alter"), p.findtext("octave"))
            types = [t.get("type") for t in note.findall("notations/tied")]
            if "stop" in types and pk in open_:
                n += open_.pop(pk) > 0
            for o in open_:
                if o[0] == pk[0] and note.find("chord") is None:
                    open_[o] += 1
            if "start" in types:
                open_[pk] = 0
    return n


def main():
    rend = json.loads((RES / "renders.json").read_text(encoding="utf8"))["renders"]
    ok = [k for k, v in sorted(rend.items()) if v["status"] == "ok"]
    kern = [k for k in ok if source(k)[0] == "kern"]
    xml = [k for k in ok if source(k)[0] in ("musicxml", "lmx")]
    print(f"Verovio：{len(kern)} 個 kern 檔", flush=True)
    vero = verovio_kern(kern)
    print(f"MuseScore：{len(xml)} 個 MusicXML／LMX 檔", flush=True)
    with ThreadPoolExecutor(6) as ex:
        ms = {k: v for k, v in ex.map(musescore_one, xml) if v}
    abc = {k: rend[k]["pages"].split("abcm2ps：", 1)[1] for k in ok if "abcm2ps：" in (rend[k].get("pages") or "")}
    fails = {k: {"has_X_field": bool(re.search(r"^X:", source(k)[1].read_text(encoding="utf8"), re.M))}
             for k, v in sorted(rend.items()) if v["status"] == "render_fail"}
    cand = candidates(rend, vero)
    json.dump({"note": "由 tools/render_audit.py 產生；人工判斷見 render_review.json",
               "verovio_kern": {**vero, "files": {k: v for k, v in vero["files"].items() if v["lost"]}},
               "musescore_lost": ms, "abcm2ps_warnings": abc, "render_fail": fails, "candidates": cand},
              open(RES / "render_audit.json", "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(f"候選 {len(cand)} 個：{dict(Counter(c['kind'] for c in cand.values()))} → results/render_audit.json")


if __name__ == "__main__":
    main()
