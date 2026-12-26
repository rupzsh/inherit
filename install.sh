#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
for cmd in uv c++ curl sha256sum bwrap; do
  command -v "$cmd" >/dev/null || { echo "Install $cmd first (bwrap comes from bubblewrap)."; exit 1; }
done
uv venv --managed-python --allow-existing --python 3.12 .venv
uv pip sync --python .venv/bin/python requirements.txt
mkdir -p data/potion data/tokens
download() {
  if ! echo "$1  $2" | sha256sum --check --status 2>/dev/null; then
    curl -q --fail --location --proto '=https' --retry 2 -o "$2.part" "$3"
    echo "$1  $2.part" | sha256sum --check
    mv "$2.part" "$2"
  fi
}
base=https://huggingface.co/minishlab/potion-base-8M/resolve/bf8b056651a2c21b8d2565580b8569da283cab23
download 2a6ac0e9aaa356a68a5688070db78fc3a464fefe85d2f06a1905ce3718687553 data/potion/config.json "$base/config.json"
download f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2 data/potion/model.safetensors "$base/model.safetensors"
download e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50 data/potion/tokenizer.json "$base/tokenizer.json"
download 446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d data/tokens/fb374d419588a4632f3f557e76b4b70aebbca790 https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken
c++ -O3 -std=c++17 -shared -fPIC rank.cpp -o data/rank.so
chmod +x memory
./memory doctor
