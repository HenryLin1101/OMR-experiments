# Lieder 整頁切成 system（2026-10-13）

十作品配對試跑的 20 張 Lieder 頁面切成鋼琴 system，三個流程都跑，讓 Zeus 也能讀 Lieder，並檢查 SMT++ 在 system 範圍是否可用。

## 切割方法

- 每個 system 的小節範圍取自 reference MusicXML 的 `<print new-system/new-page>`；OpenScore 轉譜保留原版換行，typeset 影像也依同樣換行渲染，所以同一曲目的 source-pdf 與 typeset 第 k 個 system 為同一段小節，可以配對。
- 影像位置用譜線偵測：保留長水平墨跡、小角度去斜、依最強譜線取相對門檻，五線成一譜表、兩譜表成一鋼琴 system。上下界取相鄰 system 中點；寬度用整頁。
- 偵測到的 system 數必須等於 reference 的換行數，否則整頁跳過並記錄，不猜測。20 頁中 18 頁成功，共 66 個 system；跳過 2 頁 source-pdf（`f7e1d954aef13017`、`d5c75984f482ef4a`）。8/10 曲目保有兩種影像。
- 裁切寫在 manifest `bbox`，三模型看相同區域。reference excerpt 以 music21 依小節索引切出，保留譜號、調號、拍號；66 個 excerpt 的小節數全部與預期相符。
- 此切割用 reference 的換行決定小節範圍，是評估用的共同裁切，不是可部署的自動整頁流程。

腳本：`scripts/cut_lieder_systems.py`；manifest 與跳過記錄：[results/lieder-systems-10](results/lieder-systems-10)。

## 結果

分數只平均可評分樣本；失敗另列。

| 組合 | 影像 | 可評分／總數 | OMR-NED ↓ | note_f1 ↑ | measure_f1 ↑ |
|---|---|---:|---:|---:|---:|
| legato-abc | source-pdf | 30/30 | 0.361 | 0.297 | 0.396 |
| legato-abc | typeset | 36/36 | 0.267 | 0.480 | 0.592 |
| zeus-lmx | source-pdf | 19/30 | 0.172 | 0.515 | 0.605 |
| zeus-lmx | typeset | 27/36 | 0.170 | 0.577 | 0.616 |
| smtpp-kern | source-pdf | 7/30 | 0.700 | 0.007 | 0.000 |
| smtpp-kern | typeset | 3/36 | 0.740 | 0.018 | 0.016 |
| smtpp-kern-upscale | source-pdf | 10/30 | 0.426 | 0.326 | 0.662 |
| smtpp-kern-upscale | typeset | 11/36 | 0.231 | 0.380 | 0.708 |

`smtpp-kern-upscale` 只改前處理：把小於 checkpoint maxw/maxh 的影像放大，是另一個流程設定，不取代 `smtpp-kern`。失敗填 1 的 OMR-NED（source-pdf／typeset）：LEGATO 0.361／0.267，Zeus 0.476／0.378，SMT++ 0.930／0.978，SMT++ upscale 0.809／0.765。

### 配對（typeset 減 source-pdf，同一 system）

| 組合 | 兩者皆可評分 | 音符 F1 差 | OMR-NED 差 |
|---|---:|---:|---:|
| legato-abc | 30/30 | +0.199 | -0.089 |
| zeus-lmx | 15/30 | +0.028 | +0.021 |
| smtpp-kern-upscale | 6/30 | +0.090 | -0.188 |

## 判斷

- **Zeus 在 Lieder system 上可評分時品質最高**（OMR-NED 約 0.17），且受掃描影響很小；但 20/66 被官方 LMX decoder 拒絕（19 筆 `Onset must be non-negative`，1 筆 note 無 pitch），與 OLiMPiC 的失敗型態相同。可靠度是 Zeus 的主要問題。
- **LEGATO 全部可評分**，但 system 範圍的品質不比整頁好（typeset 整頁 OMR-NED 0.185、F1 0.536），且對掃描最敏感（F1 差 +0.20）。
- **SMT++ 需要放大才可用**：原尺寸下 30/66 撞到長度上限，只有 10/66 可評分；放大到 checkpoint 尺寸後長度上限消失、21/66 可評分，可評分樣本的品質接近 LEGATO。其餘 45 筆仍是欄位數錯誤。整頁放大則沒有幫助（見 [SMT++ 診斷](SMTPP_DIAGNOSIS.md)），所以 Lieder 上 SMT++ 的失敗主要來自版面與解析度，切割加放大可以部分排除。
- 這是 10 個曲目、66 個 system 的便利樣本；同頁 system 不獨立，不能當作 66 個獨立觀測，也未做信賴區間。Zeus 為 CPU，耗時不比較。

## 在 kai 重現

```bash
.venv/bin/python scripts/cut_lieder_systems.py --pages data/lieder-paired-10/manifest.jsonl --output data/lieder-systems-10
.venv/bin/python -m omrbench.cli run --manifest data/lieder-systems-10/manifest.jsonl --config configs/kai-lieder-systems.json --output runs/lieder-systems-10
.venv/bin/python -m omrbench.cli run --manifest data/lieder-systems-10/manifest.jsonl --config configs/kai-smtpp-lieder-systems-upscale.json --output runs/smtpp-lieder-systems-upscale
.venv/bin/python scripts/summarize_pilot.py runs/lieder-systems-10
.venv/bin/python scripts/measure_relative_f1.py runs/lieder-systems-10 data/lieder-systems-10/manifest.jsonl
```

`summarize_pilot.py` 的配對已支援 system id（`…-<condition>-s<k>`）；整頁結果重算後與原檔逐位相同。
