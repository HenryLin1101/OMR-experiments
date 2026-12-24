# 實驗二 Stage 5 分析結果

由 `tools/analyze.py` 產生，不要手改；數字的完整版在 `analysis.json`。計畫見 `實驗二_stage5_plan.md`。

分數一律是 1–5；「換算」= 只勾連結線／圓滑線或表情記號卻 < 4 分的改成 4（S0 的預設）。CI 都是 95%：比例用 Wilson、平均分用 bootstrap（以 system 重抽、B = 10,000）、植入錯誤偵出率用 Clopper–Pearson。

## 1. 評分品質

| | R1 | R2 |
|---|---|---|
| 頁／結果 | 127／304 | 133／305 |
| 原始分數分佈 1–5 | 16 / 8 / 63 / 20 / 197 | 3 / 7 / 17 / 48 / 230 |
| 換算改到的結果 | 49 | 1 |
| 恆等控制平均（≥ 4.5） | 5.00（n = 6） | 5.00（n = 9） |
| 植入錯誤偵出（≥ 80%） | 4/5 = 80% [28%, 99%]；勾音高 4 | 1/8 = 12% [0%, 53%]；勾音高 1 |
| 每個結果秒數（中位數） | 16.6 | 5.0 |
| 總時間（分） | 131 | 38 |
| 標 GT 與原圖不一致的頁 | 2 | 0 |

重疊頁 20 頁／54 個結果（含控制題）：

| | 原始 | 換算後 |
|---|---|---|
| Krippendorff's α（ordinal，以頁 bootstrap）| 0.483 [0.20, 0.73] | 0.508 [0.23, 0.75] |
| 完全一致／差 1 分內 | 61%／76% | 67%／87% |
| 平均 R1／R2 | 4.22／4.61 | 4.39／4.61 |
| R1 − R2（以頁 bootstrap）| -0.39 [-0.65, -0.15] | -0.22 [-0.41, -0.04] |

「5 分 vs < 5 分」：κ = 0.435、PABAK = 0.518、5 分的比例 = 69%。

錯誤類別（只看兩人都給 < 5 分的 10 個；任一人勾選 < 5 次不算 κ）：

| 類別 | R1 勾 | R2 勾 | 都勾 | κ |
|---|---|---|---|---|
| pitch | 3 | 2 | 2 | — |
| rhythm | 1 | 3 | 1 | — |
| key_time | 2 | 1 | 1 | — |
| voice_staff | 1 | 0 | 0 | — |
| tie_slur | 4 | 4 | 3 | — |
| expression | 2 | 1 | 1 | — |
| missing | 2 | 2 | 1 | — |
| extra | 0 | 2 | 0 | — |

### 渲染器稽核（2026-10-18，`tools/render_audit.py`）

人工看的是渲染圖：檔案裡有、但渲染器沒畫出來的內容會被誤扣。依規則列出候選，由 R1 看圖回答「除了渲染器那一處，GT 圖與輸出圖還有沒有其他差異」；沒有的，S0–S4 改成 5 分、勾的類別不計（S5 不改）。α 一律用原始評分。

| 原因 | 候選 | 只差在渲染器（修正）| 有其他差異 | 看不出來 |
|---|---|---|---|---|
| 和弦記號寫在 `**harte`，Verovio 不畫 | 8 | 8 | 0 | 0 |
| ABC 兩音震音 `!///-!`，abcm2ps 不支援 | 1 | 1 | 0 | 0 |
| GT 有跨出裁切範圍的圓滑線：Verovio 不畫、abcm2ps 會畫 | 10 | 5 | 5 | 0 |
| GT 的連結線跨過中間的音：MuseScore 與 Verovio 畫法不同 | 2 | 2 | 0 | 0 |

修正的 item：abc-M/converter21:abc2kern/nmd_jigs_099（3 → 5）、abc-M/converter21:abc2kern/nmd_jigs_122（3 → 5）、abc-M/converter21:abc2kern/nmd_jigs_212（3 → 5）、abc-M/converter21:abc2kern/nmd_morris_018（4 → 5）、abc-M/converter21:abc2kern/nmd_reelsu-z_014（4 → 5）、kern-M/hum2abc/test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r2（3 → 5）、kern-M/hum2abc/test_mono_scores_mozart_sonata05_1_left_hand__r2（3/4 → 5）、kern-M/hum2abc/test_mono_scores_mozart_sonata11_1c_right_hand__r1（3 → 5）、kern-P/hum2abc/mozart_sonata07_3__sonata07_3_5__r5（3 → 5）、kern-P/hum2abc/scarlatti_L008K461__L008K461_1__r1（3 → 5）、musicxml-M/converter21:xml2kern/pdmx_QmQXGSsy6UBw1Qyx5kFvurN5ByEu84qNAGkD3uB3dBZabf（3 → 5）、musicxml-M/converter21:xml2kern/pdmx_QmYaanrAD5AA9J39U62gmA3zREzZDpfQLxV6ChfKPJPgjY（3 → 5）、musicxml-M/converter21:xml2kern/pdmx_QmZZ3FtEmPHooW4vaqiTg32FJ4JjRh26kBTsTCaXVbUhYx（3 → 5）、musicxml-P/converter21:xml2kern/6209607_p2-s3（4 → 5）、musicxml-P/musicxml2hum/6209607_p2-s3（4 → 5）、musicxml-P/xml2abc/5026309_p6-s3（4 → 5）。

## 2. RQ1：每一格（S0）

