"""Phase 3（Round 3 專用）：把 round3 的四邊 ABC 都正規化，產出計分用的 round3_canonical。

每一頁依序做兩件事：
1. `canonicalize_abc`：過一次 `abc2xml → xml2abc`，消除 ABC 方言差異（理由見 canonical_abc.py）
2. `strip_abc_slurs`：再剪一次圓滑線，因為 `abc2xml` 會把圓滑線重建回來

正規化失敗的頁不輸出檔案，計分時算成「GT 全部漏掉」。

用法（在 exp1/ 底下，先跑完 build_round_inputs.py）：
    ../olimpic-icdar24/.venv/bin/python tools/build_round3_canonical.py
"""
import argparse, sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/phase3/round3")
    ap.add_argument("--out", default="data/phase3/round3_canonical")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.canonical_abc import canonicalize_abc
    from tools.strip_slurs import strip_abc_slurs

    for side in ("gt", "smt", "zeus", "legato"):
        files = sorted((Path(args.src) / side).glob("*.abc"))
        if not files:
            raise FileNotFoundError(f"{args.src}/{side} 沒有 ABC 檔，請先跑 build_round_inputs.py")
        out = Path(args.out) / side
        out.mkdir(parents=True, exist_ok=True)
        ok = 0
        for f in files:
            abc, meta = canonicalize_abc(f.read_text(encoding="utf8"))
            if abc is None:
                print(f"  ✗ {side}/{f.stem}  {meta['path']}: {meta['error']}")
                continue
            (out / f.name).write_text(strip_abc_slurs(abc)[0], encoding="utf8")
            ok += 1
        print(f"{side:7s} {ok}/{len(files)}", flush=True)


if __name__ == "__main__":
    main()
