"""Stage 5 用的統計函式（只依賴 numpy；正確性見 tools/test_stats.py）。

樣本都很小（每格 ≤ 20），所以一律用精確法或 bootstrap，不用常態近似。
"""
import math
import zlib

import numpy as np

Z95 = 1.959963984540054
B = 10_000


def rng_for(label):
    """每個 bootstrap 用自己的固定 seed（由標籤決定），重跑結果相同、彼此不共用重抽樣式。"""
    return np.random.default_rng(zlib.crc32(label.encode()))


# ── 比例 ──

def wilson(k, n):
    if n == 0:
        return None
    p = k / n
    d = 1 + Z95**2 / n
    c = (p + Z95**2 / (2 * n)) / d
    h = Z95 * math.sqrt(p * (1 - p) / n + Z95**2 / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def _binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p**i * (1 - p)**(n - i) for i in range(k + 1))


def _bisect(f, lo=0.0, hi=1.0):
    """f 在 [lo, hi] 上單調遞增且跨過 0。"""
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return (lo + hi) / 2


def clopper_pearson(k, n, alpha=0.05):
    if n == 0:
        return None
    lo = 0.0 if k == 0 else _bisect(lambda p: (1 - _binom_cdf(k - 1, n, p)) - alpha / 2)
    hi = 1.0 if k == n else _bisect(lambda p: alpha / 2 - _binom_cdf(k, n, p))
    return lo, hi


# ── bootstrap ──

def bootstrap_mean(x, label):
    """以觀察單位重抽的平均數 percentile 95% CI。"""
    x = np.asarray(x, float)
    if len(x) < 2:
        return None
    idx = rng_for(label).integers(0, len(x), (B, len(x)))
    return tuple(np.percentile(x[idx].mean(1), [2.5, 97.5]))


def bootstrap_mean_diff(x, y, label):
    """兩組獨立樣本 mean(x) − mean(y) 的 95% CI（各自重抽）。"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 2 or len(y) < 2:
        return None
    rng = rng_for(label)
    mx = x[rng.integers(0, len(x), (B, len(x)))].mean(1)
    my = y[rng.integers(0, len(y), (B, len(y)))].mean(1)
    return tuple(np.percentile(mx - my, [2.5, 97.5]))


def bootstrap_clusters(clusters, stat, label):
    """以 cluster（例如頁）為單位重抽；stat 收 cluster 串列、回傳數字（無法計算時回傳 None）。"""
    rng = rng_for(label)
    n = len(clusters)
    vals = [stat([clusters[i] for i in rng.integers(0, n, n)]) for _ in range(B)]
    vals = [v for v in vals if v is not None]
    return (tuple(np.percentile(vals, [2.5, 97.5])) if vals else None), B - len(vals)


# ── 檢定 ──

def sign_flip_p(diffs):
    """配對差的 sign-flip 精確置換檢定（雙尾），檢定量是差的總和。

    差值都是 0.5 的倍數（分數或兩人平均），換成整數後用捲積求出 2^n 種翻號的精確分佈。
    """
    d = [round(2 * v) for v in diffs]
    if any(abs(2 * v - k) > 1e-9 for v, k in zip(diffs, d)):
        raise ValueError(f"差值不是 0.5 的倍數：{diffs}")
    off = sum(abs(k) for k in d)
    dist = np.zeros(2 * off + 1)
    dist[off] = 1.0
    for k in d:
        k = abs(k)
        if k:
            dist = (np.roll(dist, k) + np.roll(dist, -k)) / 2   # 範圍夠大，roll 不會繞回
    t = abs(sum(d))
    sums = np.arange(-off, off + 1)
    return float(dist[np.abs(sums) >= t].sum())


def mcnemar_exact(b, c):
    """不一致配對數 b、c 的精確 McNemar（雙尾二項）。"""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * _binom_cdf(min(b, c), n, 0.5))


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - r) * ps[i]))
        adj[i] = run
    return adj


# ── 一致性 ──

def krippendorff_alpha(units, level="ordinal"):
    """units：每個單位一串評分（缺值用 None）。只有 ≥ 2 個評分的單位進入計算。

    依 Krippendorff (2011) "Computing Krippendorff's alpha-reliability" 的 coincidence matrix 算法。
    """
    units = [[v for v in u if v is not None] for u in units]
    units = [u for u in units if len(u) >= 2]
    vals = sorted({v for u in units for v in u})
    if len(vals) < 2:
        return None
    ix = {v: i for i, v in enumerate(vals)}
    o = np.zeros((len(vals), len(vals)))
    for u in units:
        for a in range(len(u)):
            for b in range(len(u)):
                if a != b:
                    o[ix[u[a]], ix[u[b]]] += 1 / (len(u) - 1)
    nc = o.sum(1)
    n = nc.sum()
    v = np.array(vals, float)
    if level == "nominal":
        d2 = 1.0 - np.eye(len(vals))
    elif level == "interval":
        d2 = (v[:, None] - v[None, :]) ** 2
    elif level == "ordinal":
        cum = np.cumsum(nc)
        d2 = np.zeros_like(o)
        for c in range(len(vals)):
            for k in range(len(vals)):
                lo, hi = min(c, k), max(c, k)
                s = cum[hi] - (cum[lo - 1] if lo else 0) - (nc[c] + nc[k]) / 2
                d2[c, k] = s * s
    else:
        raise ValueError(level)
    do = (o * d2).sum() / n
    de = (np.outer(nc, nc) * d2).sum() / (n * (n - 1))
    return float(1 - do / de)


def _ranks(x):
    """平均名次（並列取平均）。"""
    _, inv, cnt = np.unique(np.asarray(x, float), return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - (cnt - 1) / 2)[inv]


def spearman(x, y):
    """Spearman ρ（並列用平均名次）；任一邊沒有變異時回傳 None。"""
    rx, ry = _ranks(x), _ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


def kendall_tau_b(x, y):
    """Kendall τ-b（處理並列）；任一邊全部並列時回傳 None。"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    dx = np.sign(x[:, None] - x[None, :])
    dy = np.sign(y[:, None] - y[None, :])
    iu = np.triu_indices(len(x), 1)
    dx, dy = dx[iu], dy[iu]
    denom = math.sqrt((dx != 0).sum() * (dy != 0).sum())
    return None if denom == 0 else float((dx * dy).sum() / denom)


def cohen_kappa(a, b):
    """兩位評分者在同一批單位上的 Cohen's κ（名目）。期望一致度為 1 時回傳 None。"""
    cats = sorted(set(a) | set(b))
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return None if pe == 1 else (po - pe) / (1 - pe)


def pabak(a, b):
    """二元資料的 prevalence-adjusted bias-adjusted κ = 2·po − 1。"""
    return 2 * sum(x == y for x, y in zip(a, b)) / len(a) - 1