| 集 | 方向 | 工具 | 成功 | 評分數 | 平均分 | 5 分率 | 端到端可用率 | 主要錯誤 | 評分者 |
|---|---|---|---|---|---|---|---|---|---|
| kern-P | kern → musicxml | music21 | 20/20 | 20 | 4.05 [3.73, 4.35] | 20% | 80% [58%, 92%] | tie_slur | R1 10、R1+R2 4、R2 6 |
| kern-M | kern → musicxml | music21 | 20/20 | 20 | 4.35 [3.90, 4.70] | 50% | 95% [76%, 99%] | tie_slur | R1 10、R1+R2 2、R2 8 |
| kern-P | kern → musicxml | converter21 | 20/20 | 20 | 4.92 [4.80, 5.00] | 90% | 100% [84%, 100%] | extra | R1 10、R1+R2 4、R2 6 |
| kern-M | kern → musicxml | converter21 | 20/20 | 20 | 4.95 [4.85, 5.00] | 95% | 100% [84%, 100%] | rhythm | R1 10、R1+R2 2、R2 8 |
| kern-P | kern → musicxml | hum2xml | 20/20 | 20 | 4.05 [3.62, 4.40] | 25% | 85% [64%, 95%] | tie_slur | R1 10、R1+R2 4、R2 6 |
| kern-M | kern → musicxml | hum2xml | 20/20 | 20 | 4.60 [4.40, 4.80] | 60% | 100% [84%, 100%] | tie_slur | R1 10、R1+R2 2、R2 8 |
| musicxml-P | musicxml → kern | musicxml2hum | 18/20（invalid 2） | 18 | 4.17 [3.56, 4.67] | 67% | 60% [39%, 78%] | voice_staff | R1 8、R1+R2 1、R2 9 |
| musicxml-M | musicxml → kern | musicxml2hum | 20/20 | 20 | 4.90 [4.75, 5.00] | 90% | 100% [84%, 100%] | clef | R1 8、R1+R2 3、R2 9 |
| musicxml-P | musicxml → kern | converter21:xml2kern | 19/20（crash 1） | 19 | 4.42 [3.84, 4.84] | 74% | 80% [58%, 92%] | voice_staff | R1 8、R2 11 |
| musicxml-M | musicxml → kern | converter21:xml2kern | 20/20 | 20 | 4.90 [4.75, 5.00] | 90% | 100% [84%, 100%] | expression | R1 8、R1+R2 3、R2 9 |
| musicxml-P | musicxml → kern | verovio:xml2kern | 0/20（crash 20） | 0 | — | — | 0% [0%, 16%] | — | — |
| musicxml-M | musicxml → kern | verovio:xml2kern | 20/20 | 20 | 1.90 [1.50, 2.30] | 0% | 5% [1%, 24%] | missing | R1 8、R1+R2 3、R2 9 |
| abc-M | abc → musicxml | abc2xml | 20/20 | 20 | 5.00 [5.00, 5.00] | 100% | 100% [84%, 100%] | — | R1 11、R2 9 |
| abc-M | abc → musicxml | legato:abc2xml | 0/20（empty 20） | 0 | — | — | 0% [0%, 16%] | — | — |
| abc-M | abc → musicxml | music21:abc2xml | 19/20（crash 1） | 19 | 4.84 [4.68, 5.00] | 84% | 95% [76%, 99%] | key_time | R1 10、R2 9 |
| musicxml-P | musicxml → abc | xml2abc | 20/20 | 20 | 4.85 [4.70, 5.00] | 85% | 100% [84%, 100%] | key_time、voice_staff、expression | R1 7、R1+R2 2、R2 11 |
| musicxml-M | musicxml → abc | xml2abc | 20/20 | 20 | 5.00 [5.00, 5.00] | 100% | 100% [84%, 100%] | — | R1 9、R2 11 |
| musicxml-P | musicxml → abc | converter21:xml2abc | 19/20（crash 1） | 19 | 4.45 [4.00, 4.82] | 63% | 85% [64%, 95%] | expression | R1 7、R1+R2 2、R2 10 |
| musicxml-M | musicxml → abc | converter21:xml2abc | 16/20（render_fail 4） | 16 | 5.00 [5.00, 5.00] | 100% | 80% [58%, 92%] | — | R1 8、R2 8 |
| kern-P | kern → abc | hum2abc | 20/20 | 20 | 4.75 [4.35, 5.00] | 90% | 90% [70%, 97%] | rhythm、key_time、missing | R1 9、R1+R2 2、R2 9 |
| kern-M | kern → abc | hum2abc | 20/20 | 20 | 4.95 [4.85, 5.00] | 95% | 100% [84%, 100%] | tie_slur | R1 10、R1+R2 3、R2 7 |
| kern-P | kern → abc | converter21:kern2abc | 20/20 | 20 | 4.97 [4.92, 5.00] | 95% | 100% [84%, 100%] | rhythm | R1 9、R1+R2 2、R2 9 |
| kern-M | kern → abc | converter21:kern2abc | 20/20 | 20 | 5.00 [5.00, 5.00] | 100% | 100% [84%, 100%] | — | R1 10、R1+R2 3、R2 7 |
| kern-P | kern → abc | music21+xml2abc | 20/20 | 20 | 3.98 [3.45, 4.43] | 40% | 70% [48%, 85%] | tie_slur | R1 9、R1+R2 2、R2 9 |
| kern-M | kern → abc | music21+xml2abc | 20/20 | 20 | 4.17 [3.67, 4.60] | 50% | 75% [53%, 89%] | tie_slur | R1 10、R1+R2 3、R2 7 |
| abc-M | abc → kern | converter21:abc2kern | 20/20 | 20 | 4.90 [4.75, 5.00] | 90% | 100% [84%, 100%] | pitch、rhythm | R1 9、R2 11 |
| abc-M | abc → kern | abc2xml+musicxml2hum | 20/20 | 20 | 4.90 [4.75, 5.00] | 90% | 100% [84%, 100%] | rhythm、missing | R1 9、R2 11 |
| musicxml-P | lmx → musicxml | olimpic:delinearize | 20/20 | 20 | 4.33 [4.15, 4.53] | 30% | 100% [84%, 100%] | expression | R1 8、R1+R2 1、R2 11 |
| musicxml-P | musicxml → lmx | olimpic:linearize | 20/20 | 20 | 4.60 [4.40, 4.80] | 60% | 100% [84%, 100%] | expression | R1 8、R1+R2 2、R2 10 |

## 3. 同方向內的配對比較（S0，以 system 配對、同頁同一位評分者）

差 = 工具 a − 工具 b（只取兩邊都有評分的 system）；p 是 sign-flip 精確置換檢定，p_holm 在同一個（集, 方向）內校正；「穩健」= S0–S4 的差都同號；成功差是「只有 a 成功／只有 b 成功」的 system 數與精確 McNemar p。

