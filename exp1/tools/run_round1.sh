#!/usr/bin/env bash
# Round 1（TEDn）的分尺寸排程。
#
# TEDn 的記憶體約 n^2.5，而配對大小的分佈右尾很長：
#   median 4498 node（22GB）／p90 6192（50GB）／max 10215（175GB）
#
# 所以不能用固定的平行度。實測教訓：
#   4 路 + 上限 6500 → 單一分片吃到 73GB、swap 31GB、一片被 OOM killer 殺掉
#   2 路 + 上限 6500 → 兩片都在 36GB 的配對上靜默死亡（2×36GB + 開銷 > 125GB）
#
# 分兩批：小配對 2 路平行、大配對單獨跑。
set -euo pipefail
cd "$(dirname "$0")/.."
PY=../olimpic-icdar24/.venv/bin/python   # 從 exp1/ 執行，上游 repo 在上一層
mkdir -p logs results

echo "=== 批次 1：≤5000 node（185 配對，單筆 ≤29GB，2 路平行）==="
for i in 0 1; do
  nohup $PY -u tools/score_round1.py --shard $i/2 --max-nodes 5000 \
      --out results/round1_small$i.json > logs/round1_small$i.log 2>&1 &
done
wait
# 批次 2 的上限是 8000 而不是最大的 10215：單執行緒的安全值。
#   est(8000)  ≈ 95GB   ← 125GB 機器可容納
#   est(10215) ≈ 175GB  ← **超過機器實體記憶體，必定 OOM**
# 超過 8000 的配對標記為 too_large 不計分，與轉換失敗同等處理（主表計最差分）。
echo "=== 批次 2：5000–8000 node（單執行緒，單筆 ≤95GB）==="
nohup $PY -u tools/score_round1.py --min-nodes 5000 --max-nodes 8000 \
    --out results/round1_large.json > logs/round1_large.log 2>&1 &
wait
echo "=== 合併分片，micro-average 聚合 ==="
$PY tools/score_round1.py --merge results/round1_small0.json results/round1_small1.json \
    results/round1_large.json --out results/round1_scores.json
echo "全部完成"
