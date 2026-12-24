# OMR 評估研究：三項實驗的程式與結果

| 實驗 | 問題 |
|---|---|
| [`exp1/`](exp1/README.md) | 同一批模型、同一批測試資料，換了表示法與評估指標之後，模型排名會不會改變？ |
| [`exp2/`](exp2/README.md) | MusicXML、ABC、`**kern`、LMX 之間的現有轉換工具，品質如何？（人工評分＋自動指標）|

| [`exp3/`](exp3/README.md) | 面對排版或掃描的鋼琴譜，輸入為 system 或整頁時，應如何選擇 LEGATO、Zeus 或 SMT++？ |

各實驗的資料、方法、結果與限制見各自的 README。下方列出重算統計及重跑實驗的入口。

## 目錄

```
├── setup.sh        實驗一、二的環境重建（Linux）：下載上游 repo、套用 patch、建立虛擬環境、下載權重
├── patches/        我們對上游 repo（LEGATO、OLiMPiC）的修改
├── exp1/
│   ├── tools/      實驗一程式
│   └── results/    實驗一結果（JSON）與測試集的頁面 ID
├── exp2/
│   ├── tools/      實驗二程式
│   ├── rating/     人工評分用的網頁
│   ├── results/    實驗二結果（JSON、tables.md）與匿名評分（R1、R2）
│   └── requirements.txt
└── exp3/
    ├── scripts/、adapters/、omrbench/  資料準備、模型推論、轉換與評分
    ├── configs/                     system、整頁及解碼器對照設定
    ├── docs/results/                逐筆結果與統計
    └── final_results.csv             論文正式結果與 SMT++ 先導結果
```

## 不需要資料集就能執行的部分

以下步驟使用各實驗已保存的結果，無須下載資料集或執行模型推論。

實驗三只需要 Python 3.10+ 標準函式庫。從 repo 根目錄執行下列指令，會重算並核對 12 組統計：

```bash
cd exp3
python3 verify_results.py   # → final_results.csv
```

實驗一、二的指令從 repo 根目錄開始：

```bash
# 實驗二環境（Python 3.12）
cd exp2
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python tools/test_stats.py        # 統計函式的測試
.venv/bin/python tools/analyze.py           # → results/analysis/

# 實驗一的排名分析只需要 numpy，可以共用同一個環境
cd ../exp1
# page_status.json 只有頁面 ID 與 LEGATO 的生成狀態，用來代替沒附上的 data/
../exp2/.venv/bin/python tools/rank_analysis.py --test-set results/page_status.json
../exp2/.venv/bin/python tools/bootstrap_ranks.py --test-set results/page_status.json \
    --legato-pred results/page_status.json
```

## 未附上的內容

| 內容 | 取得方式 |
|---|---|
| SMB 資料集（實驗一全部、實驗二的 kern 來源）| <https://huggingface.co/datasets/PRAIG/SMB>。需要個人申請，授權為 CC BY-NC 4.0，因此不附上資料、裁切圖與模型預測 |
| OLiMPiC scanned（實驗二 MusicXML 鋼琴譜、LMX）| `./setup.sh datasets` |
| PDMX（實驗二 MusicXML 單聲部）| <https://zenodo.org/records/15571083>：`mxl.tar.gz` 放到 `exp2/data/pdmx/dl/`；`subset_paths.tar.gz` 解壓到 `exp2/data/pdmx/subset_paths/`（清單的路徑是 `subset_paths/subset_paths/*.txt`）|
| Nottingham Music Database（實驗二 ABC）| <https://abc.sourceforge.net/NMD/>：13 個 `.txt` 放到 `exp2/data/nmd/dl/`，不含 Ashover 集 |
| 上游原始碼與模型權重 | `./setup.sh`（版本固定在特定 commit）|

抽到的樣本 ID 在 `exp1/results/phase1_page_sample_ids.txt` 和 `exp2/results/source_ids.json`。

## 實驗一、二的完整環境

```bash
./setup.sh             # 需先 hf auth login，並取得 meta-llama/Llama-3.2-11B-Vision 的存取權
./setup.sh datasets    # OLiMPiC scanned
```

各虛擬環境的 Python 與套件版本不同，不能互換：

| 環境 | Python | 用途 |
|---|---|---|
| `legato/.venv`（`legato/venv` 是指向它的連結）| 3.12 | LEGATO 推論、Round 2／3 計分、排名分析 |
| `SMT/.venv` | 3.12 | SMT++ 推論 |
| `olimpic-icdar24/.venv` | 3.11 | Zeus 推論、測試集、格式轉換、Round 1 計分（music21 必須是 10.5.0）|
| `exp2/.venv` | 3.12 | 實驗二 |

另外需要自行安裝的工具：

- **humextra**（commit `3247806`）與 **humlib**（commit `df7fdc2`）：從 <https://github.com/craigsapp> 取得，放在本資料夾根目錄並編譯。需要的執行檔是 `humextra/bin/{hum2abc,hum2xml}` 與 `humlib/bin/musicxml2hum`。
- **Vree 的 abc2xml 268、xml2abc 177**（實驗二）：下載網址與 sha256 在 `exp2/results/tool_versions.json`，分別解壓到 `exp2/data/vendor/abc2xml-268/` 和 `exp2/data/vendor/xml2abc-177/`。
- **渲染器**（實驗二）：MuseScore 4.7.5、abcm2ps 8.14.18、rsvg-convert。MuseScore 的路徑寫在 `exp2/tools/render.py` 的 `MSCORE`，預設是 macOS Homebrew 的位置，其他系統要修改。

## 實驗一：執行順序

所有指令都在 `exp1/` 底下執行。

