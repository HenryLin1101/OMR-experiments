# 部署與驗證記錄

2026-10-09：本機 Python 3.11.4；主框架 musicdiff 5.2、Verovio 6.3.0。Fixtures 正確、錯音、無法解析三條流程已驗證；不代表真實 OMR 模型成果。

kai：NVIDIA TITAN RTX 24 GB；既有 LEGATO 環境 PyTorch 2.6.0+cu124，CUDA 可用；既有 LEGATO checkout `191e70ce44c609ae68e8e1f74fa674db8bf50695`。新實驗已部署到 `/home/allegro/omr-scenario-benchmark`。

SMT++、LEGATO 與 Zeus 已完成共同掃描資料試跑，結果見下方。LEGATO 2 暫未介接。

## 真實 LEGATO pilot

已完成 kai 既有 `eval_pdmx_test` 前兩筆：推論、ABC 轉換、MusicXML 評分、SVG 渲染、gold-native roundtrip 全部成功。兩筆 note F1 均為 1、OMR-NED 均為 0。這只是流程試跑，未核對資料與訓練重疊，不可據此宣稱泛化效果。

資料的 gold MusicXML 由既有 ABC 經同一 abc2xml 轉換器產生，並非獨立核查的記譜 ground truth；此基準會繼承轉換器的資訊損失。原始影像／標註不重新發布。

LEGATO checkpoint resolved SHA `0a3e974e4a61a138f2d35f54405271f8d4ae3c86`；greedy、max_length 2048、fp16。首筆模型載入約 7.94 秒、推論約 2.47 秒，僅為單次 pilot，不是速度 benchmark。

Hugging Face Lieder 固定 revision `23aeec1819f459e22fc27e1950b19a8e5187fc33`；現有 kai 帳號存取被 gated，需使用已取得核准的帳號登入。

修復：LEGATO 官方 loader 將 revision kwargs 轉傳到獨立 vision encoder，導致 decoder SHA 被套到 encoder；adapter 改為先解析 decoder snapshot 的本地路徑，再呼叫原 loader。

## 三模型合成相容性測試

自有一小節雙譜表 smoke input：LEGATO 與 Zeus 已完成原生輸出、轉換、渲染、評分。Zeus 的 TensorFlow 2.12 找不到相容 GPU runtime，因此用 CPU；不能與 GPU 模型直接比較耗時。

SMT++：歷史 `SMT-plusplus` repo 的 decoder 名稱與 PRAIG checkpoint 不匹配，已放棄該組合。改用現行 SMT commit `20d8240c47b4a1851e9a5aa5a0ca3d0ddbc16da8` 與 Transformers 4.40.2，可以完整匹配 checkpoint；adapter 現在強制拒絕 missing/unexpected/mismatched keys。原生預測沒有音符，轉換階段正確記為 failed；這是 smoke input 的辨識結果，不代表完整資料集表現。

`three-model-smoke` 至 `v3` 為除錯紀錄，不列入實驗排名。`v4` 通過權重匹配檢查，保留實際解析失敗。原始與失敗輸出都留在 kai 的 runs 目錄，不發布第三方資料。

## 官方掃描 test pilot（已完成）

來源為官方 `olimpic-1.0-scanned.2024-02-12.tar.gz`，使用 `samples.test.txt` 的兩個不同作品：`6586696/p4-s1`、`6302395/p4-s1`。每個模型相同影像，共 6 次推論。最終結果在 kai `runs/olimpic-three-model-pilot-v3`。

| 組合 | 成功轉換／評分 | 成功樣本平均 OMR-NED | 成功樣本平均 note F1 |
|---|---:|---:|---:|
| SMT++ + Kern | 0/2 | NA | NA |
| LEGATO + ABC | 2/2 | 0.84365 | 0.01310 |
| Zeus + LMX | 2/2 | 0.04714 | 0.95136 |

只用兩個 system，不能據此做整體模型排名；這個切分、輸入範圍及影像來源對各模型的匹配程度不同。此處用嚴格 Kern parser，SMT++ 未形成可評分的符號譜；保留 native 與 restored Kern，後續可另做寬鬆 parser 實驗，但不能替換此協議而不改報告。

SMT++ 官方訓練序列省略固定的兩欄 `**kern` header，因此用 converter 明確還原。影像等比例縮放到 checkpoint maxw/maxh，避免 positional embedding 尺寸超限。權重固定 SHA `6f8d5c093d218a71117ef51492efc2952adcc217`，與現行 SMT 程式完整匹配。

最終 main framework 4 個回歸測試已通過；初版 GitHub CI 成功。後續程式版本的 CI 狀態以 GitHub Actions 為準。
