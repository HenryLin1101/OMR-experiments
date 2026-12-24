# Lieder 全部 64 頁（2026-10-14 執行，10-16 整理）

> 2026-10-16 後續：[固定 Zeus 原生輸出的解碼器對照](ZEUS_DECODER_ABLATION.md)發現原始 Delinearizer 可讓原本被 Decoder 拒絕的案例進入評分，但多數仍有時間結構疑慮。下表保留原 Decoder 基準；其可評分率與可靠度結論須限定於該解碼流程，不應直接概括為 Zeus 固有能力。

OpenScore Lieder 評估資源全部 64 頁（15 個曲目、9 份出版來源），source-pdf 與 typeset 各一張，共 128 張影像。依 [Lieder system](LIEDER_SYSTEMS.md) 的方法切成鋼琴 system；另以 LEGATO 跑整頁作對照。共 1496 次推論，沒有推論失敗。

## 切割與資料

- 120/128 張影像切成 456 個 system；8 張 source-pdf 因偵測數與 reference 換行數不符而跳過。56/64 頁兩種影像都保留。
- 24 個 excerpt 因 music21 的 `makeNotation` 失敗或多切出小節，改用 `makeNotation=False` 匯出；所有 excerpt 的小節數都經驗證。十作品試跑重切後 bbox 與 excerpt 內容完全相同。
- 設定：LEGATO（GPU）、Zeus（CPU）、SMT++ `--upscale`（GPU）。原尺寸 SMT++ 已知多數失敗，未跑。

## 訓練資料重疊

`scripts/audit_training_overlap.py` 以身分比對（MuseScore id、IMSLP 出版、各頁 movement title），結果在 [training-overlap.json](results/lieder-all-64/training-overlap.json)：

- **Zeus**（OLiMPiC train）：Barnby *The Beggar Maid*、Beach Op.44/3、Abbott *Just for Today* 三個曲目在 OLiMPiC 訓練切分；其餘 12 個在 OLiMPiC test。OLiMPiC 本身由 OpenScore Lieder 建成。
- **LEGATO**（PDMX-Synth train）：1295 首 OpenScore Lieder 中 537 首在其訓練集，但本評估集只有 Brahms Op.49/4 *Wiegenlied* 在內。只比對 OpenScore 的 MuseScore id，其他使用者上傳的同曲版本無法偵測，所以是下限。
- **SMT++**：GrandStaff／FP-GrandStaff 為 KernScores 鋼琴獨奏曲，未逐曲比對。
- 標題對不上時，該出版的所有歌曲都算候選（保守）。

主要結果採用排除上述 4 個曲目後的 **11 個曲目**；完整 15 個曲目的結果並列於 `bootstrap.json`。

## 結果（11 個無重疊曲目，456 中 374 個 system）

95% 區間為以曲目為單位的 cluster bootstrap（10000 次，seed 0，`scripts/bootstrap_ci.py`）。

| 組合 | 影像 | 可評分率 | OMR-NED（成功） | OMR-NED（失敗填 1） | measure_f1（成功） |
|---|---|---|---|---|---|
| LEGATO | typeset | 1.000 | 0.302 [0.240, 0.352] | 0.302 [0.240, 0.352] | 0.506 [0.376, 0.640] |
| LEGATO | source-pdf | 0.983 | 0.438 [0.343, 0.518] | 0.447 [0.345, 0.533] | 0.276 [0.168, 0.408] |
| Zeus | typeset | 0.716 [0.568, 0.822] | 0.201 [0.132, 0.292] | 0.427 [0.307, 0.565] | 0.521 [0.277, 0.729] |
| Zeus | source-pdf | 0.672 [0.558, 0.768] | 0.208 [0.142, 0.264] | 0.468 [0.365, 0.576] | 0.440 [0.299, 0.620] |
| SMT++ upscale | typeset | 0.428 [0.318, 0.524] | 0.336 [0.276, 0.403] | 0.716 [0.633, 0.798] | 0.633 [0.451, 0.748] |
| SMT++ upscale | source-pdf | 0.378 [0.287, 0.471] | 0.366 [0.283, 0.449] | 0.760 [0.690, 0.821] | 0.589 [0.454, 0.677] |

