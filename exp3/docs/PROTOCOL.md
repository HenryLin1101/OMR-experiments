# 實驗規範

研究對象為模型、原生表示法、轉換器組成的完整流程。不同模型的差異不能歸因於表示法本身。

## 核心設計

1. 現成 checkpoint，不重新訓練。先使用 Lieder 的 64 頁鋼琴評估集做 pilot，再擴展 OLiMPiC、SMB、OSSQ-OMR。
2. page 與 system 分開報告。Zeus grandstaff checkpoint 只讀雙譜表 system，不能當作任意四重奏或整頁模型。
3. system 的共同裁切透過 manifest 的 bbox 明確提供；不同模型使用同一 bbox。未實作自動切割／跨系統合併，不能聲稱 Zeus 已完成整頁流程。Lieder 可用 `scripts/cut_lieder_systems.py` 依 reference 換行與譜線偵測產生共同 bbox；它使用 reference 的小節範圍，屬評估用裁切，不是可部署的整頁流程，偵測數不符的頁面跳過並記錄。
4. 資料由作品分組，synthetic/scanned/camera 版本不可跨 train/test。公開權重的訓練作品重疊另外核查，`training_overlap: unknown` 不代表 zero-shot。
5. 每個實驗使用新 output 目錄；配置、資料 hash、套件版本、原始輸出及命令保留。
6. 官方模型環境分開。模型 adapter 每筆重新載入，`pipeline_seconds` 包含啟動與權重載入；adapter metadata 另記推論時間。本版適合 pilot，未實作常駐批次推論。不可用 pipeline_seconds 宣稱穩態推論速度。

## 評分

- OMR-NED：musicdiff 5.2 官方 annotation / comparison / visualization API；AllObjects + Voicing + Lyrics。無自動修復原生輸出。記錄成功解析後的結果及分類 edit cost。
- `note_f1`：written pitch、以四分音符為單位的起始時間與時值，容差各 1/64 四分音符；collapse ties；不展開反覆；不轉 sounding pitch；忽略聲部歸屬；一對一最大匹配。因此不是 MIDI 播放完整等價指標，也不適用作打擊樂／六線譜唯一指標。
- `measure_f1`（2026-10-13 起並列報告）：同上 pitch 與時值，但起始時間以所在小節為準，小節依各聲部內順序配對（excerpt 保留原小節號、預測從 1 起算）；不 collapse ties，多重集合精確匹配（1/64 四分音符取整）。一個節奏錯誤只影響該小節，不會讓後續全部錯位；漏或多一個小節仍使該聲部後續錯位。與 `note_f1` 並列，不取代；2026-10-13 前的 run 以 `scripts/measure_relative_f1.py` 補算。
- 失敗：推論、轉換、渲染、評分分開保留；unsupported scope 不算辨識失敗。成功樣本平均值和 conversion success rate 一起報告。
- `mean_omr_ned_failure_as_1`：本研究額外約定，未評分樣本填 1，非官方 OMR-NED 的通用定義；需與成功樣本平均值並列。reference 錯誤應先修正資料，不據此排名模型。
- 原生 SER 未作跨格式共同評分；完整 TEDn 尚未整合。
- 正確原生標註經相同轉換器做 roundtrip 基準；只有 manifest 包含相符格式 `native_reference` 時執行，未提供則不可聲稱轉換損失已量測。結果不可與預測分數直接相減。

## 人工檢查

每位評分者取得 review.html，先獨立評分，評完才讀 blind-map.json 與 results.csv。

| 分數 | 定義 |
|---|---|
| 0 | 未見錯誤 |
| 1 | 少量局部錯誤，容易修正 |
| 2 | 多處錯誤，需要較多修正 |
| 3 | 嚴重錯誤或不可用 |
| NA | 該項目不適用 |

內容、結構、記譜、文字分開評分；修正時間與操作次數須實際量測，不能由分數推估。字型、間距、重新換行不算錯誤，除非事先指定版面重建任務。多頁渲染全部顯示。沒有譜面也保留 case。

HTML 在本機暫存評分，匯出 CSV 後保存。兩位評分者不能共用同一瀏覽器暫存；使用不同瀏覽器 profile 或電腦。blind-map 只由實驗管理者保存；盲測僅隱藏標籤，不能保證模型的譜面特徵無法被辨認。

正式報告以作品为統計單位或作品層級 bootstrap，不能把相鄰 systems 當完全獨立觀測。本版輸出 scenario summary，信賴區間與評分者一致性需後續分析。

## SMT++ 序列還原與前處理

PRAIG SMT++ checkpoint 的官方 data.py 在訓練時使用 `parse_kern(...)[4:]`，省略固定的兩欄 exclusive-interpretation header，vocabulary 中沒有 `**kern`。因此轉換器明確加回兩個 `**kern` spines，再解析；這是 target serialization 還原，不是依 gold 修補預測。原生 body 保留不變，還原後 Kern 依輸出檔名另存（`prediction.restored.krn`、`gold-roundtrip.restored.krn`）；2026-10-13 前的 run 共用 `restored.krn`，gold roundtrip 會覆蓋 prediction 的版本，診斷應改讀 `native.krn`。其他 malformed spine/voice 結構不自動修復。

SMT 輸入若超過 checkpoint maxw/maxh，先等比例縮小；尺寸、scale 保存在 metadata。各模型前處理不同，属于評估系統的一部分。