| 集 | 方向 | a | b | n | 差 | p | p_holm | 穩健 | 成功差 |
|---|---|---|---|---|---|---|---|---|---|
| kern-P | kern → musicxml | music21 | converter21 | 20 | -0.88 [-1.15, -0.62] | 0.000 | 0.000 | 是 | 0／0（p = 1.000）|
| kern-P | kern → musicxml | music21 | hum2xml | 20 | 0.00 [-0.38, 0.40] | 1.000 | 1.000 | 否 | 0／0（p = 1.000）|
| kern-P | kern → musicxml | converter21 | hum2xml | 20 | 0.88 [0.53, 1.30] | 0.000 | 0.000 | 是 | 0／0（p = 1.000）|
| kern-M | kern → musicxml | music21 | converter21 | 20 | -0.60 [-1.05, -0.25] | 0.004 | 0.012 | 是 | 0／0（p = 1.000）|
| kern-M | kern → musicxml | music21 | hum2xml | 20 | -0.25 [-0.60, 0.00] | 0.250 | 0.250 | 是 | 0／0（p = 1.000）|
| kern-M | kern → musicxml | converter21 | hum2xml | 20 | 0.35 [0.10, 0.60] | 0.039 | 0.078 | 是 | 0／0（p = 1.000）|
| musicxml-P | musicxml → kern | musicxml2hum | converter21:xml2kern | 17 | -0.24 [-0.59, 0.06] | 0.375 | 0.375 | 是 | 1／2（p = 1.000）|
| musicxml-M | musicxml → kern | musicxml2hum | converter21:xml2kern | 20 | 0.00 [-0.15, 0.15] | 1.000 | 1.000 | 否 | 0／0（p = 1.000）|
| musicxml-M | musicxml → kern | musicxml2hum | verovio:xml2kern | 20 | 3.00 [2.60, 3.40] | 0.000 | 0.000 | 是 | 0／0（p = 1.000）|
| musicxml-M | musicxml → kern | converter21:xml2kern | verovio:xml2kern | 20 | 3.00 [2.55, 3.40] | 0.000 | 0.000 | 是 | 0／0（p = 1.000）|
| abc-M | abc → musicxml | abc2xml | music21:abc2xml | 19 | 0.16 [0.00, 0.32] | 0.250 | 0.250 | 是 | 1／0（p = 1.000）|
| musicxml-P | musicxml → abc | xml2abc | converter21:xml2abc | 19 | 0.39 [0.08, 0.79] | 0.062 | 0.062 | 是 | 1／0（p = 1.000）|
| musicxml-M | musicxml → abc | xml2abc | converter21:xml2abc | 16 | 0.00 [0.00, 0.00] | 1.000 | 1.000 | 否 | 4／0（p = 0.125）|
| kern-P | kern → abc | hum2abc | converter21:kern2abc | 20 | -0.23 [-0.62, 0.05] | 0.500 | 0.500 | 是 | 0／0（p = 1.000）|
| kern-P | kern → abc | hum2abc | music21+xml2abc | 20 | 0.78 [0.15, 1.40] | 0.032 | 0.064 | 是 | 0／0（p = 1.000）|
| kern-P | kern → abc | converter21:kern2abc | music21+xml2abc | 20 | 1.00 [0.55, 1.55] | 0.001 | 0.003 | 是 | 0／0（p = 1.000）|
| kern-M | kern → abc | hum2abc | converter21:kern2abc | 20 | -0.05 [-0.15, 0.00] | 1.000 | 1.000 | 是 | 0／0（p = 1.000）|
| kern-M | kern → abc | hum2abc | music21+xml2abc | 20 | 0.78 [0.33, 1.30] | 0.007 | 0.014 | 是 | 0／0（p = 1.000）|
| kern-M | kern → abc | converter21:kern2abc | music21+xml2abc | 20 | 0.82 [0.40, 1.32] | 0.002 | 0.006 | 是 | 0／0（p = 1.000）|
| abc-M | abc → kern | converter21:abc2kern | abc2xml+musicxml2hum | 20 | 0.00 [-0.15, 0.15] | 1.000 | 1.000 | 否 | 0／0（p = 1.000）|

## 4. 敏感度分析：各情境的平均分與排名

| 情境 | 說明 |
|---|---|
| S0 | 主要結果（換算、重疊頁取平均、渲染器修正） |
| S1 | 不換算 |
| S2 | 只用 R1 |
| S3 | 重疊頁用 R1 |
| S4 | 拿掉 GT 與原圖不一致的頁 |
| S5 | 不做渲染器修正 |

