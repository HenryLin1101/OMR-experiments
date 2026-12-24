#!/usr/bin/env bash
#
# OMR 實驗一、二 —— Linux 環境重建腳本
#
# 用法：
#   ./setup.sh              # 執行 prereqs → repos → envs → weights → verify（不含資料集）
#   ./setup.sh datasets     # 額外下載 olimpic-1.0-scanned（335MB）
#   ./setup.sh verify       # 只跑驗證
#   ./setup.sh repos envs   # 只跑指定步驟
#
# 前置條件：
#   - uv（沒有的話腳本會自動安裝，不需 sudo）
#   - 已 hf auth login，且帳號已取得 meta-llama/Llama-3.2-11B-Vision 的存取權
#     （LEGATO 的 vision encoder 來自這個 gated repo，沒有權限會在載入時失敗）
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# HuggingFace cache 預設在 ~/.cache/huggingface，光是 Llama-3.2-11B-Vision 就要 20GB 以上，
# 所以一律把 cache 放到專案目錄下。
export HF_HOME="${HF_HOME:-$ROOT/.hf-cache}"

# uv 的 cache 預設在 ~/.cache/uv，會長到數 GB（torch 就近 1GB）。家目錄空間有限，
# 一併放到專案下。放同一個檔案系統還有個好處：uv 可以用 hardlink 而非整份複製。
export UV_CACHE_DIR="${UV_CACHE_DIR:-$ROOT/.uv-cache}"

# 固定 commit，確保遠端重建到與開發時一致的狀態
LEGATO_REF=179c228d3d5f67113cf739b44891b3abe046f1dc
SMT_REF=afcdefdf4e94d6374f099fc110a42355f23a0154
OLIMPIC_REF=a30b153ef10b81b58639daa8f937fccdd7e3e231

# Python 版本不是隨便選的，不要任意更換
LEGATO_PY=3.12    # torch 2.9.0 有 wheel；3.14 會讓 deepspeed 的 torch.compile 爆掉
SMT_PY=3.12       # uv.lock 釘 torch 2.6.0，無 cp314 wheel
OLIMPIC_PY=3.11   # TensorFlow 2.12 只支援到 3.11
EXP2_PY=3.12

# uv tool run 若不指定 --python，可能挑到系統上的舊 Python，一律釘住版本。
# 指令是 `hf`，不是 `huggingface-cli`——後者自 huggingface_hub 1.x 起已廢棄且不再運作。
HF_CLI=(uv tool run --python 3.12 --from huggingface_hub hf)

