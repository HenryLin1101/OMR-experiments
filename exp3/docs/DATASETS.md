# 資料集清單（2026-10-09 查核）

| 資料 | 情境與測試切分 | 標註／用途 | 官方入口 |
|---|---|---|---|
| PrIMuS / Camera-PrIMuS | 單聲部 incipit；需固定選定實作的 split manifest | semantic / agnostic 等；Camera 是模擬失真 | https://grfia.dlsi.ua.es/primus/ |
| GrandStaff | 雙譜表短片段；HF train/val/test | Kern 系列；模型域內測試 | https://huggingface.co/datasets/PRAIG/grandstaff |
| OLiMPiC | 鋼琴 system；synthetic train/dev/test，scanned dev/test | MusicXML / LMX；真實掃描落差 | https://github.com/ufal/olimpic-icdar24 |
| FP-GrandStaff | 鋼琴整頁；核對版本與授權／存取要求 | Kern 系列；整頁辨識 | https://github.com/antoniorv6/SMT-plusplus |
| SMB | 685 頁、多織體；使用官方 benchmark manifest | Kern；跨情境評估 | https://grfia.dlsi.ua.es/smb/ |
| OSSQ-OMR | 弦樂四重奏 system/part；四組作品層級切分 | LMXE / Kern / ABC；共同有效樣本交集 | https://github.com/MALerLab/string-quartet-omr-benchmark |
| LEGATO OpenScore-Lieder | 64 頁鋼琴評估；人聲遮罩；掃描 PDF 衍生與渲染 | MusicXML；先跑 pilot，不能測歌詞 | https://huggingface.co/datasets/guangyangmusic/OpenScore-Lieder |

HF importer 目前為影像欄位 + MusicXML 文字欄位設計；其他資料需先整理為共同 JSONL manifest，不能把 Kern 欄位假裝成 MusicXML。下載前核對來源授權；不重新發布資料或權重。

OSSQ 三種格式涵蓋的樣本不同：轉換檢查排除約 5% Kern、21% ABC system 樣本。保留各格式 coverage，控制格式實驗使用官方共同交集。

聲樂、SATB、管弦樂可由完整符號語料渲染，但要另做標註核查、作品分組切分和授權記錄；不是現成 OMR 測試集。不能將「尚未找到」寫成「不存在」。

## 來源與版本

- SMT 官方目前整合 SMT/SMT++：https://github.com/antoniorv6/SMT ，查核 commit `20d8240c47b4a1851e9a5aa5a0ca3d0ddbc16da8`。現代 SMT 程式是否相容舊 PRAIG SMT++ checkpoint 必須實測；models.example.json 是候選設定，不是已驗證結果。
- LEGATO：https://github.com/guang-yng/legato ，查核 commit `6f4187bd4993797a0ebc329e93c11993786b24bf`；kai 既有 checkout 另記於 deployment 文件。
- Zeus 現在有獨立 package：https://github.com/OmniOMR/zeus ，查核 commit `c8569eb1c8b5bb24511de6a5e53ef2450de6206c`；Python 3.10 / TensorFlow 2.12。原始鋼琴 snapshots 在 https://github.com/ufal/olimpic-icdar24/releases 。
- LEGATO 2：https://arxiv.org/abs/2607.05769 。尚未確認對應完整官方可用入口，暫不列為已介接。
- MusicDiff：https://github.com/gregchapman-dev/musicdiff 。
- 渲染：https://www.verovio.org/ 。