| 步驟 | 指令 | 說明 |
|---|---|---|
| 1. 測試集 | `../olimpic-icdar24/.venv/bin/python tools/build_smb_pageset.py` | 從 SMB 抽出 118 頁 |
| | `../legato/venv/bin/python tools/build_abc_gt.py` | 量 ABC 標準答案的長度，用來決定 LEGATO 的 `max_length` |
| 2. 推論 | `../SMT/.venv/bin/python tools/smt_infer.py` | 需要 GPU |
| | `../legato/venv/bin/python tools/legato_infer.py --fp16` | 需要 GPU |
| | `../olimpic-icdar24/.venv/bin/python tools/zeus_infer.py` | CPU 即可 |
| 3. 格式轉換 | `../olimpic-icdar24/.venv/bin/python tools/build_round_inputs.py` | 把標準答案與預測轉成各輪的表示法 |
| | `../olimpic-icdar24/.venv/bin/python tools/build_round3_canonical.py` | Round 3 的 ABC 正規化 |
| 4. 計分 | `tools/run_round1.sh` | MusicXML＋TEDn；約 24 CPU 小時，需要約 128GB 記憶體 |
| | `../legato/venv/bin/python tools/score_round2.py` | `**kern`＋OMR-NED |
| | `../legato/venv/bin/python tools/score_round3.py` | ABC＋CER／SER／LER |
| 5. 排名 | `../legato/venv/bin/python tools/rank_analysis.py` | 各輪排名 |
| | `../legato/venv/bin/python tools/bootstrap_ranks.py` | 名次差距與翻盤的 bootstrap |

被上述步驟呼叫的模組：`convert.py`、`kern_to_musicxml.py`、`normalize_kern.py`、`repair_kern.py`、`canonical_abc.py`、`strip_slurs.py`。
`build_smb_testset.py` 產生的是 region 層級的測試集，供實驗二抽樣使用。

## 實驗二：執行順序

所有指令都在 `exp2/` 底下，用 `.venv/bin/python` 執行。

| 步驟 | 腳本 | 說明 |
|---|---|---|
| 0. 前置 | 在 `exp1/` 執行 `../olimpic-icdar24/.venv/bin/python tools/build_smb_testset.py` | kern 鋼琴譜的抽樣來源 |
| | `tools/smoke_test.py` | 可省略；確認每個轉換工具都能執行。會用到實驗一步驟 3 的產出 |
| 1. 來源集 | `tools/build_sources.py` | 5 個來源集，各 20 個樣本 |
| 2. 轉換 | `tools/run_conversions.py` | 每個工具 × 對應的來源集 |
| 3. 渲染 | `tools/render_all.py` | 標準答案與轉換結果畫成 PNG |
| 4. 人工評分 | `tools/build_rating_pack.py` | 產生匿名題目包，評分者用瀏覽器打開 |
| | `tools/reassign_raters.py` | 把題目改成兩位評分者的分配，實驗時執行過一次 |
| 5. 自動指標 | `tools/auto_metrics.py` | musicdiff 的 OMR-NED |
| 6. 渲染器稽核 | `tools/render_audit.py` | 找出渲染器沒畫出來、可能被誤扣分的內容 |
| 7. 分析 | `tools/analyze.py` | 產生 `results/analysis/`，包含統計表與圖 |

其他模組：`converters.py`（所有受測工具的登記表）、`py_tools.py`、`olimpic_linearize.py`、`render.py`、`stats.py`、`test_stats.py`。

## 實驗三：依輸入情境選擇 OMR 模型

從 [實驗三 README](exp3/README.md) 可查看正式 system、整頁評估及 SMT++ 先導測試的數據、分母和解讀限制。

| 步驟 | 程式或設定 | 結果 |
|---|---|---|
| OpenScore Lieder 配對與 system 裁切 | [匯入資料](exp3/scripts/import_lieder_pilot.py)、[裁切工具](exp3/scripts/cut_lieder_systems.py) | [選樣紀錄](exp3/docs/results/lieder-all-64/selection.json) |
| 三模型 system 辨識 | [模型設定](exp3/configs/kai-lieder-all-systems.json)、[推論轉接程式](exp3/adapters/infer.py) | [逐筆結果（舊 Zeus 解碼器）](exp3/docs/results/lieder-all-64/systems/results.csv) |
| Zeus 原始解碼器重評 | [重評設定](exp3/configs/kai-zeus-original-decoder.json)、[解碼程式](exp3/adapters/convert_original_lmx.py) | [最終統計與解碼器對照](exp3/docs/results/zeus-decoder-ablation/decoder-comparison.json) |
| LEGATO 正式整頁評估 | [整頁設定](exp3/configs/kai-lieder-all-pages-legato.json) | [整頁統計](exp3/docs/results/lieder-all-64/pages-legato/bootstrap-clean.json) |
| SMT++ 整頁先導測試 | [原尺寸設定](exp3/configs/kai-lieder-paired.json)、[放大設定](exp3/configs/kai-smtpp-lieder-upscale.json) | [失敗診斷](exp3/docs/SMTPP_DIAGNOSIS.md) |

[最終結果 CSV](exp3/final_results.csv) 採用原始官方解碼器的 Zeus 分數。完整重跑請依 [實驗三的獨立環境設定](exp3/docs/SETUP.md) 與 [執行指令](exp3/docs/LIEDER_ALL_64.md)。OpenScore Lieder 需向 Hugging Face 申請資料存取權，模型權重需另外取得。根目錄的 `setup.sh` 用於實驗一、二。

## 備註

- 程式註解中提到的 `CLAUDE.md`、`*_spec.md`、`*_plan.md`、`*_session摘要.md` 是內部工作紀錄，沒有附上，不影響執行。
- 部分工具轉換失敗是實驗結果的一部分。例如 `verovio:xml2kern` 在 20 個鋼琴譜樣本上全部當掉。
