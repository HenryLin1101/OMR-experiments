"""實驗二的 19 個轉換工具：登記表與統一介面。

    from tools.converters import TOOLS, convert
    out, meta = convert("hum2xml", kern_text)   # out 是文字，失敗時是 None

**測的是工具的原始行為**：不套用我們自己的修補（例如實驗一的 `repair_kern`），
也不清掉工具混進 stdout 的雜訊。官方附帶的後處理（LEGATO 的 `cleanup_abc`）
另外列成獨立的工具。

每個工具是一串步驟，每一步都是一個子程序；前一步的輸出檔就是下一步的輸入檔。
這樣當掉、逾時、靜默失敗都能逐步記錄，也不會互相污染（見 py_tools.py）。
"""
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]    # repo root（本檔在 exp2/tools/）
EXP2 = Path(__file__).resolve().parents[1]
PY = EXP2 / ".venv/bin/python"
PY_TOOLS = EXP2 / "tools/py_tools.py"
OLIMPIC = ROOT / "olimpic-icdar24"
VENDOR = EXP2 / "data/vendor"                 # 從 Vree 官網下載的原版，見 results/tool_versions.json
ABC2XML = VENDOR / "abc2xml-268/abc2xml_268/abc2xml.py"
XML2ABC = VENDOR / "xml2abc-177/xml2abc_177/xml2abc.py"
LEGATO_ABC2XML = ROOT / "legato/utils/abc2xml.py"   # LEGATO 內附的 245 版
HUM2XML = ROOT / "humextra/bin/hum2xml"
HUM2ABC = ROOT / "humextra/bin/hum2abc"
MUSICXML2HUM = ROOT / "humlib/bin/musicxml2hum"

EXT = {"kern": "krn", "musicxml": "musicxml", "abc": "abc", "lmx": "lmx"}


@dataclass
class Step:
    argv: list                  # "{in}"、"{out}" 會被換成暫存檔路徑
    stdin: bool = False         # 輸入走 stdin 而不是檔案
    stdout: bool = False        # 輸出取 stdout，而不是工具自己寫的 {out}
    cwd: Path | None = None


@dataclass
class Tool:
    src: str
    dst: str
    engine: str
    steps: list = field(default_factory=list)
    mid: str = "musicxml"       # 多步工具的中間格式（決定中間檔的副檔名）


def _py(op):
    return Step([str(PY), "-I", str(PY_TOOLS), op, "{in}", "{out}"])


def _script(path, *args):
    return Step([str(PY), "-I", str(path), *args, "{in}"], stdout=True)


def _olimpic(cmd):
    return Step([str(OLIMPIC / ".venv/bin/python"), "-m", "app.linearization", cmd, "-"],
                stdin=True, stdout=True, cwd=OLIMPIC)


_MUSICXML2HUM = Step([str(MUSICXML2HUM), "{in}"], stdout=True)

TOOLS = {
    # kern → MusicXML
    "music21": Tool("kern", "musicxml", "music21", [_py("m21_kern2xml")]),
    "converter21": Tool("kern", "musicxml", "converter21", [_py("c21_kern2xml")]),
    "hum2xml": Tool("kern", "musicxml", "humextra", [Step([str(HUM2XML), "{in}"], stdout=True)]),
    # MusicXML → kern
    "musicxml2hum": Tool("musicxml", "kern", "humlib", [_MUSICXML2HUM]),
    "converter21:xml2kern": Tool("musicxml", "kern", "converter21", [_py("c21_xml2kern")]),
    "verovio:xml2kern": Tool("musicxml", "kern", "verovio", [_py("verovio_xml2kern")]),
    # ABC → MusicXML
    "abc2xml": Tool("abc", "musicxml", "vree-abc2xml-268", [_script(ABC2XML)]),
    "legato:abc2xml": Tool("abc", "musicxml", "vree-abc2xml-245",
                           [_py("legato_cleanup"), _script(LEGATO_ABC2XML)], mid="abc"),
    "music21:abc2xml": Tool("abc", "musicxml", "music21", [_py("m21_abc2xml")]),
    # MusicXML → ABC（線上工具另外手動處理，不在這裡）
    "xml2abc": Tool("musicxml", "abc", "vree-xml2abc-177", [_script(XML2ABC)]),
    "converter21:xml2abc": Tool("musicxml", "abc", "converter21（內附 xml2abc 172）",
                                [_py("c21_xml2abc")]),
    # kern → ABC
    "hum2abc": Tool("kern", "abc", "humextra", [Step([str(HUM2ABC), "{in}"], stdout=True)]),
    "converter21:kern2abc": Tool("kern", "abc", "converter21", [_py("c21_kern2abc")]),
    "music21+xml2abc": Tool("kern", "abc", "music21 → vree-xml2abc-177",
                            [_py("m21_kern2xml"), _script(XML2ABC)]),
    # ABC → kern（沒有直接工具）
    "converter21:abc2kern": Tool("abc", "kern", "converter21", [_py("c21_abc2kern")]),
    "abc2xml+musicxml2hum": Tool("abc", "kern", "vree-abc2xml-268 → humlib",
                                 [_script(ABC2XML), _MUSICXML2HUM]),
    # LMX ↔ MusicXML（只有官方工具）
    "olimpic:delinearize": Tool("lmx", "musicxml", "olimpic", [_olimpic("delinearize")]),
    # 官方 CLI 只讀第一行，見 olimpic_linearize.py
    "olimpic:linearize": Tool("musicxml", "lmx", "olimpic", [Step(
        [str(OLIMPIC / ".venv/bin/python"), "-I", str(EXP2 / "tools/olimpic_linearize.py"), "{in}"],
        stdout=True)]),
}


def _run(step, src: Path, dst: Path, timeout):
    argv = [a.replace("{in}", str(src)).replace("{out}", str(dst)) for a in step.argv]
    p = subprocess.run(argv, input=src.read_bytes() if step.stdin else None,
                       capture_output=True, timeout=timeout, cwd=step.cwd)
    if step.stdout:
        dst.write_bytes(p.stdout)
    return p.returncode, p.stderr.decode("utf8", "replace")


def convert(name, text, timeout=120):
    """回傳 (輸出文字 | None, meta)。meta 記錄每一步的結束碼、stderr 與耗時。"""
    tool = TOOLS[name]
    meta = {"tool": name, "steps": []}
    t0 = time.time()
    with tempfile.TemporaryDirectory() as d:
        cur = Path(d) / f"in.{EXT[tool.src]}"
        cur.write_text(text, encoding="utf8")
        for k, step in enumerate(tool.steps):
            fmt = tool.dst if k == len(tool.steps) - 1 else tool.mid
            nxt = Path(d) / f"step{k}.{EXT[fmt]}"
            try:
                rc, err = _run(step, cur, nxt, timeout)
            except subprocess.TimeoutExpired:
                meta.update(status="timeout", failed_step=k)
                break
            meta["steps"].append({"rc": rc, "stderr": err[-2000:]})
            if rc != 0 or not nxt.exists() or nxt.stat().st_size == 0:
                meta.update(status="crash" if rc != 0 else "empty", failed_step=k)
                break
            cur = nxt
        else:
            meta["status"] = "ok"
        meta["seconds"] = round(time.time() - t0, 2)
        out = cur.read_text(encoding="utf8", errors="replace") if meta["status"] == "ok" else None
    return out, meta
