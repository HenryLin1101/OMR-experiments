# OMR Survey — 實驗三：不同輸入情境下的模型選擇

本套件供專題評分及成果核對，整理自 [omr-scenario-benchmark](https://github.com/HenryLin1101/omr-scenario-benchmark) 的 main branch，原始 commit 為 [fc6ce096ce9baa7ab0121192f5bd43cc3dd5ad61](https://github.com/HenryLin1101/omr-scenario-benchmark/commit/fc6ce096ce9baa7ab0121192f5bd43cc3dd5ad61)（2026-12-23 核對）。原始程式及結果保留，另附本 README、離線結果核對程式及彙整 CSV。

## 1. 研究目的與設計

針對鋼琴譜，比較三個現成端到端 OMR 模型在不同輸入情境中的表現及可用性。

- 模型與原生輸出：LEGATO / ABC、Zeus / LMX、SMT++ / `**kern`（system 使用放大輸入）。
- 影像來源：數位排版（typeset）與 IMSLP 來源 PDF（source-pdf，論文稱 scanned）。兩種影像可能有不同排版，差異不全由掃描雜訊造成。
- 輸入範圍：已裁切的 system（同一行共同演奏的鋼琴譜表）及 full page。
- 資料：LEGATO 釋出的 OpenScore Lieder 評估集，共 64 頁音樂內容、15 個曲目分組、兩種來源共 128 張頁面影像。裁切後有 456 張 system 影像。排除 4 個已識別的訓練重疊分組後，主分析為 11 個分組、374 張 system 影像及每種來源 51 頁。
- 評估：將各模型原生輸出轉為 MusicXML，以 MusicDiff 計算 OMR-NED（越低越好），並報告可評分比例。平均值只包含有成功評分的輸出，各單位等權重。原生表示法、模型、轉換方法作為整體比較。

## 2. 最終結果（論文與簡報對應）

### System（已裁切影像）

| 模型 / 表示法 | 排版可評分 | 排版 OMR-NED ↓ | 掃描可評分 | 掃描 OMR-NED ↓ |
|---|---:|---:|---:|---:|
| Zeus / LMX（原始官方 Delinearizer） | 194/194 | 0.214 | 180/180 | 0.236 |
| LEGATO / ABC | 194/194 | 0.302 | 177/180 | 0.438 |
| SMT++ / `**kern`（放大） | 83/194 | 0.336 | 68/180 | 0.366 |

### Full page（完整頁面正式評估）

| 模型 / 表示法 | 排版可評分 | 排版 OMR-NED ↓ | 掃描可評分 | 掃描 OMR-NED ↓ |
|---|---:|---:|---:|---:|
| LEGATO / ABC | 51/51 | 0.257 | 50/51 | 0.372 |
| Zeus / LMX | — | — | — | — |
| SMT++ / `**kern` | — | — | — | — |

— 表示這批完整評估集沒有報告該模型的結果。Zeus 本研究只測 system，未測自動切割與合併整頁的流程。SMT++ 有整頁能力，但另外進行的小規模試跑可評分率過低，因此未擴大到正式的 51 頁組別。

### SMT++ Full page 初步診斷（每種來源 10 頁）

| 設定 | 排版可評分 | 排版 OMR-NED ↓ | 掃描可評分 | 掃描 OMR-NED ↓ |
|---|---:|---:|---:|---:|
| 原始尺寸 | 2/10 | 0.908 | 2/10 | 0.814 |
| 放大 | 0/10 | — | 1/10 | 0.684 |

上述試跑使用不同分母，供診斷使用。Kern 結構錯誤使大量輸出無法完成轉換與評分。正式 system 與 full-page 結果也因樣本集合及評分單位不同，須分開解讀。

### 主要觀察與建議

- 已正確裁切的鋼琴 system 可考慮 Zeus，因其在兩種影像來源的平均 OMR-NED 最低。LEGATO 的掃描組與排版組平均差較大（0.136），Zeus 較小（0.022）。這些是組別均值的描述性差異。
- 若重視直接辨識整頁鋼琴譜，本研究支持 LEGATO。其在正式整頁評估有接近完整的評分覆蓋率。
- Zeus 最終結果採原始官方解碼器，固定模型已生成的 LMX，不重新推論。114 個新增可評分 system 中有 113 個仍有時間結構異常旗標，可評分率提升需與結構正確性分開解讀。
- 結論限於本次鋼琴資料、checkpoint 和轉換設定。訓練重疊排除僅涵蓋已辨識的重疊，人工譜面評分尚未完成。

## 3. 老師可以從哪裡核對各實驗？

下列連結皆指向套件內的檔案。每一個 results.csv 保留逐樣本結果與失敗狀態。

| 實驗／步驟 | 程式與設定 | 結果與說明 |
|---|---|---|
| Lieder 資料下載、配對、system 裁切 | [import_lieder_pilot.py](scripts/import_lieder_pilot.py)、[cut_lieder_systems.py](scripts/cut_lieder_systems.py) | [選樣紀錄](docs/results/lieder-all-64/selection.json)、[system 清單](docs/results/lieder-all-64/systems/manifest.jsonl)、[跳過影像](docs/results/lieder-all-64/systems/skipped.json)、[裁切說明](docs/LIEDER_SYSTEMS.md) |
| 三模型 system 主實驗 | [kai-lieder-all-systems.json](configs/kai-lieder-all-systems.json)、[infer.py](adapters/infer.py)、[core.py](omrbench/core.py) | [逐筆原始結果](docs/results/lieder-all-64/systems/results.csv)、[排除重疊後統計](docs/results/lieder-all-64/systems/bootstrap-clean.json)、[完整報告（舊 Zeus 解碼器）](docs/LIEDER_ALL_64.md) |
| Zeus 最終解碼器對照 | [kai-zeus-original-decoder.json](configs/kai-zeus-original-decoder.json)、[reuse_zeus_output.py](adapters/reuse_zeus_output.py)、[convert_original_lmx.py](adapters/convert_original_lmx.py)、[analyze_decoder_ablation.py](scripts/analyze_decoder_ablation.py) | [最終逐筆結果](docs/results/zeus-decoder-ablation/results.csv)、[排除重疊後前後比較（main_cohort）](docs/results/zeus-decoder-ablation/decoder-comparison.json)、[診斷報告](docs/ZEUS_DECODER_ABLATION.md) |
| LEGATO 正式整頁 | [kai-lieder-all-pages-legato.json](configs/kai-lieder-all-pages-legato.json)、[infer.py](adapters/infer.py)、[convert_abc.py](adapters/convert_abc.py) | [逐筆結果](docs/results/lieder-all-64/pages-legato/results.csv)、[排除重疊後統計](docs/results/lieder-all-64/pages-legato/bootstrap-clean.json) |
| SMT++ 整頁 10 頁先導與放大診斷 | [kai-lieder-paired.json](configs/kai-lieder-paired.json)、[kai-smtpp-lieder-upscale.json](configs/kai-smtpp-lieder-upscale.json)、[convert_smt_kern.py](adapters/convert_smt_kern.py)、[diagnose_kern.py](scripts/diagnose_kern.py)、[kern.py](omrbench/kern.py) | [原尺寸逐筆結果](docs/results/pilot-10/lieder-paired-10/results.csv)、[放大逐筆結果](docs/results/smtpp-diagnosis/lieder-upscale/results.csv)、[失敗診斷](docs/SMTPP_DIAGNOSIS.md) |
| 訓練重疊與統計 | [audit_training_overlap.py](scripts/audit_training_overlap.py)、[bootstrap_ci.py](scripts/bootstrap_ci.py)、[analyze_zeus_selection.py](scripts/analyze_zeus_selection.py) | [重疊稽核](docs/results/lieder-all-64/training-overlap.json)、[舊解碼器選擇偏差分析](docs/ZEUS_SELECTION.md) |
| 其他開發時的先導測試 | [import_olimpic.py](scripts/import_olimpic.py)、[import_fp_grandstaff.py](scripts/import_fp_grandstaff.py)、[kai-three-models.json](configs/kai-three-models.json) | [十作品試跑](docs/PILOT_10.md)、[FP-GrandStaff 診斷](docs/results/smtpp-diagnosis/fpgs-test-10/summary.csv) |

共用評估框架：

- [omrbench/cli.py](omrbench/cli.py)：CLI 入口（import、validate、run、demo）。
- [omrbench/core.py](omrbench/core.py)：資料檢查、推論調用、轉換、OMR-NED、音符 F1、狀態記錄。
- [adapters/infer.py](adapters/infer.py)：呼叫三模型的官方 API；[adapters/](adapters/) 包含轉換程式。
- [omrbench/report.py](omrbench/report.py)：產生並排譜面及人工檢查介面。
- [tests/test_benchmark.py](tests/test_benchmark.py)：框架回歸測試。

舊版報告含舊 Zeus 平均 0.201/0.208；最新值應以本 README 與 decoder-comparison.json 為準。

## 4. 無 GPU 即可驗證主表

解壓後於套件根目錄執行（Python 3.10+，僅標準函式庫）：

```bash
python3 verify_results.py
```

此程式直接讀取逐筆 CSV，利用原始 system 清單與頁面選樣紀錄重建曲目分組，排除四個已辨識重疊的分組，重算各模型可評分數與平均值，再與 repo 內原始統計檔核對。已附 [final_results.csv](final_results.csv)，供試算表檢視。這是已儲存結果的數值驗證。

## 5. 重跑模型與完整實驗

原始環境及指令：

- [README-original.md](README-original.md)：原始專案說明與本機 demo。
- [docs/SETUP.md](docs/SETUP.md)：三模型獨立環境、checkpoint 與套件。
- [docs/LIEDER_ALL_64.md](docs/LIEDER_ALL_64.md)：資料準備、裁切、三模型 system 及 LEGATO page 執行指令。
- [docs/ZEUS_DECODER_ABLATION.md](docs/ZEUS_DECODER_ABLATION.md)：原始官方解碼器版本與固定 LMX 的重評流程；需要前一輪保存的原生輸出。
- [docs/SMTPP_DIAGNOSIS.md](docs/SMTPP_DIAGNOSIS.md)：SMT++ 診斷的執行指令。
- [docs/PROTOCOL.md](docs/PROTOCOL.md)：指標與實驗規範。

完整推論需下載第三方資料和權重；OpenScore Lieder 需 Hugging Face 資料存取權，LEGATO／SMT++ 使用 GPU，Zeus 原實驗使用 CPU。config 含原實驗機路徑，須依執行環境調整。為避免重新散布第三方資料，本套件含版本化的原始程式、設定與衍生統計；不含資料影像、模型權重、完整原生推論檔、帳號憑證及虛擬環境。合成 demo 只能驗證程式流程。

資料與模型來源見 [docs/DATASETS.md](docs/DATASETS.md)、[docs/SETUP.md](docs/SETUP.md)。
