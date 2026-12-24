"""以 Python 函式庫為引擎的轉換，由 converters.py 以子程序呼叫。

每個工具都在**獨立子程序**裡跑，理由：
- converter21.register() 會全域替換 music21 的 parser，同一個 process 裡無法乾淨地切回來。
- 工具當掉（例如實驗一遇過的 verovio segfault）不會拖垮整批轉換。

用法：python -I tools/py_tools.py <op> <輸入檔> <輸出檔>
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # repo root（本檔在 exp2/tools/）


def _c21(*names):
    import converter21
    converter21.register(*[getattr(converter21.ConverterName, n) for n in names])


def _parse(path, fmt):
    from music21 import converter
    return converter.parse(path, format=fmt)


def _write(score, fmt, out):
    score.write(fmt, fp=out)


def m21_kern2xml(i, o):
    _write(_parse(i, "humdrum"), "musicxml", o)


def c21_kern2xml(i, o):
    _c21("HUMDRUM")
    _write(_parse(i, "humdrum"), "musicxml", o)


def c21_xml2kern(i, o):
    _c21("HUMDRUM")
    _write(_parse(i, "musicxml"), "humdrum", o)


def m21_abc2xml(i, o):
    _write(_parse(i, "abc"), "musicxml", o)


def c21_xml2abc(i, o):
    _c21("ABC")
    _write(_parse(i, "musicxml"), "abc", o)


def c21_kern2abc(i, o):
    _c21("HUMDRUM", "ABC")
    _write(_parse(i, "humdrum"), "abc", o)


def c21_abc2kern(i, o):
    _c21("HUMDRUM", "ABC")
    _write(_parse(i, "abc"), "humdrum", o)


def verovio_xml2kern(i, o):
    """Verovio 自己的 MusicXML 匯入 → MEI → Humdrum。

    刻意不用 `inputFrom: musicxml-hum`：那條路內部呼叫的是 humlib 的 musicxml2hum，
    跟另一個工具 `musicxml2hum` 是同一個引擎。
    """
    import verovio
    tk = verovio.toolkit()
    tk.setOptions({"inputFrom": "musicxml"})
    if not tk.loadFile(str(i)):
        raise RuntimeError("verovio 無法載入輸入檔")
    Path(o).write_text(tk.convertMEIToHumdrum(tk.getMEI()), encoding="utf8")


def legato_cleanup(i, o):
    """LEGATO 官方管線的前處理（補括號、補未完成的聲部、移除歌詞），不含 abc2xml。

    cleanup_abc 找不到 `V:1 ...` 聲部宣告時會印「No voice found. Use empty XML instead.」
    並回傳空字串——LEGATO 只認自己模型輸出的 ABC 方言（xml2abc 風格，一定帶 V:1）。
    這裡照它的行為輸出空檔，由 converters.py 記為 empty，而不是當成當掉。
    """
    sys.path.insert(0, str(ROOT / "legato"))
    from utils.convert import cleanup_abc
    Path(o).write_text(cleanup_abc(Path(i).read_text(encoding="utf8")), encoding="utf8")


OPS = {f.__name__: f for f in (m21_kern2xml, c21_kern2xml, c21_xml2kern, m21_abc2xml,
                               c21_xml2abc, c21_kern2abc, c21_abc2kern, verovio_xml2kern,
                               legato_cleanup)}

if __name__ == "__main__":
    op, src, dst = sys.argv[1:4]
    OPS[op](src, dst)
