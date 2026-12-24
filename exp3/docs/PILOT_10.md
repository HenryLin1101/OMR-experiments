# 十作品擴大試跑

## 固定設計

- Lieder 固定 revision `23aeec1819f459e22fc27e1950b19a8e5187fc33`，選取 10 個曲目、來自 9 份 IMSLP 出版來源；每曲目首個資料頁。優先涵蓋不同出版來源，再補其他曲目。這是便利選樣，並非隨機代表性樣本。
- 每頁的 `image_imslp` 與 `image_mscore` 配對，各跑 SMT++ / Kern、LEGATO / ABC，共 40 次推論。`source-pdf` 指 PDF／掃描來源；不能宣稱它是實際相機拍攝。此資料已遮去人聲，僅測鋼琴，不測歌詞。
- 來源版與重新渲染版也可能有字型、排版與換行差異；配對結果描述兩種影像來源下的流程表現，不能將差值全歸因於掃描雜訊。
- Hugging Face 的 `train` 是這份公開評估資源的封裝 split。manifest 標為研究用 `evaluation` 並保留 `source_split: train`，不虛構官方 test 切分。各模型的訓練重疊仍需另查。
- Lieder 的同一出版來源共用保守的 score_id，另存 composition_id；未來 bootstrap 或 split 不將這些相關樣本視為獨立來源。
- OLiMPiC 使用官方 `samples.test.txt` 前 10 個不同作品，各取一個 system；三模型共同影像，共 30 次推論。包含初版兩筆，不是新增 10 筆。
- 沿用先前 checkpoint、greedy decoding、嚴格 parser 及前處理。LEGATO max_length 2048；SMT 使用官方 checkpoint maxlen。撞到上限另記，不默默改參數。Zeus 只測 system，CPU；兩模型用 GPU，不比較耗時排名。

## 在 kai 重現

```bash
cd /home/allegro/omr-scenario-benchmark
.venv/bin/python scripts/import_lieder_pilot.py --output data/lieder-paired-10
.venv/bin/python scripts/import_olimpic.py --root data/olimpic/olimpic-1.0-scanned --output data/olimpic-system-10 --limit 10 --one-per-score
.venv/bin/python -m omrbench.cli run --manifest data/lieder-paired-10/manifest.jsonl --config configs/kai-lieder-paired.json --output runs/lieder-paired-10
.venv/bin/python -m omrbench.cli run --manifest data/olimpic-system-10/manifest.jsonl --config configs/kai-three-models.json --output runs/olimpic-system-10
.venv/bin/python scripts/summarize_pilot.py runs/lieder-paired-10
.venv/bin/python scripts/summarize_pilot.py runs/olimpic-system-10
```

既有 data / run 目錄禁止覆寫；重跑時指定新的 output。兩輪依序執行，避免爭用 GPU。

每輪產生 results、scenario summary、長度上限／失敗統計、盲測 HTML。配對差值僅用兩種影像都有分數的頁面，必須連同分母與失敗率報告。此 pilot 不足以做整體模型或表示法排名。

## 2026-10-10 整理結果（10 月 9 日執行）

兩輪皆完成，70/70 推論成功執行。以下分數只平均可評分樣本，失敗不當成成功。

| 資料集 | 影像來源 | 範圍 | 組合 | 可評分／總數 | OMR-NED ↓ | 音符 F1 ↑ |
|---|---|---|---|---:|---:|---:|
| Lieder | source-pdf | page | smtpp-kern | 2/10 | 0.8138 | 0.0048 |
| Lieder | typeset | page | smtpp-kern | 2/10 | 0.9078 | 0.0061 |
| Lieder | source-pdf | page | legato-abc | 10/10 | 0.3601 | 0.3936 |
| Lieder | typeset | page | legato-abc | 10/10 | 0.1849 | 0.5361 |
| OLiMPiC | scanned | system | smtpp-kern | 1/10 | 0.1822 | 0.5736 |
| OLiMPiC | scanned | system | legato-abc | 10/10 | 0.6913 | 0.0244 |
| OLiMPiC | scanned | system | zeus-lmx | 8/10 | 0.0792 | 0.8557 |

### 判斷與限制

- Lieder 的 LEGATO 10 組配對都可評分：乾淨版減來源版的平均音符 F1 為 +0.1425，平均 OMR-NED 為 -0.1752。這是影像來源配對的描述性結果；包含排版差異，非純粹掃描雜訊的因果效果。LEGATO 這 20 筆沒有達到 2048 token 上限。
- SMT++ 的 Lieder 20 筆只有 4 筆可評分，且沒有任何一個曲目的兩種影像都可評分，因此無法計算同曲目的成功配對差值。7 筆達到官方 4352 個輸出 token 上限，應優先診斷解碼與解析問題，不宜直接擴大或歸因於 Kern 表示法。診斷結果見 [SMT++ 診斷](SMTPP_DIAGNOSIS.md)：失敗為模型輸出的 Kern 結構錯誤與領域外版面，非轉換器問題。
- OLiMPiC 的 Zeus 成功樣本品質最佳，但 2/10 在官方 LMX decoder 失敗：`Onset must be non-negative`。不能只用其成功 8 筆的平均值宣稱整體可靠。若採本框架的失敗填 1 約定，其平均錯誤代理值為 0.2633；此值不是官方 OMR-NED。
- LEGATO 在 system 的可解析率高，但音符 F1 低，且兩筆達到長度上限；整頁與 system 的表現需分開研究。不同資料集與訓練匹配程度同時改變，不能把跨資料集差值完全歸因於輸入範圍。
- 初步工作判斷：掃描鋼琴 system 優先研究 Zeus / LMX；Lieder 整頁優先研究 LEGATO / ABC；SMT++ / Kern 先做失敗診斷。這只適用於本次便利選樣、固定 checkpoint 與設定，不是整體模型或表示法排名。
- 人工評分尚未執行；模型訓練重疊尚未逐一核查。Zeus 為 CPU，其耗時不與 GPU 模型比較。

### 輸出與修復記錄

完整原生輸出、譜面和自包含 HTML 保留在 kai 與本機 `runs/lieder-paired-10`、`runs/olimpic-system-10`；GitHub 只發布 [數值結果](results/pilot-10)，不重發資料影像或模型權重。

初版外部 converter 的 prediction / gold-roundtrip 共用 conversion-log，造成 Zeus 的 prediction 錯誤 log 被 gold 覆蓋。已修成依輸出檔名分開 log，並新增回歸測試。使用同一批原生 LMX 重新執行 10 筆診斷轉換，成功／失敗均与原結果一致，補存 `diagnostic-prediction-conversion-log` 與 `conversion-diagnostics.json`；模型推論與分數未改動。

本機 5 個測試通過。人工盲測頁為 40 個 Lieder cases 與 30 個 OLiMPiC cases；評分後使用 merge_reviews.py 合併獨立評分者的 CSV。
