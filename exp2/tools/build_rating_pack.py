"""Step 5（spec 的 Stage 2 後半）：做評分用的題目包。

一頁 = 一個（集, 方向, 來源 system）：上方原圖（kern-P、kern-M、musicxml-P 才有）、中間 GT 圖、
下方該方向所有工具的輸出（匿名、順序隨機）。只收第 4 步畫得出來的輸出；共 240 頁。

決定（2026-10-11 與使用者確認）：
    分配    每頁整頁分給 A／B／C 其中一份（每個方向內輪流分，三份各 80 頁）；
            評分者 1 評 A+B、2 評 B+C、3 評 C+A → 每個輸出 2 人評。各人的頁面順序完全隨機。
    控制題  每個方向 1 題恆等控制（GT 圖原封不動）＋ 1 題植入錯誤（GT 改 2 個音高、不同小節），
            混在該頁的候選裡，每頁至多 1 題。用 GT 的格式與渲染器畫，評分者認得出來也接受。

匿名化：圖檔名一律是亂碼，工具名稱與控制題身分只寫在 data/rating_key.json，不進題目包。

用法（在 exp2/ 底下）：.venv/bin/python tools/build_rating_pack.py
產出：
    data/rating_pack/{index.html, pack.js, img/}   給評分者的資料夾（含 SMB 圖，gitignored、不可外流）
    data/controls/<集>/<id>.<副檔名>               植入錯誤的來源檔（gitignored）
    data/rating_key.json                           題號 → 集、方向、工具或控制題（gitignored：評分結束前
                                                   不進版控，免得評分者從 repo 查到答案；評完再搬到 results/）
"""
import hashlib
import json
import random
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageChops

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import EXT, TOOLS  # noqa: E402
from tools.render_all import GT_FORMAT, render  # noqa: E402

SEED = 20261011
OUT = EXP2 / "data/rating_pack"
SHOW_ORIGINAL = {"kern-P", "kern-M", "musicxml-P"}   # 另兩集沒有出版品原圖（2026-10-10 決定）
NAME = {"kern": "**kern", "musicxml": "MusicXML", "abc": "ABC", "lmx": "LMX"}
SLOTS = {"1": "AB", "2": "BC", "3": "CA"}
STEPS = "cdefgab"


class NotPlantable(ValueError):
    """可改的單音不到 2 個（例如整段都是和弦），這個 GT 不拿來做植入錯誤。"""


def _shift(letter, rng):
    """音名往上或往下一度，不跨八度（c 只往上、b 只往下），大小寫不變 → 八度不變。"""
    i = STEPS.index(letter.lower())
    j = i + 1 if i == 0 else i - 1 if i == 6 else i + rng.choice([-1, 1])
    return STEPS[j].upper() if letter.isupper() else STEPS[j]


def _pick_two(cands, rng):
    """挑 2 個候選音，盡量在不同小節；只有一小節的片段（SMB 有些 region 很短）就同小節取兩個。
    cands 的元素第 0 欄是小節序號。"""
    if len(cands) < 2:
        raise NotPlantable
    a = rng.choice(cands)
    rest = [c for c in cands if c is not a]
    return [a, rng.choice([c for c in rest if c[0] != a[0]] or rest)]


def plant_kern(text, rng):
    """只挑單音（非和弦）、非休止、非裝飾音、非連結線、且是調內音的音符。SMB 的 kern 只有 **kern spine。

    kern 的音高是絕對的：新音的升降依調號補上，改完仍是調內音、不會多出臨時記號
    （否則錯誤會因為多一個 ♮ 而特別醒目，和 ABC 不一致）。
    """
    lines = text.split("\n")
    cands, measure, key = [], 0, {}
    for i, l in enumerate(lines):
        if l.startswith("="):
            measure += 1
        if k := re.search(r"\*k\[([^\]]*)\]", l):
            key = dict(re.findall(r"([a-g])([#-])", k.group(1)))
        if not l or l[0] in "*!=":
            continue
        for j, tok in enumerate(l.split("\t")):
            if " " in tok or re.search(r"[rqQy\[\]_]", tok):
                continue
            m = re.search(r"([a-gA-G])\1*(#+|-+|n)?", tok)
            if m and (m.group(2) or "") == key.get(m.group(1).lower(), ""):
                cands.append((measure, i, j, m, key))
    changes = []
    for measure, i, j, m, key in _pick_two(cands, rng):
        f = lines[i].split("\t")
        letter = _shift(m.group(1), rng)
        new = letter * len(re.match(r"([a-gA-G])\1*", m.group(0)).group(0)) + key.get(letter.lower(), "")
        changes.append({"measure": measure, "from": f[j], "to": f[j][:m.start()] + new + f[j][m.end():]})
        f[j] = changes[-1]["to"]
        lines[i] = "\t".join(f)
    return "\n".join(lines), changes


