# Zeus 固定原生輸出的解碼器對照（2026-10-16）

## 問題與控制

同一批 Zeus 原生 LMX，改用 2024 論文原始程式的 Delinearizer，是否能讓原本不可評分的案例產生可評分譜面？

- 基準：`runs/lieder-all-systems` 中已發布的 `zeus-lmx` 結果，456 個 system、15 個曲目分組。基準使用 `lmx.tokenization.Decoder` 路徑。
- 對照：官方 `ufal/olimpic-icdar24` 的 `app.linearization.Delinearizer` 與 `app.symbolic.part_to_score`，固定 commit `f4f45ac523ebe09832342270a68b1b4368f63da2`。
- 不重新推論、不載入模型、不改 LMX token，也不加自訂修復。只以作者原始程式重新解碼。
- 原生檔 SHA256 必須等於原推論記錄；逐一驗證影像 hash、bbox 與 reference hash 相同，並驗證評分套件版本一致。
- 用現行 Decoder 再做純轉換校驗：456 筆成敗皆與舊基準一致，323 筆成功 XML 逐位相同。這個步驟不做模型推論或重新計分。
- 原始 Delinearizer 原本就有容錯行為，因此「不自訂修復」不等於「沒有任何容錯或資訊遺失」。兩個解碼器的接受條件不同。
- 主分析沿用既有排除名單，保留 11 個曲目分組、374 個 system 影像；另保存全部 15 個分組的結果。排除的是已偵測到的訓練重疊，不保證完全無重疊。
- 使用相同 musicdiff 5.2、music21 10.5.0、converter21 4.0.2、Verovio 6.3.0 與原有評分定義。只比較同一 system 的前後，不與 Prism SMB 實驗混用。

## 必須區分的結果

1. **原本成功的案例**：新轉換器是否改變 OMR-NED、note_f1、measure_f1？以相同樣本配對比較。
2. **新救回的案例**：救回幾筆，其分數如何？不能與舊成功樣本的平均直接視為同一批資料。
3. **退步案例**：原本可評分，新流程卻失敗的數量。
4. **時間結構疑慮**：即使 music21 可以讀取，XML 仍可能包含負的時間位置或不合理的和弦順序。以唯讀 XML 檢查記錄，不偷偷修正。這是診斷旗標，不是完整 MusicXML 驗證器。

可評分率提高不能直接寫成辨識正確率提高，也不保證播放或重新排版正確。music21 可能容忍、正規化或修補部分結構，指標也未必反映每種時間矛盾；必須同時呈現診斷旗標與人工檢查。

## 完成結果

全部 456 個 system 均完成，原成功 323 筆、新救回 133 筆、退步為不可評分 0 筆；所有 LMX hash、影像／reference hash 與 bbox 皆校驗一致。現行 Decoder 的 456 筆成敗亦完整重現，成功的 323 份 XML 逐位相同。下面主表使用排除已偵測重疊後的 11 個曲目、374 個 system。

| 影像來源 | 舊 Decoder 可評分 | 原始 Delinearizer 可評分 | 新救回 | 救回中有時間結構旗標 |
|---|---:|---:|---:|---:|
| 乾淨排版 | 139/194（71.6%） | 194/194（100%） | 55 | 55/55 |
| 掃描來源 | 121/180（67.2%） | 180/180（100%） | 59 | 58/59 |

### 記譜誤差與條件式平均

| 影像來源 | 舊成功案例：舊 Decoder OMR-NED ↓ | 同一批舊成功案例：原始 Delinearizer | 新救回案例：OMR-NED ↓ | 原始 Delinearizer 全部案例：OMR-NED ↓ |
|---|---:|---:|---:|---:|
| 乾淨排版 | 0.2008（n=139） | 0.2008（n=139） | 0.2465（n=55） | 0.2138（n=194） |
| 掃描來源 | 0.2079（n=121） | 0.2079（n=121） | 0.2933（n=59） | 0.2359（n=180） |