log()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[警告] %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[錯誤] %s\033[0m\n' "$*" >&2; exit 1; }

# --------------------------------------------------------------------------
step_prereqs() {
    log "檢查前置條件"
    command -v git  >/dev/null || die "找不到 git"
    command -v curl >/dev/null || die "找不到 curl"

    echo "HF_HOME = $HF_HOME"
    df -h "$ROOT" | tail -1 | sed 's/^/  可用空間: /'

    if ! command -v uv >/dev/null; then
        log "安裝 uv"
        curl -LsSf https://astral.sh/uv/install.sh | sh
        export PATH="$HOME/.local/bin:$PATH"
    fi
    uv --version

    if "${HF_CLI[@]}" auth whoami >/dev/null 2>&1; then
        echo "HuggingFace 已登入：$("${HF_CLI[@]}" auth whoami 2>/dev/null | head -1)"
    else
        warn "HuggingFace 未登入。LEGATO 需要 gated repo meta-llama/Llama-3.2-11B-Vision，"
        warn "請先執行：uv tool run --python 3.12 --from huggingface_hub hf auth login"
    fi
}

# --------------------------------------------------------------------------
clone_at() {  # clone_at <url> <dir> <ref>
    local url=$1 dir=$2 ref=$3
    if [ -d "$dir/.git" ]; then
        echo "$dir 已存在，跳過 clone"
    else
        git clone "$url" "$dir"
    fi
    git -C "$dir" fetch --quiet origin
    git -C "$dir" checkout --quiet "$ref"
    echo "$dir @ $(git -C "$dir" rev-parse --short HEAD)"
}

apply_patch() {  # apply_patch <dir> <patch 檔名>
    local dir=$1 patch="$ROOT/patches/$2"
    if git -C "$dir" apply --reverse --check "$patch" 2>/dev/null; then
        echo "$2 已套用過，跳過"
    else
        git -C "$dir" apply "$patch" || die "$2 套用失敗"
        echo "已套用 $2"
    fi
}

step_repos() {
    log "取得三個上游 repo（固定 commit）"
    clone_at https://github.com/guang-yng/legato.git      legato          "$LEGATO_REF"
    clone_at https://github.com/antoniorv6/SMT.git        SMT             "$SMT_REF"
    clone_at https://github.com/ufal/olimpic-icdar24.git  olimpic-icdar24 "$OLIMPIC_REF"

    log "套用本地修改"
    apply_patch legato          legato-local.patch
    apply_patch olimpic-icdar24 olimpic-local.patch
}

# --------------------------------------------------------------------------
step_envs() {
    log "建立 legato 環境（Python $LEGATO_PY）"
    uv venv --python "$LEGATO_PY" legato/.venv
    ln -sfn .venv legato/venv    # tools/convert.py、canonical_abc.py 用的是 legato/venv
    # requirements.txt 的 musicdiff 用 git+ssh，遠端多半沒設 SSH key，改成 HTTPS
    # deepspeed 只有多 GPU ZeRO 訓練才需要，推論不需要，預設排除以免編譯耗時
    sed -e 's#git+ssh://git@github.com/#git+https://github.com/#' \
        legato/requirements.txt > /tmp/legato-req.txt
    if [ "${WITH_DEEPSPEED:-0}" != "1" ]; then
        sed -i.bak '/^deepspeed$/d' /tmp/legato-req.txt && rm -f /tmp/legato-req.txt.bak
        echo "已排除 deepspeed（要裝的話：WITH_DEEPSPEED=1 ./setup.sh envs）"
    fi
    uv pip install --python legato/.venv/bin/python -r /tmp/legato-req.txt

    # Titan RTX 是 Turing（sm_75）。新版 PyTorch 的預設 CUDA build 有可能不含舊架構，
    # 真的缺的話所有 CUDA kernel 都跑不動，所以裝完立刻驗證，缺就退回 cu128 build。
    if ! legato/.venv/bin/python -c "
import torch, sys
sys.exit(0 if (not torch.cuda.is_available() or 'sm_75' in torch.cuda.get_arch_list()) else 1)
"; then
        warn "預設 torch build 不含 sm_75，改裝 cu128 build"
        uv pip install --python legato/.venv/bin/python --reinstall \
            --index-url https://download.pytorch.org/whl/cu128 torch==2.9.0
        legato/.venv/bin/python -c "import torch; print('  arch:', torch.cuda.get_arch_list())"
    fi

    log "建立 SMT 環境（Python $SMT_PY）"
    ( cd SMT && uv sync --python "$SMT_PY" )
    # uv sync 會改寫 uv.lock（格式 revision + 補上 pyproject 有但 lock 漏掉的 verovio）
    git -C SMT checkout uv.lock 2>/dev/null || true

    log "建立 olimpic 環境（Python $OLIMPIC_PY）"
    uv venv --python "$OLIMPIC_PY" olimpic-icdar24/.venv
    uv pip install --python olimpic-icdar24/.venv/bin/python -r olimpic-icdar24/requirements.txt
    # Linux 上 tensorflow==2.12.0 有官方 manylinux wheel，不需要 macOS 的 tensorflow-macos。
    # 刻意裝 CPU 版：Zeus 在 CPU 上跑 1493 個 system 只要約 1 分鐘，
    # 為它張羅 CUDA 11.8 + cuDNN 8.6（TF 2.12 的要求）不划算。
    uv pip install --python olimpic-icdar24/.venv/bin/python -r olimpic-icdar24/zeus/requirements.txt
    # olimpic 本身不需要，但 tools/ 的自製腳本要從 HuggingFace 抓 SMB。
    # 裝在這個 venv 是因為 TEDn 與 music21 都在這裡，node 數計算必須用同一個
    # music21 版本（10.5.0）——legato/venv 是 9.9.1，數字會對不上。
    # abc-xml-converter 提供 MusicXML → ABC 的 xml2abc。
    uv pip install --python olimpic-icdar24/.venv/bin/python \
        huggingface_hub music21==10.5.0 abc-xml-converter==1.0.1

    log "建立實驗二環境（Python $EXP2_PY）"
    uv venv --python "$EXP2_PY" exp2/.venv
    uv pip install --python exp2/.venv/bin/python -r exp2/requirements.txt
}

# --------------------------------------------------------------------------
step_weights() {
    log "下載模型權重"


    echo "SMT：PRAIG/smt-fp-grandstaff（42MB）"
    # 注意：SMT README 列的 antoniorv6/smt-* 與現行程式碼不相容（會靜默隨機初始化）
    "${HF_CLI[@]}" download PRAIG/smt-fp-grandstaff >/dev/null

    echo "LEGATO：guangyangmusic/legato（410MB）+ Llama-3.2-11B-Vision 的 vision encoder（gated，約 20GB）"
    "${HF_CLI[@]}" download guangyangmusic/legato >/dev/null
    "${HF_CLI[@]}" download meta-llama/Llama-3.2-11B-Vision >/dev/null || \
        warn "Llama-3.2-11B-Vision 下載失敗，請確認已在 HF 上取得該 repo 的存取權"

    echo "Zeus：zeus-olimpic-1.0-2024-02-12.model（25MB）"
    if [ ! -d olimpic-icdar24/zeus-olimpic-1.0-2024-02-12.model ]; then
        curl -sL -o /tmp/zeus.tgz \
            https://github.com/ufal/olimpic-icdar24/releases/download/zeus-release/zeus-olimpic-1.0-2024-02-12.model.tar.gz
        tar -xf /tmp/zeus.tgz -C olimpic-icdar24/
        rm -f /tmp/zeus.tgz
    fi
    ls olimpic-icdar24/zeus-olimpic-1.0-2024-02-12.model/
}

# --------------------------------------------------------------------------
step_datasets() {
    log "下載 olimpic-1.0-scanned（335MB 解壓後）"
    # 上游 Makefile 用 wget，這裡改 curl；步驟與 make install-olimpic-scanned 相同
    cd olimpic-icdar24
    if [ ! -d datasets/scanned ]; then
        mkdir -p datasets
        curl -sL -o datasets/olimpic-1.0-scanned.tgz \
            https://github.com/ufal/olimpic-icdar24/releases/download/datasets/olimpic-1.0-scanned.2024-02-12.tar.gz
        ( cd datasets && tar -xf olimpic-1.0-scanned.tgz )
        mv datasets/olimpic-1.0-scanned datasets/scanned
    fi
    .venv/bin/python zeus/create_pickle.py datasets/scanned test
    ls -lh datasets/scanned-test.pickle
    cd "$ROOT"
}

# --------------------------------------------------------------------------
step_verify() {
    log "驗證"

    echo "--- legato ---"
    legato/.venv/bin/python -c "
import torch, transformers, sys
print(f'  python {sys.version.split()[0]}  torch {torch.__version__}  transformers {transformers.__version__}')
print(f'  cuda available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'  gpu: {torch.cuda.get_device_name(0)}')
    print(f'  capability: sm_{\"\".join(map(str, torch.cuda.get_device_capability(0)))}')
    print(f'  torch 支援的架構: {torch.cuda.get_arch_list()}')
    # is_bf16_supported() 預設 including_emulation=True，任何裝置都會回 True（軟體模擬）。
    # 要問「有沒有硬體 bf16 tensor core」必須明確關掉 emulation。
    native = torch.cuda.is_bf16_supported(including_emulation=False)
    print(f'  bf16 硬體支援: {native}' + ('' if native else '  <- Turing 無原生 bf16，訓練請改用 fp16'))
"

    echo "--- SMT ---"
    ( cd SMT && .venv/bin/python -c "
import torch, sys
sys.path.insert(0,'.')
from smt_model import SMTModelForCausalLM
_, info = SMTModelForCausalLM.from_pretrained('PRAIG/smt-fp-grandstaff', output_loading_info=True)
bad = len(info['missing_keys']) + len(info['unexpected_keys']) + len(info['mismatched_keys'])
print(f'  權重載入: missing={len(info[\"missing_keys\"])} unexpected={len(info[\"unexpected_keys\"])} mismatched={len(info[\"mismatched_keys\"])}')
print('  ' + ('OK' if bad == 0 else '有問題 —— 請確認用的是 PRAIG/smt-fp-* 而非 antoniorv6/smt-*'))
" )

    echo "--- 磁碟 ---"
    du -sh "$HF_HOME" 2>/dev/null | sed 's/^/  HF cache: /' || true
    df -h "$ROOT" | tail -1 | sed 's/^/  /'

    echo "--- olimpic ---"
    ( cd olimpic-icdar24 && .venv/bin/python -m tests 2>&1 | tail -3 )
    ( cd olimpic-icdar24 && .venv/bin/python -c "
import tensorflow as tf
print(f'  tf {tf.__version__}  AbstractRNNCell={hasattr(tf.keras.layers,\"AbstractRNNCell\")}')
" 2>/dev/null | grep -v oneDNN )

    log "完成"
}

# --------------------------------------------------------------------------
STEPS=("$@")
if [ ${#STEPS[@]} -eq 0 ]; then
    STEPS=(prereqs repos envs weights verify)
fi
for s in "${STEPS[@]}"; do
    case "$s" in
        prereqs|repos|envs|weights|datasets|verify) "step_$s" ;;
        *) die "未知步驟：$s（可用：prereqs repos envs weights datasets verify）" ;;
    esac
done