| 集 | 方向 | 工具 | S0 | S1 | S2 | S3 | S4 | S5 |
|---|---|---|---|---|---|---|---|---|
| kern-P | kern → musicxml | music21 | 4.05（20） | 3.67（20） | 3.93（14） | 3.95（20） | 4.00（19） | 4.05（20） |
| kern-M | kern → musicxml | music21 | 4.35（20） | 4.10（20） | 4.25（12） | 4.35（20） | 4.35（20） | 4.35（20） |
| kern-P | kern → musicxml | converter21 | 4.92（20） | 4.92（20） | 5.00（14） | 4.95（20） | 4.92（19） | 4.92（20） |
| kern-M | kern → musicxml | converter21 | 4.95（20） | 4.95（20） | 5.00（12） | 4.95（20） | 4.95（20） | 4.95（20） |
| kern-P | kern → musicxml | hum2xml | 4.05（20） | 3.48（20） | 3.86（14） | 4.00（20） | 4.00（19） | 4.05（20） |
| kern-M | kern → musicxml | hum2xml | 4.60（20） | 4.30（20） | 4.50（12） | 4.60（20） | 4.60（20） | 4.60（20） |
| musicxml-P | musicxml → kern | musicxml2hum | 4.17（18） | 4.17（18） | 3.44（9） | 4.11（18） | 4.17（18） | 4.11（18） |
| musicxml-M | musicxml → kern | musicxml2hum | 4.90（20） | 4.90（20） | 5.00（11） | 4.95（20） | 4.90（20） | 4.90（20） |
| musicxml-P | musicxml → kern | converter21:xml2kern | 4.42（19） | 4.42（19） | 4.12（8） | 4.42（19） | 4.42（19） | 4.37（19） |
| musicxml-M | musicxml → kern | converter21:xml2kern | 4.90（20） | 4.90（20） | 4.91（11） | 4.95（20） | 4.90（20） | 4.60（20） |
| musicxml-P | musicxml → kern | verovio:xml2kern | —（0） | —（0） | —（0） | —（0） | —（0） | —（0） |
| musicxml-M | musicxml → kern | verovio:xml2kern | 1.90（20） | 1.90（20） | 1.55（11） | 1.75（20） | 1.90（20） | 1.90（20） |
| abc-M | abc → musicxml | abc2xml | 5.00（20） | 5.00（20） | 5.00（11） | 5.00（20） | 5.00（20） | 5.00（20） |
| abc-M | abc → musicxml | legato:abc2xml | —（0） | —（0） | —（0） | —（0） | —（0） | —（0） |
| abc-M | abc → musicxml | music21:abc2xml | 4.84（19） | 4.84（19） | 4.90（10） | 4.84（19） | 4.84（19） | 4.84（19） |
| musicxml-P | musicxml → abc | xml2abc | 4.85（20） | 4.85（20） | 4.89（9） | 4.85（20） | 4.85（20） | 4.80（20） |
| musicxml-M | musicxml → abc | xml2abc | 5.00（20） | 5.00（20） | 5.00（9） | 5.00（20） | 5.00（20） | 5.00（20） |
| musicxml-P | musicxml → abc | converter21:xml2abc | 4.45（19） | 4.45（19） | 4.44（9） | 4.42（19） | 4.45（19） | 4.45（19） |
| musicxml-M | musicxml → abc | converter21:xml2abc | 5.00（16） | 5.00（16） | 5.00（8） | 5.00（16） | 5.00（16） | 5.00（16） |
| kern-P | kern → abc | hum2abc | 4.75（20） | 4.75（20） | 4.55（11） | 4.75（20） | 4.75（20） | 4.65（20） |
| kern-M | kern → abc | hum2abc | 4.95（20） | 4.90（20） | 4.92（13） | 4.95（20） | 4.95（19） | 4.80（20） |
| kern-P | kern → abc | converter21:kern2abc | 4.97（20） | 4.97（20） | 5.00（11） | 5.00（20） | 4.97（20） | 4.97（20） |
| kern-M | kern → abc | converter21:kern2abc | 5.00（20） | 5.00（20） | 5.00（13） | 5.00（20） | 5.00（19） | 5.00（20） |
| kern-P | kern → abc | music21+xml2abc | 3.98（20） | 3.85（20） | 4.00（11） | 3.95（20） | 3.98（20） | 3.98（20） |
| kern-M | kern → abc | music21+xml2abc | 4.17（20） | 3.95（20） | 4.23（13） | 4.15（20） | 4.18（19） | 4.17（20） |
| abc-M | abc → kern | converter21:abc2kern | 4.90（20） | 4.90（20） | 4.89（9） | 4.90（20） | 4.90（20） | 4.50（20） |
| abc-M | abc → kern | abc2xml+musicxml2hum | 4.90（20） | 4.90（20） | 4.89（9） | 4.90（20） | 4.90（20） | 4.90（20） |
| musicxml-P | lmx → musicxml | olimpic:delinearize | 4.33（20） | 4.08（20） | 4.22（9） | 4.30（20） | 4.33（20） | 4.33（20） |
| musicxml-P | musicxml → lmx | olimpic:linearize | 4.60（20） | 4.40（20） | 4.40（10） | 4.60（20） | 4.60（20） | 4.60（20） |

| 集 | 方向 | S0 排名 | 與 S0 不同的情境 |
|---|---|---|---|
| kern-P | kern → musicxml | converter21 > hum2xml > music21 | S1：converter21 > music21 > hum2xml、S2：converter21 > music21 > hum2xml |
| kern-M | kern → musicxml | converter21 > hum2xml > music21 | 無 |
| musicxml-P | musicxml → kern | converter21:xml2kern > musicxml2hum | 無 |
| musicxml-M | musicxml → kern | converter21:xml2kern > musicxml2hum > verovio:xml2kern | S2：musicxml2hum > converter21:xml2kern > verovio:xml2kern、S5：musicxml2hum > converter21:xml2kern > verovio:xml2kern |
| abc-M | abc → musicxml | abc2xml > music21:abc2xml | 無 |
| musicxml-P | musicxml → abc | xml2abc > converter21:xml2abc | 無 |
| musicxml-M | musicxml → abc | converter21:xml2abc > xml2abc | 無 |
| kern-P | kern → abc | converter21:kern2abc > hum2abc > music21+xml2abc | 無 |
| kern-M | kern → abc | converter21:kern2abc > hum2abc > music21+xml2abc | 無 |
| abc-M | abc → kern | abc2xml+musicxml2hum > converter21:abc2kern | 無 |
| musicxml-P | lmx → musicxml | olimpic:delinearize | 無 |
| musicxml-P | musicxml → lmx | olimpic:linearize | 無 |

## 5. RQ2：引擎

依據：