- 全部 323 筆原成功案例的 OMR-NED 均完全不變。新整體平均較舊成功平均高，是納入額外案例後的不同分母，不能視為舊案例品質退步。
- 音符指標不是完全不變：全 15 曲目中，9 筆 note_f1、10 筆 measure_f1 有下降；主分析的各條件平均下降不到 0.001。逐案例變化保留於 temporal-audit.json，不能把 OMR-NED 不變寫成所有內容都一樣。
- 抽查 `lieder-051336904cb4a987-typeset-s2`：兩個 XML 都有 47 個 note，但第 31 個 note 的 A4 從沒有 `<alter>` 變成 `<alter>1</alter>`，且沒有顯式 accidental。這是一筆實際音高解讀變動，OMR-NED 未改變，音符 F1 下降；尚未逐一核查其餘變動案例。
- 失敗填 1 的自訂代理值：排版由 0.4274 變 0.2138，掃描由 0.4675 變 0.2359。這個改善主要來自不再把案例標為失敗，不能單獨解讀為音樂正確率提升。

### 「救回」的限制

全部 15 曲目的 133 筆救回中，132 筆仍有 XML 時間結構疑慮；主分析為 113/114。旗標包含倒退到負的時間位置、負的音符位置等；原始 Delinearizer 接受這些狀況，並不表示它已把時間安排修正。沒有旗標的案例也不保證正確，因為這不是完整驗證器。

這個對照證明了 **解碼器的接受／容錯規則會改變可評分率**，尚不能證明某一版本存在軟體 bug，也不代表 Zeus 的模型辨識能力提高。先前對 Zeus 可靠度的敘述應明確限定為所用 Decoder 流程，而不能概括成 Zeus 固有失敗率。

人工檢查頁已生成：在每個保留曲目與影像條件取首個救回案例，共 22 筆，包含來源影像、正確標註與新解碼譜面；尚未收集人工評分。

數值與逐案例診斷：[results/zeus-decoder-ablation](results/zeus-decoder-ablation)。此分析沿用既有的曲目 bootstrap，10000 次、seed 0；同一舊成功案例的 OMR-NED 差值皆為零。

## 重現（kai）

本次先以單程序完成 213 筆，為縮短 CPU 評分時間，保留這些完成結果，再以四個獨立程序呼叫同一 runner 評分剩餘 243 筆。單程序的中途資料保留於 `runs/zeus-original-decoder-all-20261016`，合併後的完整結果於 `runs/zeus-original-decoder-parallel-20261016`。合併只複製檔案、更新路徑，不改音樂內容或分數，且另有回歸測試。

```bash
cd /home/allegro/omr-scenario-benchmark
# third_party/olimpic-decoder-original 須 checkout 上述固定 commit。
# manifest 使用原 run 的 provenance.samples，包含完整路徑、bbox 與 reference。
.venv/bin/python -m omrbench.cli run \
  --manifest data/zeus-decoder-ablation/manifest.jsonl \
  --config configs/kai-zeus-original-decoder.json \
  --output runs/zeus-original-decoder-all-20261016
.venv-zeus/bin/python scripts/verify_current_decoder.py \
  --baseline runs/lieder-all-systems \
  --output runs/zeus-original-decoder-all-20261016/current-decoder-verification
.venv/bin/python scripts/analyze_decoder_ablation.py \
  --baseline runs/lieder-all-systems \
  --alternative runs/zeus-original-decoder-all-20261016 \
  --exclude-report runs/lieder-all-systems/bootstrap-clean.json
```

完整的單程序執行會產生相同設計的對照資料；若要接續本次中途資料，使用：

```bash
.venv/bin/python scripts/run_cached_decoder_parallel.py \
  --previous runs/zeus-original-decoder-all-20261016 \
  --output runs/zeus-original-decoder-parallel-20261016 \
  --config configs/kai-zeus-original-decoder.json --workers 4
.venv/bin/python scripts/analyze_decoder_ablation.py \
  --baseline runs/lieder-all-systems \
  --alternative runs/zeus-original-decoder-parallel-20261016 \
  --exclude-report runs/lieder-all-systems/bootstrap-clean.json
.venv/bin/python scripts/build_decoder_review.py \
  runs/zeus-original-decoder-parallel-20261016 \
  --exclude-report runs/lieder-all-systems/bootstrap-clean.json
```

接續前須先停止自己的單程序工作，避免同時寫入；output 必須是新目錄。人工檢查頁每曲目、每種影像取第一個救回案例，屬於目的性診斷樣本，不是隨機樣本，也不代表已收集人工評分。

這裡 runner 的 `inference_status` 表示已成功讀回快取輸出，並非新的模型推論。每筆 metadata 明確記為 `inference_performed: false`；不得用這輪 pipeline_seconds 當作模型速度。

原始模型、資料與 LMX 不重新發布；GitHub 僅發布設定、程式與衍生數值結果。原始基準檔不覆寫。
