"""W1 冒煙測試：每個工具用 3 個現成樣本各跑一次，確認裝得起來、跑得動。

這不是正式的轉換（正式來源集見 build_sources.py），樣本直接借用本機已有的資料：

    kern      實驗一 v1 測試集的 SMB 鋼琴譜 region（../exp1/data/phase1/test_set.json）
    musicxml  OLiMPiC scanned 的 system（../olimpic-icdar24/datasets/scanned/samples/）
    lmx       同上，同一批 system 的 .lmx
    abc       實驗一 Round 3 的 ABC GT（../exp1/data/phase3/round3/gt/，由 xml2abc 產生）

用法（在 exp2/ 底下）：.venv/bin/python tools/smoke_test.py
產出：results/smoke_test.json（只有狀態與統計，不含 SMB 內容）
"""
import json
import sys
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools.converters import TOOLS, convert  # noqa: E402

OLIMPIC_SAMPLES = EXP2.parent / "olimpic-icdar24/datasets/scanned/samples"


def samples():
    smb = json.load(open(EXP2.parent / "exp1/data/phase1/test_set.json", encoding="utf8"))
    systems = sorted(OLIMPIC_SAMPLES.glob("*/p1-s1.musicxml"))[:3]
    abc = sorted((EXP2.parent / "exp1/data/phase3/round3/gt").glob("*.abc"))[:3]
    return {
        "kern": [(s["id"], s["kern"]) for s in smb["samples"][:3]],
        "musicxml": [(f"{p.parent.name}/{p.stem}", p.read_text(encoding="utf8")) for p in systems],
        "lmx": [(f"{p.parent.name}/{p.stem}", p.with_suffix(".lmx").read_text(encoding="utf8"))
                for p in systems],
        "abc": [(p.stem, p.read_text(encoding="utf8")) for p in abc],
    }


def main():
    src = samples()
    report = {}
    for name, tool in TOOLS.items():
        rows = []
        for sid, text in src[tool.src]:
            out, meta = convert(name, text)
            rows.append({"id": sid, "status": meta["status"], "seconds": meta["seconds"],
                         "out_chars": len(out) if out else 0,
                         "stderr_tail": (meta["steps"][-1]["stderr"][-300:]
                                         if meta["steps"] else "")})
        ok = sum(r["status"] == "ok" for r in rows)
        report[name] = {"direction": f"{tool.src} → {tool.dst}", "engine": tool.engine,
                        "ok": f"{ok}/{len(rows)}", "runs": rows}
        print(f"{name:24s} {tool.src:>8s} → {tool.dst:8s} {ok}/{len(rows)}  "
              + " ".join(f"{r['status']}:{r['out_chars']}" for r in rows), flush=True)
    out = EXP2 / "results/smoke_test.json"
    out.parent.mkdir(exist_ok=True)
    json.dump(report, open(out, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    print(f"→ {out.relative_to(EXP2)}")


if __name__ == "__main__":
    main()