def _key_alter(step, fifths):
    """調號（MusicXML 的 fifths）下這個音名的升降：+1、-1 或 0。"""
    if fifths > 0:
        return 1 if step in "FCGDAEB"[:fifths] else 0
    return -1 if step in "BEADGCF"[:-fifths] else 0


def plant_musicxml(text, rng):
    """只挑單音（不屬於和弦）、非裝飾音、非 cue、沒有連結線、沒有顯示臨時記號的調內音，改 <step>；
    新音的 <alter> 依調號設定（理由同 plant_kern）。"""
    root = ET.fromstring(text.encode("utf8"))
    cands = []
    for p, part in enumerate(root.iter("part")):
        fifths = 0
        for m, meas in enumerate(part.iter("measure")):
            if (f := meas.find("attributes/key/fifths")) is not None:
                fifths = int(f.text)
            notes = meas.findall("note")
            for k, n in enumerate(notes):
                in_chord = n.find("chord") is not None or (
                    k + 1 < len(notes) and notes[k + 1].find("chord") is not None)
                if (n.find("pitch") is None or in_chord or n.find("grace") is not None
                        or n.find("cue") is not None or n.find("tie") is not None
                        or n.find("accidental") is not None):
                    continue
                alter = n.find("pitch/alter")
                alter = int(float(alter.text)) if alter is not None else 0
                if alter == _key_alter(n.find("pitch/step").text, fifths):
                    cands.append((m, p, meas.get("number"), n, fifths))
    changes = []
    for m, p, number, n, fifths in _pick_two(cands, rng):
        pitch = n.find("pitch")
        old = pitch.find("step").text
        new = _shift(old.lower(), rng).upper()
        pitch.find("step").text = new
        for a in pitch.findall("alter"):
            pitch.remove(a)
        if alter := _key_alter(new, fifths):
            ET.SubElement(pitch, "alter").text = str(alter)
            pitch[:] = sorted(pitch, key=lambda e: ["step", "alter", "octave"].index(e.tag))
        changes.append({"measure": m + 1, "part": p, "number": number,
                        "from": old + pitch.find("octave").text, "to": new + pitch.find("octave").text})
    return "<?xml version='1.0' encoding='utf-8'?>\n" + ET.tostring(root, encoding="unicode"), changes


_ABC_TOKEN = re.compile(r'"[^"]*"|![^!]*!|\+[^+]*\+|\[[A-Za-z]:[^\]]*\]|\{[^}]*\}|%.*|\[|\]|\|'
                        r"|(?P<note>(?:\^{1,2}|_{1,2}|=)?(?P<letter>[A-Ga-g])[,']*[\d/]*)(?P<tie>-?)")


def plant_abc(text, rng):
    """內文（K: 之後）裡沒有臨時記號的單音（ABC 的音名本來就依調號，改完仍是調內音）；
    跳過引號裡的和弦記號、裝飾、行內欄位、和弦 [...]、連結線兩端。"""
    lines = text.split("\n")
    cands, measure, in_body = [], 0, False
    for i, l in enumerate(lines):
        if not in_body or re.match(r"^[A-Za-z]:|^%", l):
            in_body = in_body or l.startswith("K:")
            continue
        in_chord, tied = False, False
        for t in _ABC_TOKEN.finditer(l):
            s = t.group(0)
            if s == "|":
                measure += 1
            elif s in "[]":
                in_chord = s == "["
            elif t.group("note"):
                if (not in_chord and not tied and not t.group("tie")
                        and t.group("note")[0] not in "^_="):
                    cands.append((measure, i, t.start("letter")))
                tied = bool(t.group("tie"))
    changes = []
    for measure, i, pos in _pick_two(cands, rng):
        l = lines[i]
        new = _shift(l[pos], rng)
        changes.append({"measure": measure, "line": i, "from": l[pos], "to": new})
        lines[i] = l[:pos] + new + l[pos + 1:]
    return "\n".join(lines), changes


PLANT = {"kern": plant_kern, "musicxml": plant_musicxml, "abc": plant_abc}


def make_planted(set_name, sid, rng):
    """植入 2 個音高錯誤並用 GT 的渲染器畫出來；確認圖和 GT 圖確實不同。"""
    fmt = GT_FORMAT[set_name]
    src = EXP2 / "data/sources" / set_name / f"{sid}.{EXT[fmt]}"
    text, changes = PLANT[fmt](src.read_text(encoding="utf8"), rng)
    dst = EXP2 / "data/controls" / set_name / f"{sid}.{EXT[fmt]}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf8")
    png = dst.with_suffix(".png")
    res = render(fmt, dst, png)
    if res["status"] != "ok":
        raise RuntimeError(f"植入錯誤的 {set_name}/{sid} 畫不出來：{res['why']}")
    gt = Image.open(EXP2 / "data/renders" / set_name / "gt" / f"{sid}.png").convert("RGB")
    out = Image.open(png).convert("RGB")
    if gt.size == out.size and ImageChops.difference(gt, out).getbbox() is None:
        raise RuntimeError(f"植入錯誤的 {set_name}/{sid} 和 GT 圖一模一樣：{changes}")
    return png, changes


