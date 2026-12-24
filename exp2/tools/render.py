"""各格式的原生渲染器：把樂譜文字畫成 PNG。成功回傳 (True, 訊息)，失敗回傳 (False, 原因)。

    kern      Verovio（Python 套件）
    MusicXML  MuseScore 4 命令列（brew 裝在 ~/Applications，指令是 /opt/homebrew/bin/mscore）
    ABC       abcm2ps
    LMX       沒有自己的渲染器：先用 olimpic 官方的 delinearizer 轉成 MusicXML，再交給 MuseScore。
              ⚠️ delinearizer 本身也是受測工具（LMX → MusicXML），所以 MusicXML → LMX 的輸出圖
              含有 linearize 與 delinearize 兩者的誤差，要揭露

共同處理：SVG → PNG（rsvg-convert）→ 多頁由上到下疊起來（至多 4 頁）→ 裁掉四周空白
→ 圖中間超過 GAP 的整段空白壓成 GAP（MuseScore 排 kern／ABC 轉出的 MusicXML 時，
行與行之間常空出 350–520 px，評分時要一直捲動；2026-10-11 與使用者確認）。
縮放統一成五線譜線距約 20 px：三者都用 zoom 3，MuseScore 與 abcm2ps 約 20 px；
Verovio 用 scale 44 時約 23.5 px，所以改用 scale 38（實測校準）。

⚠️ MuseScore 命令列的兩個坑：
- **正常輸出也會回傳 rc=134**（寫完 SVG 後才在結束時 SIGABRT），所以不能看結束碼，要看有沒有 SVG。
- **遇到壞檔會卡住不結束**（加 -f 也一樣），所以一律包逾時。
⚠️ abcm2ps 會把來源路徑等資訊寫進 SVG 註解；註解裡若出現 `--` 就不是合法 XML，rsvg 會拒收，所以先拿掉註解。

批次呼叫時每張圖都應該在**獨立子程序**裡畫（`python -I tools/render.py <格式> <輸入檔> <輸出.png>`）：
轉換結果可能是壞檔，Verovio 在同一個 process 裡 segfault 會拖垮整批。
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MSCORE = "/opt/homebrew/bin/mscore"
OLIMPIC = Path(__file__).resolve().parents[2] / "olimpic-icdar24"
ZOOM = 3
MAX_PAGES = 4
GAP = 60          # 約 3 個五線譜線距


def _svgs_to_png(svgs, png):
    """SVG 頁面 → 各自轉 PNG → 由上到下疊起來 → 裁掉四周空白（留 20 px 邊）→ 中間過長的空白壓成 GAP。
    回傳頁數。"""
    import numpy as np
    from PIL import Image, ImageChops
    pages = []
    with tempfile.TemporaryDirectory() as d:
        for k, svg in enumerate(svgs[:MAX_PAGES]):
            clean = Path(d) / f"p{k}.svg"
            clean.write_text(re.sub(r"<!--.*?-->", "", Path(svg).read_text(encoding="utf8",
                                                                            errors="replace"),
                                    flags=re.S), encoding="utf8")
            out = Path(d) / f"p{k}.png"
            subprocess.run(["rsvg-convert", "-b", "white", "-z", str(ZOOM), str(clean), "-o", str(out)],
                           check=True, capture_output=True)
            pages.append(Image.open(out).convert("RGB"))
    W = max(p.width for p in pages)
    sheet = Image.new("RGB", (W, sum(p.height for p in pages)), "white")
    y = 0
    for p in pages:
        sheet.paste(p, (0, y))
        y += p.height
    bbox = ImageChops.difference(sheet, Image.new("RGB", sheet.size, "white")).getbbox()
    if bbox is None:
        raise RuntimeError("渲染結果是空白")
    m = 20
    sheet = np.asarray(sheet.crop((max(bbox[0] - m, 0), max(bbox[1] - m, 0),
                                   min(bbox[2] + m, sheet.width), min(bbox[3] + m, sheet.height))))
    keep, run = [], 0
    for blank in (sheet.min(axis=(1, 2)) > 250):
        run = run + 1 if blank else 0
        keep.append(run <= GAP)
    Image.fromarray(sheet[keep]).save(png)
    return len(svgs)


def render_kern(kern, png):
    import verovio
    verovio.enableLog(verovio.LOG_OFF)
    tk = verovio.toolkit()
    tk.setOptions({"pageWidth": 2100, "adjustPageHeight": True, "breaks": "none", "scale": 38})
    if not tk.loadData(kern) or tk.getPageCount() < 1:
        return False, "Verovio 無法載入"
    with tempfile.TemporaryDirectory() as d:
        svgs = []
        for page in range(1, tk.getPageCount() + 1):
            svg = Path(d) / f"out{page}.svg"
            svg.write_text(tk.renderToSVG(page), encoding="utf8")
            svgs.append(svg)
        n = _svgs_to_png(svgs, png)
    return True, f"{n} 頁"


def render_musicxml(xml_path, png, timeout=120):
    with tempfile.TemporaryDirectory() as d:
        try:
            subprocess.run([MSCORE, "-f", "-o", str(Path(d) / "out.svg"), str(xml_path)],
                           capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"MuseScore 逾時（{timeout}s）"
        svgs = sorted(Path(d).glob("out*.svg"), key=lambda p: int(re.findall(r"\d+", p.stem)[-1])
                      if re.findall(r"\d+", p.stem) else 0)
        if not svgs:
            return False, "MuseScore 沒有產出 SVG"
        n = _svgs_to_png(svgs, png)
    return True, f"{n} 頁"


def render_abc(abc, png, strict=False):
    """strict=True（檢查 GT 用）：abcm2ps 只要報 error 就算失敗——GT 必須乾淨。

    strict=False（畫轉換結果用）：只有沒產出 SVG 才算失敗——abcm2ps 只要有任何 error 就回傳
    rc=1，但 SVG 照樣產出，所以不能看結束碼。abcm2ps 的 error
    多半照樣畫得出來（例如「Line too much shrunk」只是排版太擠；不認識的裝飾記號或不合法的
    連結線會被略過），這些交給評分者看圖判斷；訊息回傳供記錄。
    """
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "in.abc"
        src.write_text(abc, encoding="utf8")
        # -c：一律自動換行、不照來源檔的斷行。各工具斷行習慣不同（hum2abc 每小節一行、
        # 再靠 %%continueall 接起來），照原樣畫會讓排版本身變成工具指紋
        p = subprocess.run(["abcm2ps", "-c", "-g", "-O", str(Path(d) / "out.svg"), str(src)],
                           capture_output=True, text=True)
        log = p.stdout + p.stderr
        issues = re.findall(r"(?:error|warning): ([^\n]+)", log, re.I)
        svgs = sorted(Path(d).glob("out*.svg"))
        if not svgs or (strict and (p.returncode != 0 or issues)):
            return False, log.strip()[-160:]
        n = _svgs_to_png(svgs, png)
    return True, f"{n} 頁" + (f"；abcm2ps：{'／'.join(sorted(set(issues)))[:200]}" if issues else "")


def render_lmx(lmx, png):
    p = subprocess.run([str(OLIMPIC / ".venv/bin/python"), "-m", "app.linearization",
                        "delinearize", "-"], input=lmx.encode(), capture_output=True, cwd=OLIMPIC)
    if p.returncode != 0 or b"score-partwise" not in p.stdout:
        return False, "delinearizer 無法把 LMX 轉成 MusicXML"
    with tempfile.TemporaryDirectory() as d:
        xml = Path(d) / "in.musicxml"
        xml.write_bytes(p.stdout)
        return render_musicxml(xml, png)


_ABC_META = re.compile(r"^(?:[TCOABDFGHNSZ]:|I:abc-creator|I:abc-version)")
_XML_META = ("work", "movement-title", "movement-number", "credit")


def strip_metadata(text, fmt):
    """拿掉標題類元資料（2026-10-10 與使用者確認），只用於評分用的圖，轉換檔本身不動。

    工具會自己加標題或作曲者（例如 music21 的「Music21 Fragment / Music21」、converter21 把
    輸入檔名當標題），評分者一看就知道是哪個工具，破壞匿名。GT 與所有輸出都套用同一個規則。
    只拿掉「不是音樂內容」的欄位：標題、副標題、作曲者、版權、聲部名稱，以及 ABC 的 %% 排版指令
    與工具簽名（%%score／%%staves 譜表分組除外）；速度、力度、段落標記等演奏記號都保留。
    """
    if fmt == "abc":
        # 表頭欄位只在 K: 之前刪：內文裡 A–G 是音名，`A:|` 這種行是音樂不是欄位。
        # 內文只刪 T:（段落標題；T 不是音名，不會誤判）。
        out, in_body = [], False
        for l in text.split("\n"):
            s = l.strip()
            if (not in_body and _ABC_META.match(s)) or (in_body and re.match(r"^T:", s)):
                continue
            # %% 指令多半是排版設定（%%scale、頁邊距、%%continueall）或工具簽名（%%abc-creator），
            # 會讓某個工具的圖特別小或特別擠、一眼認得出來；只保留屬於樂曲結構的譜表分組
            if s.startswith("%%") and not re.match(r"^%%(?:score|staves)\b", s):
                continue
            out.append(l)
            if re.match(r"^K:", s):
                in_body = True
        return re.sub(r'\s*s?nm="[^"]*"', "", "\n".join(out))
    if fmt == "kern":
        lines = [l for l in text.split("\n") if not l.startswith("!!")]
        return "\n".join("\t".join("*" if t.startswith('*I"') else t for t in l.split("\t"))
                         for l in lines)
    if fmt == "musicxml":
        import xml.etree.ElementTree as ET
        root = ET.fromstring(text.encode("utf8"))
        for tag in _XML_META:
            for e in root.findall(tag):
                root.remove(e)
        ident = root.find("identification")
        if ident is not None:
            for tag in ("creator", "rights"):
                for e in ident.findall(tag):
                    ident.remove(e)
        for sp in root.iter("score-part"):
            for tag in ("part-name", "part-abbreviation"):
                e = sp.find(tag)
                if e is not None:
                    e.text = ""
            for tag in ("part-name-display", "part-abbreviation-display"):
                for e in sp.findall(tag):
                    sp.remove(e)
        return ET.tostring(root, encoding="unicode")
    return text


def render_file(fmt, src, png):
    """依格式渲染一個檔案（先拿掉標題類元資料，見 strip_metadata）。"""
    text = Path(src).read_text(encoding="utf8", errors="replace")
    if fmt == "musicxml":
        with tempfile.TemporaryDirectory() as d:
            xml = Path(d) / "score.musicxml"
            xml.write_text(strip_metadata(text, "musicxml"), encoding="utf8")
            return render_musicxml(xml, png)
    if fmt == "lmx":       # LMX 沒有標題欄位；delinearize 之後的 MusicXML 也不帶標題
        return render_lmx(text, png)
    return {"kern": render_kern, "abc": render_abc}[fmt](strip_metadata(text, fmt), png)


if __name__ == "__main__":
    fmt, src, png = sys.argv[1:4]
    ok, msg = render_file(fmt, src, png)
    print(msg)
    sys.exit(0 if ok else 1)
