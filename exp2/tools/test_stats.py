"""tools/stats.py 的測試。用法（在 exp2/ 底下）：.venv/bin/python tools/test_stats.py

參考值來源：
- Krippendorff (2011) "Computing Krippendorff's alpha-reliability" 的 4 位觀察者 × 12 單位範例
  （公開值 nominal 0.743、ordinal 0.815、interval 0.849）。
- 其餘數值以 scipy 1.14.1 的 binomtest、spearmanr、kendalltau 與 krippendorff 0.8.1 在臨時環境算出（2026-10-16），
  不裝進專案 venv。
"""
import itertools
import sys
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools import stats  # noqa: E402

N = None
K2011 = [[1, 2, 3, 3, 2, 1, 4, 1, 2, N, N, N],
         [1, 2, 3, 3, 2, 2, 4, 1, 2, 5, N, 3],
         [N, 3, 3, 3, 2, 3, 4, 2, 2, 5, 1, N],
         [1, 2, 3, 3, 2, 4, 4, 1, 2, 5, 1, N]]
RAND_A = [3, 3, 4, 5, 1, 1, 5, 5, 2, 2, 5, 3, 2, 5, 2, 3, 4, 3, 1, 1, 5, 4, 5, 3, 5, 2, 3, 4, 1, 2,
          1, 3, 5, 1, 2, 3, 5, 2, 3, 2, 1, 4, 1, 2, 3, 3, 1, 5, 4, 5, 1, 1, 1, 1]
RAND_B = [5, 5, 5, 5, 5, 2, 5, 5, 1, 1, 5, 3, 2, 5, 2, 3, 5, 4, 1, 1, 5, 4, 5, 3, 5, 1, 3, 4, 2, 3,
          1, 3, 5, 1, 2, 4, 5, 2, 4, 2, 2, 5, 1, 1, 3, 4, 1, 5, 5, 5, 2, 3, 2, 4]


def close(x, y, tol=1e-5):
    assert abs(x - y) < tol, (x, y)


def test_krippendorff():
    units = list(zip(*K2011))
    for level, ref in [("nominal", 0.743421), ("ordinal", 0.815388), ("interval", 0.849107)]:
        close(stats.krippendorff_alpha(units, level), ref)
    close(stats.krippendorff_alpha(list(zip(RAND_A, RAND_B))), 0.7775659255549063, 1e-12)
    assert stats.krippendorff_alpha([[5, 5], [5, 5]]) is None   # 只有一種值，α 無定義


def test_proportions():
    for k, n, cp, wi in [(1, 8, (0.00316, 0.52651), (0.022417, 0.470888)),
                         (0, 6, (0.0, 0.459258), (0.0, 0.390334)),
                         (6, 6, (0.540742, 1.0), (0.609666, 1.0)),
                         (4, 5, (0.283582, 0.994949), (0.375535, 0.963776)),
                         (7, 20, (0.153909, 0.592189), (0.181192, 0.567146))]:
        for got, ref in [(stats.clopper_pearson(k, n), cp), (stats.wilson(k, n), wi)]:
            close(got[0], ref[0]), close(got[1], ref[1])


def test_tests():
    close(stats.mcnemar_exact(2, 9), 0.0654296875, 1e-12)
    # sign-flip：與逐一列舉 2^n 種翻號比對（含 0.5 的倍數與 0）
    for d in [[1, 2, 0, -1, 3], [0.5, 1.5, -0.5, 2, 1, 0, 4], [-1, -1, -1], [2.5]]:
        t = abs(sum(d))
        ref = sum(abs(sum(s * x for s, x in zip(signs, d))) >= t - 1e-9
                  for signs in itertools.product([1, -1], repeat=len(d))) / 2 ** len(d)
        close(stats.sign_flip_p(d), ref, 1e-12)
    assert stats.sign_flip_p([0, 0]) == 1.0
    assert stats.holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_kappa():
    a, b = [1, 1, 0, 0, 1, 0], [1, 0, 0, 0, 1, 1]
    # po = 4/6、pe = 0.5 → κ = 1/3；PABAK = 2·4/6 − 1
    close(stats.cohen_kappa(a, b), 1 / 3, 1e-12)
    close(stats.pabak(a, b), 1 / 3, 1e-12)
    assert stats.cohen_kappa([1, 1], [1, 1]) is None


def test_rank_correlation():
    x = [5, 4, 4, 3, 5, 5, 1, 2, 5, 4, 3, 5]
    y = [0.0, 0.1, 0.05, 0.3, 0.0, 0.02, 0.9, 0.4, 0.0, 0.1, 0.2, 0.01]
    close(stats.spearman(x, y), -0.9637559975303919, 1e-12)
    close(stats.kendall_tau_b(x, y), -0.915810939779251, 1e-12)
    close(stats.spearman([1, 2, 3, 4, 5], [5, 6, 7, 8, 7]), 0.8207826816681233, 1e-12)
    close(stats.kendall_tau_b([1, 2, 3, 4, 5], [5, 6, 7, 8, 7]), 0.7378647873726218, 1e-12)
    assert stats.spearman([1, 2], [3, 3]) is None


def test_bootstrap_reproducible():
    x = [5, 4, 4, 3, 5, 5, 1]
    assert stats.bootstrap_mean(x, "t") == stats.bootstrap_mean(x, "t")
    lo, hi = stats.bootstrap_mean(x, "t")
    assert lo < sum(x) / len(x) < hi
    assert stats.bootstrap_mean([5], "t") is None


if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for f in tests:
        f()
    print(f"{len(tests)} 組測試全部通過")