- 各工具的步驟：tools/converters.py 的 TOOLS、tools/py_tools.py
- converter21.register(HUMDRUM／ABC) 只替換指定的 subconverter，MusicXML 讀寫仍是 music21（converter21/__init__.py:55–63）
- converter21 ABC reader = 內附 Vree abc2xml（VERSION 268）→ music21 MusicXML reader（converter21/abc/abcreader.py:17、74、95；abc2xml.py:24）
- converter21 ABC writer = music21 ScoreExporter → 內附 Vree xml2abc（VERSION 172）（converter21/abc/abcwriter.py:16、19、44、76；xml2abc.py:23）
- Verovio 的 MEI → Humdrum 是內嵌的 humlib mei2hum（_verovio.abi3.so 含符號 hum::Tool_mei2hum）
- olimpic Linearizer／Delinearizer 只用 xml.etree，不經 music21（app/linearization/*.py）

可用 = 成功率 ≥ 90% 且端到端可用率 ≥ 80%（括號內是門檻 80%/70%、100%/90% 的結果）。

| 集 | 方向 | 工具數 | 獨立引擎（群）| 全部共用 | 可用引擎 |
|---|---|---|---|---|---|
| kern-P | kern → musicxml | 3 | 2：{hum2xml}；{music21、converter21} | — | 2（2、1）|
| kern-M | kern → musicxml | 3 | 2：{hum2xml}；{music21、converter21} | — | 2（2、2）|
| musicxml-P | musicxml → kern | 3 | 3：{converter21:xml2kern}；{musicxml2hum}；{verovio:xml2kern} | — | 1（1、0）|
| musicxml-M | musicxml → kern | 3 | 3：{converter21:xml2kern}；{musicxml2hum}；{verovio:xml2kern} | — | 2（2、2）|
| abc-M | abc → musicxml | 3 | 2：{abc2xml、legato:abc2xml}；{music21:abc2xml} | — | 2（2、1）|
| musicxml-P | musicxml → abc | 2 | 1：{xml2abc、converter21:xml2abc} | Vree xml2abc | 1（1、1）|
| musicxml-M | musicxml → abc | 2 | 1：{xml2abc、converter21:xml2abc} | Vree xml2abc | 1（1、1）|
| kern-P | kern → abc | 3 | 2：{converter21:kern2abc、music21+xml2abc}；{hum2abc} | — | 2（2、2）|
| kern-M | kern → abc | 3 | 2：{converter21:kern2abc、music21+xml2abc}；{hum2abc} | — | 2（2、2）|
| abc-M | abc → kern | 2 | 1：{converter21:abc2kern、abc2xml+musicxml2hum} | Vree abc2xml | 1（1、1）|
| musicxml-P | lmx → musicxml | 1 | 1：{olimpic:delinearize} | — | 1（1、1）|
| musicxml-P | musicxml → lmx | 1 | 1：{olimpic:linearize} | — | 1（1、1）|

| 工具 | 元件 |
|---|---|
| music21 | music21 Humdrum reader → music21 MusicXML writer |
| converter21 | converter21 Humdrum reader → music21 MusicXML writer |
| hum2xml | humextra hum2xml |
| musicxml2hum | humlib musicxml2hum |
| converter21:xml2kern | music21 MusicXML reader → converter21 Humdrum writer |
| verovio:xml2kern | Verovio MusicXML importer → humlib mei2hum |
| abc2xml | Vree abc2xml |
| legato:abc2xml | LEGATO cleanup_abc → Vree abc2xml |
| music21:abc2xml | music21 ABC reader → music21 MusicXML writer |
| xml2abc | Vree xml2abc |
| converter21:xml2abc | music21 MusicXML reader → music21 MusicXML writer → Vree xml2abc |
| hum2abc | humextra hum2abc |
| converter21:kern2abc | converter21 Humdrum reader → music21 MusicXML writer → Vree xml2abc |
| music21+xml2abc | music21 Humdrum reader → music21 MusicXML writer → Vree xml2abc |
| converter21:abc2kern | Vree abc2xml → music21 MusicXML reader → converter21 Humdrum writer |
| abc2xml+musicxml2hum | Vree abc2xml → humlib musicxml2hum |
| olimpic:delinearize | olimpic Delinearizer |
| olimpic:linearize | olimpic Linearizer |

## 6. RQ3：織度（M − P）

⚠️ P 與 M 的語料不同（SMB 鋼琴譜 vs SMB 莫札特單手聲部；OLiMPiC vs PDMX），差距混了織度與語料。GT 平均音符數：kern-P 55.1、kern-M 40.3、musicxml-P 55.8、musicxml-M 19.1、abc-M 25.5。

| 方向 | 工具 | 平均 P | 平均 M | M − P | 成功 P／M | 端到端 P／M |
|---|---|---|---|---|---|---|
| kern → musicxml | music21 | 4.05 | 4.35 | 0.30 [-0.23, 0.78] | 100%／100% | 80%／95% |
| kern → musicxml | converter21 | 4.92 | 4.95 | 0.03 [-0.12, 0.17] | 100%／100% | 100%／100% |
| kern → musicxml | hum2xml | 4.05 | 4.60 | 0.55 [0.12, 1.02] | 100%／100% | 85%／100% |
| kern → abc | hum2abc | 4.75 | 4.95 | 0.20 [-0.10, 0.60] | 100%／100% | 90%／100% |
| kern → abc | converter21:kern2abc | 4.97 | 5.00 | 0.03 [0.00, 0.07] | 100%／100% | 100%／100% |
| kern → abc | music21+xml2abc | 3.98 | 4.17 | 0.20 [-0.47, 0.88] | 100%／100% | 70%／75% |
| musicxml → kern | musicxml2hum | 4.17 | 4.90 | 0.73 [0.18, 1.36] | 90%／100% | 60%／100% |
| musicxml → kern | converter21:xml2kern | 4.42 | 4.90 | 0.48 [0.01, 1.06] | 95%／100% | 80%／100% |
| musicxml → kern | verovio:xml2kern | — | 1.90 | — | 0%／100% | 0%／5% |
| musicxml → abc | xml2abc | 4.85 | 5.00 | 0.15 [0.00, 0.30] | 100%／100% | 100%／100% |
| musicxml → abc | converter21:xml2abc | 4.45 | 5.00 | 0.55 [0.18, 1.00] | 95%／80% | 85%／80% |

## 7. 成熟度矩陣（S0）

**鋼琴譜**（每格：工具數／獨立引擎／可用引擎；最佳工具的端到端可用率、平均分、主要錯誤）

| 來源 \ 目標 | kern | musicxml | abc | lmx |
|---|---|---|---|---|
| kern |  | 3／2／2；converter21 100%、4.92、extra | 3／2／2；converter21:kern2abc 100%、4.97、rhythm | （沒有直接工具） |
| musicxml | 3／3／1；converter21:xml2kern 80%、4.42、voice_staff |  | 2／1／1；xml2abc 100%、4.85、key_time、voice_staff、expression | 1／1／1；olimpic:linearize 100%、4.60、expression |
| abc | （沒有 ABC 鋼琴譜的原生語料） | （沒有 ABC 鋼琴譜的原生語料） |  | （沒有直接工具） |
| lmx | （沒有直接工具） | 1／1／1；olimpic:delinearize 100%、4.33、expression | （沒有直接工具） |  |

**單聲部**（每格：工具數／獨立引擎／可用引擎；最佳工具的端到端可用率、平均分、主要錯誤）

| 來源 \ 目標 | kern | musicxml | abc | lmx |
|---|---|---|---|---|
| kern |  | 3／2／2；converter21 100%、4.95、rhythm | 3／2／2；converter21:kern2abc 100%、5.00、— | （沒有直接工具） |
| musicxml | 3／3／2；musicxml2hum 100%、4.90、clef |  | 2／1／1；xml2abc 100%、5.00、— | （LMX 只做鋼琴譜） |
| abc | 2／1／1；converter21:abc2kern 100%、4.90、pitch、rhythm | 3／2／2；abc2xml 100%、5.00、— |  | （沒有直接工具） |
| lmx | （沒有直接工具） | （LMX 只做鋼琴譜） | （沒有直接工具） |  |

## 8. RQ4：自動指標（musicdiff OMR-NED）

版本：converter21 4.0.2、music21 10.5.0、musicdiff 5.2。OMR-NED 越低越好，所以和人工分數的相關**應為負**。方案 C = converter21（主要，musicdiff 預設）；M = music21 內建 parser（spec 原訂，2026-10-17 改作對照：它會讀錯合格的 ABC 與移調的 kern）。細節等級 Default = AllObjects（主要）、NoSlurs = 不含圓滑線、NotesAndRests = 只看音符與休止符。ρ 的 CI 以頁 bootstrap。

**健全檢查**：C：control:identity 通過 12、control:planted 通過 12、gt 通過 100；M：control:identity 通過 12、control:planted 通過 12、gt GT 指標讀不了 1、gt 通過 99

**人評過、指標的狀態**：C：ok 531；M：misparsed_pred 175、ok 353、unscorable_gt 3

| 格 | C | M |
|---|---|---|
| abc-M|abc2xml | 0 | 1 |
| musicxml-P|xml2abc | 0 | 20 |
| musicxml-M|xml2abc | 0 | 20 |
| musicxml-P|converter21:xml2abc | 0 | 19 |
| musicxml-M|converter21:xml2abc | 0 | 16 |
| kern-P|hum2abc | 0 | 20 |
| kern-P|converter21:kern2abc | 0 | 20 |
| kern-M|converter21:kern2abc | 0 | 20 |
| kern-P|music21+xml2abc | 0 | 20 |
| kern-M|music21+xml2abc | 0 | 20 |
| abc-M|converter21:abc2kern | 0 | 1 |
| abc-M|abc2xml+musicxml2hum | 0 | 1 |

### 8.1 逐 item 相關

| 方案 | 細節 | 範圍 | n | Spearman ρ | Kendall τ-b |
|---|---|---|---|---|---|
| C | Default | 全部 | 531 | -0.540 [-0.61, -0.47] | -0.466 |
| C | Default | 排除 GT 端循環 | 317 | -0.608 [-0.69, -0.52] | -0.513 |
| C | NoSlurs | 全部 | 531 | -0.504 [-0.58, -0.43] | -0.435 |
| C | NoSlurs | 排除 GT 端循環 | 317 | -0.562 [-0.65, -0.47] | -0.476 |
| C | NotesAndRests | 全部 | 531 | -0.531 [-0.62, -0.44] | -0.496 |
| C | NotesAndRests | 排除 GT 端循環 | 317 | -0.558 [-0.66, -0.45] | -0.506 |
| M | Default | 全部 | 353 | -0.163 [-0.27, -0.04] | -0.125 |
| M | Default | 排除 GT 端循環 | 255 | -0.254 [-0.38, -0.12] | -0.196 |
| M | NoSlurs | 全部 | 353 | -0.171 [-0.28, -0.05] | -0.132 |
| M | NoSlurs | 排除 GT 端循環 | 255 | -0.262 [-0.39, -0.13] | -0.202 |
| M | NotesAndRests | 全部 | 353 | -0.231 [-0.34, -0.12] | -0.186 |
| M | NotesAndRests | 排除 GT 端循環 | 255 | -0.293 [-0.42, -0.15] | -0.235 |
| C | Default | 讀不了的輸出當 1.0 | 531 | -0.540 [-0.61, -0.47] | -0.466 |
| M | Default | 讀不了的輸出當 1.0 | 528 | 0.033 [-0.05, 0.12] | 0.024 |

各方向（Default）：

| 集 | 方向 | n（C）| ρ（C）| ρ（M）|
|---|---|---|---|---|
| kern-P | kern → musicxml | 60 | -0.635 [-0.84, -0.39] | -0.060 [-0.30, 0.25] |
| kern-M | kern → musicxml | 60 | -0.312 [-0.55, -0.03] | 0.019 [-0.21, 0.28] |
| musicxml-P | musicxml → kern | 37 | -0.488 [-0.75, -0.12] | -0.376 [-0.69, 0.07] |
| musicxml-M | musicxml → kern | 60 | -0.808 [-0.90, -0.72] | -0.675 [-0.82, -0.52] |
| abc-M | abc → musicxml | 39 | -0.342 [-0.57, -0.08] | 0.294 [0.16, 0.45] |
| musicxml-P | musicxml → abc | 39 | -0.223 [-0.52, 0.09] | — |
| musicxml-M | musicxml → abc | 36 | — | — |
| kern-P | kern → abc | 60 | -0.312 [-0.53, -0.08] | — |
| kern-M | kern → abc | 60 | -0.451 [-0.67, -0.21] | -0.358 [-0.62, -0.32] |
| abc-M | abc → kern | 40 | -0.501 [-0.85, 0.08] | -0.145 [-0.55, 0.30] |
| musicxml-P | lmx → musicxml | 20 | -0.680 [-0.86, -0.36] | -0.680 [-0.86, -0.35] |
| musicxml-P | musicxml → lmx | 20 | -0.638 [-0.84, -0.31] | -0.638 [-0.84, -0.28] |

### 8.2 工具排名是否一致（Default；人工與指標都只用指標算得出來的 item）

同序 = 人工平均分得出高低的每一對工具，指標都指向同一邊（人工打平的配對不比；比不到任何一對記為 —）。

| 集 | 方向 | 人工（C 算得出的 item）| 指標 C | 同序（C）| 指標 M | 同序（M）| M、C 同序 |
|---|---|---|---|---|---|---|---|
| kern-P | kern → musicxml | converter21 > hum2xml > music21 | converter21 > hum2xml > music21 | 是 | music21 > hum2xml > converter21 | **否** | **否** |
| kern-M | kern → musicxml | converter21 > hum2xml > music21 | converter21 > hum2xml > music21 | 是 | music21 > hum2xml > converter21 | **否** | **否** |
| musicxml-P | musicxml → kern | converter21:xml2kern > musicxml2hum | converter21:xml2kern > musicxml2hum | 是 | musicxml2hum > converter21:xml2kern | **否** | **否** |
| musicxml-M | musicxml → kern | converter21:xml2kern > musicxml2hum > verovio:xml2kern | converter21:xml2kern > musicxml2hum > verovio:xml2kern | 是 | converter21:xml2kern > musicxml2hum > verovio:xml2kern | 是 | 是 |
| abc-M | abc → musicxml | abc2xml > music21:abc2xml | abc2xml > music21:abc2xml | 是 | music21:abc2xml > abc2xml | **否** | **否** |
| musicxml-P | musicxml → abc | xml2abc > converter21:xml2abc | xml2abc > converter21:xml2abc | 是 | — | — | — |
| musicxml-M | musicxml → abc | converter21:xml2abc > xml2abc | xml2abc > converter21:xml2abc | — | — | — | — |
| kern-P | kern → abc | converter21:kern2abc > hum2abc > music21+xml2abc | hum2abc > converter21:kern2abc > music21+xml2abc | **否** | — | — | — |
| kern-M | kern → abc | converter21:kern2abc > hum2abc > music21+xml2abc | hum2abc > converter21:kern2abc > music21+xml2abc | **否** | hum2abc | — | — |
| abc-M | abc → kern | abc2xml+musicxml2hum > converter21:abc2kern | converter21:abc2kern > abc2xml+musicxml2hum | — | converter21:abc2kern > abc2xml+musicxml2hum | — | 是 |

### 8.3 配對方向是否一致（Default）

人工差 = a − b（分數，越高越好）；指標差 = a − b（OMR-NED，越低越好）。一致 = 兩者指向同一個較好的工具。

| 集 | 方向 | a | b | 人工差 | p_holm | 指標差 C | 一致 C | 指標差 M | 一致 M |
|---|---|---|---|---|---|---|---|---|---|
| kern-P | kern → musicxml | music21 | converter21 | -0.88 | 0.000 | 0.053 | 是 | -0.044 | **否** |
| kern-P | kern → musicxml | music21 | hum2xml | 0.00 | 1.000 | 0.018 | — | -0.032 | — |
| kern-P | kern → musicxml | converter21 | hum2xml | 0.88 | 0.000 | -0.036 | 是 | 0.011 | **否** |
| kern-M | kern → musicxml | music21 | converter21 | -0.60 | 0.012 | 0.059 | 是 | -0.082 | **否** |
| kern-M | kern → musicxml | music21 | hum2xml | -0.25 | 0.250 | 0.053 | 是 | -0.054 | **否** |
| kern-M | kern → musicxml | converter21 | hum2xml | 0.35 | 0.078 | -0.005 | 是 | 0.027 | **否** |
| musicxml-P | musicxml → kern | musicxml2hum | converter21:xml2kern | -0.24 | 0.375 | 0.025 | 是 | 0.021 | 是 |
| musicxml-M | musicxml → kern | musicxml2hum | converter21:xml2kern | 0.00 | 1.000 | 0.001 | — | 0.004 | — |
| musicxml-M | musicxml → kern | musicxml2hum | verovio:xml2kern | 3.00 | 0.000 | -0.799 | 是 | -0.710 | 是 |
| musicxml-M | musicxml → kern | converter21:xml2kern | verovio:xml2kern | 3.00 | 0.000 | -0.799 | 是 | -0.714 | 是 |
| abc-M | abc → musicxml | abc2xml | music21:abc2xml | 0.16 | 0.250 | -0.027 | 是 | 0.035 | **否** |
| musicxml-P | musicxml → abc | xml2abc | converter21:xml2abc | 0.39 | 0.062 | -0.007 | 是 | — | — |
| musicxml-M | musicxml → abc | xml2abc | converter21:xml2abc | 0.00 | 1.000 | 0.000 | — | — | — |
| kern-P | kern → abc | hum2abc | converter21:kern2abc | -0.23 | 0.500 | -0.032 | **否** | — | — |
| kern-P | kern → abc | hum2abc | music21+xml2abc | 0.78 | 0.064 | -0.051 | 是 | — | — |
| kern-P | kern → abc | converter21:kern2abc | music21+xml2abc | 1.00 | 0.003 | -0.020 | 是 | — | — |
| kern-M | kern → abc | hum2abc | converter21:kern2abc | -0.05 | 1.000 | -0.006 | **否** | — | — |
| kern-M | kern → abc | hum2abc | music21+xml2abc | 0.78 | 0.014 | -0.072 | 是 | — | — |
| kern-M | kern → abc | converter21:kern2abc | music21+xml2abc | 0.82 | 0.006 | -0.066 | 是 | — | — |
| abc-M | abc → kern | converter21:abc2kern | abc2xml+musicxml2hum | 0.00 | 1.000 | -0.009 | — | -0.004 | — |

### 8.4 換 parser 的影響：每格平均 OMR-NED（Default）

| 集 | 工具 | C 平均（n）| M 平均（n）| M 算不出 | GT 端循環（C／M）|
|---|---|---|---|---|---|
| kern-P | music21 | 0.065（20）| 0.048（20）| 0 | —／music21 Humdrum reader |
| kern-M | music21 | 0.091（20）| 0.032（20）| 0 | —／music21 Humdrum reader |
| kern-P | converter21 | 0.012（20）| 0.091（20）| 0 | converter21 Humdrum reader／— |
| kern-M | converter21 | 0.032（20）| 0.113（20）| 0 | converter21 Humdrum reader／— |
| kern-P | hum2xml | 0.048（20）| 0.080（20）| 0 | —／— |
| kern-M | hum2xml | 0.037（20）| 0.086（20）| 0 | —／— |
| musicxml-P | musicxml2hum | 0.064（18）| 0.196（18）| 0 | —／— |
| musicxml-M | musicxml2hum | 0.005（20）| 0.138（20）| 0 | —／— |
| musicxml-P | converter21:xml2kern | 0.062（19）| 0.209（19）| 0 | music21 MusicXML reader／music21 MusicXML reader |
| musicxml-M | converter21:xml2kern | 0.005（20）| 0.134（20）| 0 | music21 MusicXML reader／music21 MusicXML reader |
| musicxml-M | verovio:xml2kern | 0.804（20）| 0.848（20）| 0 | —／— |
| abc-M | abc2xml | 0.003（20）| 0.039（19）| 1 | Vree abc2xml／— |
| abc-M | music21:abc2xml | 0.031（19）| 0.005（19）| 0 | —／music21 ABC reader |
| musicxml-P | xml2abc | 0.010（20）| —（0）| 20 | —／— |
| musicxml-M | xml2abc | 0.001（20）| —（0）| 20 | —／— |
| musicxml-P | converter21:xml2abc | 0.016（19）| —（0）| 19 | music21 MusicXML reader／music21 MusicXML reader |
| musicxml-M | converter21:xml2abc | 0.001（16）| —（0）| 16 | music21 MusicXML reader／music21 MusicXML reader |
| kern-P | hum2abc | 0.008（20）| —（0）| 20 | —／— |
| kern-M | hum2abc | 0.017（20）| 0.227（20）| 0 | —／— |
| kern-P | converter21:kern2abc | 0.039（20）| —（0）| 20 | converter21 Humdrum reader／— |
| kern-M | converter21:kern2abc | 0.023（20）| —（0）| 20 | converter21 Humdrum reader／— |
| kern-P | music21+xml2abc | 0.059（20）| —（0）| 20 | —／music21 Humdrum reader |
| kern-M | music21+xml2abc | 0.089（20）| —（0）| 20 | —／music21 Humdrum reader |
| abc-M | converter21:abc2kern | 0.003（20）| 0.101（19）| 1 | Vree abc2xml、music21 MusicXML reader／— |
| abc-M | abc2xml+musicxml2hum | 0.012（20）| 0.105（19）| 1 | Vree abc2xml／— |
| musicxml-P | olimpic:delinearize | 0.015（20）| 0.015（20）| 0 | —／— |
| musicxml-P | olimpic:linearize | 0.015（20）| 0.015（20）| 0 | —／— |

### 8.5 錯誤類別對照（C、Default）

人工 = S0 用到的評分者有勾；指標 = 對應的 edit 類別 > 0。對應表見 `analysis.json` 的 `rq4.category_map`。

| 類別 | 兩者都有 | 只有人工 | 只有指標 | 都沒有 | 指標抓到人工的比例 |
|---|---|---|---|---|---|
| accidental | 6 | 0 | 55 | 470 | 100% |
| clef | 5 | 2 | 62 | 462 | 71% |
| expression | 30 | 2 | 91 | 408 | 94% |
| key_time | 12 | 8 | 69 | 442 | 60% |
| missing | 13 | 12 | 22 | 484 | 52% |
| pitch | 5 | 5 | 54 | 467 | 50% |
| rhythm | 11 | 9 | 86 | 425 | 55% |
| tie_slur | 56 | 4 | 41 | 430 | 93% |
| voice_staff | 2 | 7 | 78 | 444 | 22% |

### 8.6 不一致的個案（C、Default）

**指標 ≤ 0.01 但人工 ≤ 3（全部）**

| 集 | 工具 | sid | 人工 | OMR-NED | 指標的 edit |
|---|---|---|---|---|---|
| kern-P | hum2abc | chopin_mazurka41_1__mazurka41_1_4__r5 | 3.00 | 0.000 |  |
| musicxml-P | converter21:xml2abc | 6115317_p1-s1 | 2.00 | 0.002 | wrong clef 1 |
| kern-P | hum2abc | joplin_nonpareil__nonpareil_3__r4 | 2.00 | 0.003 | wrong barline 2 |
| musicxml-P | converter21:xml2kern | 6986065_p1-s3 | 3.00 | 0.007 | wrong staff group name/abbrev 3 |

**人工 5 分但指標最高的 10 個**

| 集 | 工具 | sid | 人工 | OMR-NED | 指標的 edit |
|---|---|---|---|---|---|
| kern-M | music21 | test_mono_scores_mozart_sonata11_3_left_hand__r3 | 5.00 | 0.419 | wrong note 148、wrong slur 8 |
| kern-M | hum2xml | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.211 | wrong flag/beam 40、wrong slur 2、wrong timesig 3 |
| kern-M | music21+xml2abc | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.207 | wrong flag/beam 40、wrong slur 2、wrong timesig 3 |
| kern-P | converter21:kern2abc | joplin_nonpareil__nonpareil_3__r4 | 5.00 | 0.207 | wrong note 120 |
| kern-M | music21 | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.200 | wrong flag/beam 38、wrong slur 2、wrong timesig 3 |
| kern-M | converter21 | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.198 | wrong flag/beam 40、wrong staff group 4 |
| kern-M | converter21:kern2abc | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.196 | wrong flag/beam 40、wrong timesig 3 |
| kern-P | converter21:kern2abc | chopin_mazurka06_3__mazurka06_3_1__r2 | 5.00 | 0.190 | wrong direction 6、wrong note 94、wrong slur 5 |
| kern-M | hum2abc | test_mono_scores_mozart_Rondo_in_F_für_Clavier_-_KV_533_116_right_hand__r1 | 5.00 | 0.178 | wrong flag/beam 36、wrong timesig 3 |
| kern-P | music21 | chopin_prelude28_02__prelude28_02_1__r0 | 5.00 | 0.163 | wrong accidental 4、wrong flag/beam 64、wrong staff group 4 |