模型對比（同一 system，A 減 B 的 OMR-NED；負值表示 A 較好）：

| 影像 | 對比 | 兩者都可評分的 system | 失敗填 1，全部 system |
|---|---|---|---|
| typeset | LEGATO − Zeus | +0.086 [-0.019, 0.176]（n=139） | -0.125 [-0.244, 0.005]（n=194） |
| source-pdf | LEGATO − Zeus | +0.200 [0.164, 0.234]（n=120） | -0.020 [-0.080, 0.036]（n=180） |
| typeset | LEGATO − SMT++ | -0.064 [-0.136, -0.004]（n=83） | -0.414 [-0.498, -0.333] |

影像來源配對（同一 system，typeset 減 source-pdf）：LEGATO note_f1 +0.178 [0.131, 0.233]、OMR-NED -0.138 [-0.176, -0.093]（n=177）；Zeus +0.083 [-0.244, 0.384]（n=99）；SMT++ -0.002 [-0.072, 0.102]（n=51）。

LEGATO 整頁（51 頁 typeset）：OMR-NED 0.257 [0.193, 0.299]、measure_f1 0.494；source-pdf 0.372、0.354。

## 判斷

1. **成功樣本品質與可靠度要一起報告。** 在兩者都可評分的 system 上，Zeus 在 source-pdf 明顯優於 LEGATO；但 Zeus 有 28–33% 被官方 LMX decoder 拒絕。失敗填 1 時優勢消失，LEGATO 的點估計較好，但區間包含 0，不能說 LEGATO 較好。只報告成功樣本平均會高估 Zeus。
2. **掃描來源主要傷害 LEGATO。** LEGATO 的配對差值穩定且區間不含 0；Zeus 的區間很寬，無法判斷；SMT++ 無可見差異。
3. **切成 system 對 LEGATO 沒有幫助**：整頁 OMR-NED 不比 system 差（reference 長度不同，只作描述）。對 SMT++ 則是能否使用的關鍵。
4. **measure_f1 與 note_f1 差距大的是 SMT++**（typeset 0.633 vs note_f1 0.273；LEGATO 0.506 vs 0.375；Zeus 0.521 vs 0.466），表示其錯誤多為局部節奏錯誤造成的整體錯位。

## 限制

- 11–15 個曲目、9 份出版來源，只有鋼琴；system 不是獨立觀測，已用曲目 bootstrap 處理，但曲目數少，區間寬。
- 切割使用 reference 換行，是評估用共同裁切，不是可部署流程。
- 模型與表示法、轉換器混在一起，不能比較表示法優劣。source-pdf 為掃描印刷品，不是手機拍攝。Zeus 為 CPU，不比較耗時。
- 2 個 LEGATO system 在 musicdiff 評分時失敗（遞迴上限、rest 無 pitch），計入失敗；不是模型輸出無法解析。
- LEGATO 重疊是下限；人工評分尚未執行，measure_f1 尚未與人工判斷對照。

## 重現（kai）

```bash
.venv/bin/python scripts/import_lieder_pilot.py --all-pages --output data/lieder-all-64
.venv/bin/python scripts/cut_lieder_systems.py --pages data/lieder-all-64/manifest.jsonl --output data/lieder-all-64-systems
.venv/bin/python -m omrbench.cli run --manifest data/lieder-all-64-systems/manifest.jsonl --config configs/kai-lieder-all-systems.json --output runs/lieder-all-systems
.venv/bin/python -m omrbench.cli run --manifest data/lieder-all-64/manifest.jsonl --config configs/kai-lieder-all-pages-legato.json --output runs/lieder-all-pages-legato
.venv/bin/python scripts/audit_training_overlap.py data/lieder-all-64/manifest.jsonl --pdmx-synth <PDMX-Synth data dir> --output training-overlap.json
.venv/bin/python scripts/bootstrap_ci.py runs/lieder-all-systems data/lieder-all-64-systems/manifest.jsonl --exclude <overlap compositions> --output bootstrap-clean.json
```
