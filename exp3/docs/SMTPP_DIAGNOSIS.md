# SMT++ / Kern 失敗診斷（2026-10-13）

十作品試跑中，SMT++ 30 筆有 25 筆轉換失敗（Lieder 16/20、OLiMPiC 9/10），7 筆撞到長度上限。本文件記錄失敗原因、是否來自評估流程，以及對報告的影響。模型輸出未作任何修補；以下修改只涉及評估流程本身。

## 結論

1. **失敗是模型輸出本身的 Kern 結構錯誤，不是轉換器過嚴。** 25 筆失敗中 22 筆為欄位數不符（spine split/merge 後某行欄數錯誤），2 筆為解釋行混入音符時值（如 `8\t*`），1 筆幾乎空白（5 行）。Verovio 的 Humdrum parser 獨立檢查：22 筆欄位錯誤中 20 筆指向同一行；另 2 筆 Verovio 較寬鬆，本檢查器更早抓到實際錯誤（空欄、解釋行混入時值）。
2. **在訓練領域內模型可用。** FP-GrandStaff 官方 test 前 10 頁：6/10 可評分，成功樣本 OMR-NED 0.135；逐行比對約 240 行的頁面只有 3–7 處局部差異。但 4/10 仍有欄位數錯誤，所以結構錯誤是此 checkpoint 的固有弱點，只是領域外更嚴重。
3. **Lieder 整頁屬於領域外。** 訓練頁為 2100×2970、無標題、譜表填滿；Lieder 為 1024×1447，含標題與遮去人聲後的大片空白。原始設定下 20 頁在第一個結構錯誤前只辨識 340 個音符（gold 3568），另有 1976 個休止符迴圈。放大到 checkpoint 尺寸後音符增至 760、休止符降至 287、不再撞長度上限，但可轉換數反而 1/20。解析度是部分原因，版面差異仍主導；整頁的簡單前處理無法救回。切成 system 再放大後，21/66 可評分、不再撞長度上限，可評分樣本品質接近 LEGATO，見 [Lieder system](LIEDER_SYSTEMS.md)。
4. **`note_f1` 對單一節奏錯誤極敏感。** 它以樂譜起點的絕對 onset 配對；一處時值錯誤會使後續所有音符錯位。領域內頁面 0002 的音符幾乎全對，`note_f1` 卻只有 0.067。以小節內 onset 配對的 `measure_f1`（後來併入流程；舊 run 用 `scripts/measure_relative_f1.py` 補算）：

   | 組合 | 情境 | n | note_f1 | measure_f1 |
   |---|---|---:|---:|---:|
   | smtpp-kern | FP-GrandStaff 領域內 | 6 | 0.633 | 0.882 |
   | legato-abc | Lieder source-pdf | 10 | 0.394 | 0.424 |
   | legato-abc | Lieder typeset | 10 | 0.536 | 0.666 |
   | legato-abc | OLiMPiC scanned | 10 | 0.024 | 0.041 |
   | zeus-lmx | OLiMPiC scanned | 8 | 0.856 | 0.896 |

   LEGATO 與 Zeus 變化小，十作品試跑的判斷不變；被嚴重低估的主要是 SMT++ 領域內結果。小節以順序配對，漏一個小節仍會使該聲部後續錯位，因此兩個值都是近似。2026-10-13 起 `measure_f1` 已併入評分流程，與 `note_f1` 並列報告（見 [實驗規範](PROTOCOL.md)），不取代既有指標。

整體判斷：SMT++ 在十作品試跑的低分反映模型對領域外影像的真實失敗，而非 Kern 表示法或轉換流程問題；不宜將其與其他模型的 Lieder 整頁結果直接比較，也不能歸因於表示法。

## 流程修正

- **`restored.krn` 覆蓋**：prediction 與 gold roundtrip 在同一目錄寫 `restored.krn`，後者覆蓋前者（與先前 conversion-log 同型問題）。改為依輸出檔名另存 `prediction.restored.krn`／`gold-roundtrip.restored.krn`。舊 run 的 `restored.krn` 是 gold，診斷須讀 `native.krn`。不影響已發布分數。
- **轉換錯誤訊息**：原訊息多為 `No notes/rests after fixed-header restoration`，掩蓋原因。現在附上第一個結構錯誤，例如 `kern structure: field_count_mismatch at line 31: expected 2, found 3`。成功／失敗判定不變。
- **`--upscale`**：SMT adapter 可選擇將小於 checkpoint maxw/maxh 的影像放大；預設不變，舊設定可重現。
- Windows 下測試以 cp950 讀取 UTF-8 HTML 的問題已修正。新增 Kern 結構檢查與輸出檔名回歸測試，共 6 個測試通過。

## 資料與結果

- 結構檢查：`omrbench/kern.py`、`scripts/diagnose_kern.py`（唯讀，不修補）。
- 領域內集：`scripts/import_fp_grandstaff.py`，`antoniorv6/full-page-grandstaff` revision `334351427faf94cdb17fecbbab8d83fcf225fa46` test 前 10 頁。MusicXML reference 由 gold Kern 經同一轉換器產生，因此此集只診斷模型，看不到轉換損失。
- 數值結果：[results/smtpp-diagnosis](results/smtpp-diagnosis)。

## 在 kai 重現

```bash
.venv/bin/python scripts/diagnose_kern.py runs/lieder-paired-10-repro-20261012 runs/olimpic-system-10-repro-20261012
.venv/bin/python scripts/import_fp_grandstaff.py --output data/fpgs-test-10
.venv/bin/python -m omrbench.cli run --manifest data/fpgs-test-10/manifest.jsonl --config configs/kai-smtpp-diagnosis.json --output runs/smtpp-fpgs-test-10
.venv/bin/python -m omrbench.cli run --manifest data/lieder-paired-10/manifest.jsonl --config configs/kai-smtpp-lieder-upscale.json --output runs/smtpp-lieder-upscale-20261013
.venv/bin/python scripts/measure_relative_f1.py runs/smtpp-fpgs-test-10 data/fpgs-test-10/manifest.jsonl
```

另於 2026-10-12 重跑十作品全部 70 次推論，所有分數與已發布結果逐位相同。

## 後續選項

- 若要讓 SMT++ 參與整頁比較：先切成 system，或改用與 Lieder 版面相符的 checkpoint；兩者都要在報告中列為不同流程，不能取代本次結果。
- 協議層面：決定是否並列小節內音符 F1；目前結果只能以既有 `note_f1` 報告。