def main():
    if OUT.exists():
        sys.exit(f"{OUT} 已存在；要重建請先自行刪除（評分者可能已在用舊的題目包）")
    rng = random.Random(SEED)
    ids = json.load(open(EXP2 / "results/source_ids.json", encoding="utf8"))["ids"]
    runs = json.load(open(EXP2 / "results/conversions.json", encoding="utf8"))["runs"]
    renders = json.load(open(EXP2 / "results/renders.json", encoding="utf8"))["renders"]

    # (集, 來源格式, 目標格式) → 來源 id → 畫得出來的工具
    dirs = defaultdict(lambda: defaultdict(list))
    for key, run in runs.items():
        t = TOOLS[run["tool"]]
        for sid in ids[run["set"]]:
            if renders.get(f"{key}/{sid}", {}).get("status") == "ok":
                dirs[(run["set"], t.src, t.dst)][sid].append(run["tool"])

    tokens = set()

    def token():
        while (t := f"{rng.getrandbits(40):010x}") in tokens:
            pass
        tokens.add(t)
        return t

    (OUT / "img").mkdir(parents=True)
    digest = hashlib.sha256()     # 題目包版本：涵蓋版面與每張圖的內容，圖重畫過版本就會變

    def put(png):
        name = f"{token()}.png"
        shutil.copyfile(png, OUT / "img" / name)
        digest.update(name.encode() + Path(png).read_bytes())
        return name

    pages, key_pages, key_items = {}, {}, {}
    used = set()     # 已當過控制題的（集, id）：同一個來源不在兩個方向都當控制題
    for d, (set_name, src, dst) in enumerate(sorted(dirs)):
        by_sid = dirs[(set_name, src, dst)]
        sids = sorted(by_sid)
        rng.shuffle(sids)                             # 已洗牌，依序取用即隨機
        free = [s for s in sids if (set_name, s) not in used]
        identity, *rest = free
        for planted in rest:                          # 植入錯誤：取第一個改得了的
            try:
                planted_ctrl = make_planted(set_name, planted, rng)
                break
            except NotPlantable:
                continue
        used |= {(set_name, identity), (set_name, planted)}
        for k, sid in enumerate(sids):
            pid = f"p{token()}"
            part = "ABC"[(k + d) % 3]
            gt_png = EXP2 / "data/renders" / set_name / "gt" / f"{sid}.png"
            cands = [(tool, EXP2 / "data/renders" / set_name / tool / f"{sid}.png", None)
                     for tool in by_sid[sid]]
            if sid == identity:
                cands.append(("control:identity", gt_png, None))
            elif sid == planted:
                cands.append(("control:planted", *planted_ctrl))
            rng.shuffle(cands)
            items = []
            for tool, png, changes in cands:
                img = put(png)
                iid = img[:-4]
                items.append(iid)
                key_items[iid] = {"page": pid, "tool": tool,
                                  **({"changes": changes} if changes else {})}
            pages[pid] = {"dir": f"{NAME[src]} → {NAME[dst]}",
                          "texture": "鋼琴譜" if set_name.endswith("-P") else "單聲部",
                          "orig": put(EXP2 / "data/sources" / set_name / f"{sid}.png")
                          if set_name in SHOW_ORIGINAL else None,
                          "gt": put(gt_png), "items": items}
            key_pages[pid] = {"set": set_name, "direction": f"{src} → {dst}", "sid": sid,
                              "part": part}

    orders = {}
    for slot, parts in SLOTS.items():
        orders[slot] = [pid for pid, kp in key_pages.items() if kp["part"] in parts]
        rng.shuffle(orders[slot])

    pack = {"pages": pages, "orders": orders}
    digest.update(json.dumps(pack, sort_keys=True).encode())
    version = digest.hexdigest()[:12]
    pack = {"version": version, **pack}
    (OUT / "pack.js").write_text("window.PACK = " + json.dumps(pack, ensure_ascii=False) + ";\n",
                                 encoding="utf8")
    shutil.copyfile(EXP2 / "rating/index.html", OUT / "index.html")
    json.dump({"note": "題號 → 集、方向、工具；tool 為 control:identity／control:planted 的是控制題",
               "version": version, "seed": SEED, "slots": SLOTS,
               "pages": key_pages, "items": key_items},
              open(EXP2 / "data/rating_key.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)

    n_items = {s: sum(len(pages[p]["items"]) for p in o) for s, o in orders.items()}
    n_ctrl = sum(i["tool"].startswith("control:") for i in key_items.values())
    print(f"題目包 {version}：{len(pages)} 頁、{len(key_items)} 個候選（控制題 {n_ctrl}）")
    print("  每位評分者：" + "、".join(f"{s} 號 {len(orders[s])} 頁／{n} 個" for s, n in n_items.items()))
    print(f"→ {OUT.relative_to(EXP2)}/、data/rating_key.json")


if __name__ == "__main__":
    main()
