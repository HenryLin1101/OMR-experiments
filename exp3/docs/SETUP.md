# 獨立環境與模型設定

主評估環境 Python 3.11；Zeus 用 Python 3.10，LEGATO 按官方環境。模型權重不提交 Git。

## LEGATO

```bash
git clone https://github.com/guang-yng/legato third_party/legato
python3.12 -m venv .venv-legato
.venv-legato/bin/pip install -r third_party/legato/requirements.txt
```

接受 Hugging Face LEGATO 與其依賴模型的存取條件並登入。初次下載可能包含大型 vision backbone，需核對空間。不要把 token 寫入配置或 repo。

kai 已有 `/home/allegro/legato/.venv` 與 checkpoint cache，`configs/kai-legato.json` 重用此環境，wrapper 自有目錄。不修改原專案。

## SMT / SMT++

官方 repo 現已整合；依 checkpoint 選相容的程式 commit。候選 config 使用 PRAIG/smt-fp-grandstaff；未完成實測前不能假設最新 SMT 類別能載入舊 checkpoint。

```bash
git clone https://github.com/antoniorv6/SMT third_party/SMT
cd third_party/SMT
uv sync
```

把配置的 Python 指向此 repo 的 `.venv/bin/python`。腳本按官方 `SMTModelForCausalLM.predict()`，保留預設 decoding；若要更改長度與 beam，須修改相容版本的 API 並記錄。

## Zeus

```bash
python3.10 -m venv .venv-zeus
.venv-zeus/bin/pip install 'zeus @ git+https://github.com/OmniOMR/zeus.git@c8569eb1c8b5bb24511de6a5e53ef2450de6206c'
```

官方提供原始 2024 grandstaff / OLiMPiC 模型下載： https://github.com/ufal/olimpic-icdar24/releases 。解壓到 `models/`，將 `.model` 目錄路徑填進 config。LMX 轉換使用 Zeus package 的 `lmx_to_musicxml`。目前未部署自動整頁切割／合併。

## Linux GPU

先用 `nvidia-smi` 檢查可用 GPU。主框架不依賴 CUDA；各模型使用自身 PyTorch/TensorFlow 環境。先跑 1–2 頁，再擴大；不要直接下載全部資料或重訓。模型及資料 revision 確認後固定，執行 `pip freeze` 保存環境。

## kai 已部署的相容版本

- 評估 `.venv`：Python 3.12 + MusicDiff 5.2 + Verovio 6.3.0。
- LEGATO 使用既有 `.venv`；decoder 固定 SHA 由 snapshot 本地路徑載入，避免 upstream revision 轉傳問題。
- SMT++ `.venv-smt`：使用 `.pth` 讀取既有 LEGATO 的 torch/torchvision，另外本地安裝 Transformers 4.40.2、opencv-python-headless、scikit-image、loguru。既有 LEGATO 套件未改動；重建時需保留其路徑或獨立安裝 torch。repo 使用現行 SMT 查核 commit，歷史 SMT-plusplus 不匹配本 checkpoint。
- Zeus `.venv-zeus`：uv 管理的 Python 3.10，Zeus commit 固定；已下載官方 2024 OLiMPiC snapshot。当前 CPU 推論；GPU runtime 尚未配置。
- `configs/kai-three-models.json` 已可發起三模型 system 比較，失敗階段明確保存。
