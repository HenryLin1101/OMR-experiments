# OMR Scenario Benchmark

比較現成 OMR 模型＋原生表示法＋轉換流程在不同樂譜情境下的品質與可用性。

保留 ABC、Kern、LMX 原始輸出；統一轉換為 MusicXML 進行評分與渲染；產生並排譜面與可匯出 CSV 的人工盲測頁。

## 目前功能

- JSONL 資料清單、檔案 hash、作品跨 split 檢查、共同 bbox 裁切。
- SMT、LEGATO、Zeus 官方 API 的獨立環境 adapter；模型資源相容性需分別試跑。
- 推論／轉換／渲染／評分狀態，失敗樣本不丟棄；不相容輸入範圍明確標記。
- MusicDiff OMR-NED（包含 voicing/lyrics）、音符事件 F1、情境分組 CSV。
- Verovio SVG 多頁渲染、正確原生標註 roundtrip 基準。
- 離線 review.html，隱藏模型名稱及自動分數；人工評分、修正時間、操作次數與 CSV 匯出。

## 本機快速驗證

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[data]'
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/omrbench demo --output runs/demo
```

開啟 `runs/demo/review.html`。Demo 是自行產生的正確／錯音／無法解析 fixtures，**不是模型辨識成果**。已存在的 run 目錄不覆寫，重跑請换名稱。

## 真實資料

```bash
.venv/bin/omrbench import-hf \
  --dataset guangyangmusic/OpenScore-Lieder \
  --revision 23aeec1819f459e22fc27e1950b19a8e5187fc33 \
  --split test --image-column image_mscore \
  --score-regex '^(.*?)[ _-][0-9]+(?:\.[^.]+)?$' \
  --texture piano --condition rendered --scope page \
  --output data/lieder-rendered --limit 2
```

先檢查資料的 filename 形式，調整 score-regex（單一 capture group）讓同一作品的各頁有相同 score_id；若不符合，工具會停止。`image_imslp` 是掃描/PDF 衍生影像，不能稱為真實手機拍攝。Import 固定 HF revision 並保存来源 filename。其他資料參照 [資料集表](docs/DATASETS.md)。

目前 Lieder 為 gated dataset，需先核准並以同一帳號登入，見 [存取說明](docs/HF_ACCESS.md)。

## 模型與實驗

模型各用獨立 Python 環境；先按 [環境說明](docs/SETUP.md) 安裝，再改 `configs/models.example.json` 路徑、checkpoint、版本與支援範圍。

```bash
.venv/bin/omrbench validate data/lieder-rendered/manifest.jsonl
.venv/bin/omrbench run \
  --manifest data/lieder-rendered/manifest.jsonl \
  --config configs/kai-legato.json \
  --output runs/lieder-legato-pilot
```

命令從 repo 根目錄執行；command 為 argv 陣列，不用 shell。adapter 只接收影像與输出路徑，不能讀 gold。每筆模型重新載入，适合 pilot；耗時要區分 startup 與 inference。完整實驗設計見 [實驗規範](docs/PROTOCOL.md)。

## Manifest 格式

每行一筆 JSON，路径相對 manifest 所在目錄：

```json
{"id":"piece01-page01","score_id":"piece01","dataset":"my-dataset","revision":"sha-or-release","split":"test","texture":"piano","condition":"scanned","scope":"page","image":"images/page01.png","reference":"labels/page01.musicxml","training_overlap":"unknown"}
```

可加 `native_reference` 和 `native_format`（abc/kern/lmx）測量正確標註的轉換損失。system 可加 `bbox: [left, top, right, bottom]`，reference 必須正好對應裁切區域。

## 人工評分整合

兩位評分者分別匯出 CSV 後，由管理者解盲合併：

```bash
.venv/bin/python scripts/merge_reviews.py --run runs/lieder-legato-pilot \
  --reviews reviews-R1.csv reviews-R2.csv --output reviews-joined.csv
```

## 結果

| 檔案 | 內容 |
|---|---|
| `results.json` / `results.csv` | 每樣本、模型、階段狀態與自動指標 |
| `summary.json` / `summary.csv` | 情境統計，成功率與失敗處理分開 |
| `provenance.json` | 設定、資料 hash、版本 |
| `predictions/` | 原生輸出、轉換檔、渲染、命令與 log |
| `review.html` | 離線人工盲測與 CSV 匯出 |
| `blind-map.json` | 模型對照；評分完成後才揭露 |

`note_f1` 使用 written pitch、collapse ties、不展開反覆；並不是完整 MIDI 播放等價評分。`measure_f1` 並列報告，起始時間以小節為準，避免單一節奏錯誤造成整份錯位，定義見 [實驗規範](docs/PROTOCOL.md)。跨格式不直接比較原生 SER。模型權重與資料不放進 Git；第三方資料與模型授權各自遵守。

## 驗證狀態

2026-10-16 完成 [Zeus 解碼器對照](docs/ZEUS_DECODER_ABLATION.md)：固定 456 筆已保存 LMX，不重新推論，原始 Delinearizer 讓 133 筆舊失敗可評分；其中 132 筆仍有時間結構旗標。可評分不等於語意正確，原成功案例 OMR-NED 不變。詳見獨立報告，不覆寫原基準。

本機 8 個回歸測試通過；kai 已完成 Lieder 配對頁面 40 次與 OLiMPiC 十作品 systems 30 次推論，包含轉換失敗保留，2026-10-12 重跑結果逐位相同。分數及初步判斷見 [十作品結果](docs/PILOT_10.md)，SMT++ 失敗原因見 [SMT++ 診斷](docs/SMTPP_DIAGNOSIS.md)，Lieder 切成 system 的三模型結果見 [Lieder system](docs/LIEDER_SYSTEMS.md)，全部 64 頁、訓練重疊稽核與曲目層級信賴區間見 [Lieder 全部 64 頁](docs/LIEDER_ALL_64.md)，較早流程驗證見 [部署記錄](docs/DEPLOYMENT.md)。候選設定不得當作已完成的全模型 benchmark。

## 官方 OLiMPiC 共同測試

官方掃描 release 可直接下載，不需 Hugging Face 登入：
https://github.com/ufal/olimpic-icdar24/releases/tag/datasets

解壓後，使用原始 test 清單建立 manifest：

```bash
.venv/bin/python scripts/import_olimpic.py \
  --root data/olimpic/olimpic-1.0-scanned \
  --output data/olimpic-pilot --split test --limit 2 --one-per-score
.venv/bin/omrbench run --manifest data/olimpic-pilot/manifest.jsonl \
  --config configs/kai-three-models.json --output runs/olimpic-three-model-pilot
```

正式擴大時換新 output 目錄，移除 `--limit`；`--one-per-score` 適合 pilot，完整 system benchmark 可移除。目前系統間可比較品質，但 Zeus 是 CPU，耗時不能與 GPU 模型直接排名。

## 十作品配對試跑

Lieder 已可透過核准的 kai HF 帳號下載。配對測試使用 10 個曲目的來源 PDF 頁面與乾淨渲染頁面，共 20 張影像、兩模型 40 次推論；OLiMPiC 擴大為 10 作品、三模型 30 次推論。選樣規則、資料切分與完整命令見 [試跑規範](docs/PILOT_10.md)。結果完成後使用 `scripts/summarize_pilot.py` 記錄失敗數、長度上限與配對差值。
