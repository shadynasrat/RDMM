#!/usr/bin/env bash
# Download the base model, the RDMM-8B adapter and the RDMM dataset (7.1 GB).
# Can be started again after an interruption; the two weight files are checked.
# Usage: fetch_models.sh <data>
set -euo pipefail
dest=${1:?usage: fetch_models.sh <data>}
hf=${HF_ENDPOINT:-https://huggingface.co}
tries=${TRIES:-50}
base=astronomer/Llama-3-8B-Instruct-GPTQ-4-Bit/resolve/82ea696da54c1ef4f56b9fd1dadaa7c1224bfd5b
rdmm=shadyy/RDMM/resolve/66a2a05ee8df04a4c8b844b00e55927e680fc3a8
base_sha=a24199f06f38235cde0b0f1a0385c20fd18af4222e3289bfca1927165e9b6b57
rdmm_sha=bf442dc3bc960e116de92b669fb8c200dc06f00958a18e67c23f27127d57a144
mkdir -p "$dest/models/base" "$dest/models/adapter"

matches() { echo "$2  $1" | sha256sum --check --status 2>/dev/null; }

# get <path on the server> <file>: small file, downloaded in one piece
get() {
    if [ ! -s "$2" ]; then
        curl -sSL --fail --retry "$tries" --retry-all-errors --retry-delay 5 "$hf/$1" -o "$2.part"
        mv "$2.part" "$2"
    fi
    echo "ok $2"
}

# get_large <path on the server> <file> <sha256>: continues a partial download
get_large() {
    if [ -s "$2" ] && matches "$2" "$3"; then
        echo "ok $2"
        return
    fi
    [ ! -s "$2" ] || mv "$2" "$2.part"
    for ((i = 1; i <= tries; i++)); do
        if curl -SL --no-progress-meter --fail -C - "$hf/$1" -o "$2.part"; then break; fi
        if [ -s "$2.part" ] && matches "$2.part" "$3"; then break; fi
        echo "interrupted, attempt $i of $tries: $2" >&2
        sleep "${DELAY:-5}"
    done
    if ! matches "$2.part" "$3"; then
        echo "incomplete (start again) or damaged (delete it, then start again): $2.part" >&2
        exit 1
    fi
    mv "$2.part" "$2"
    echo "ok $2"
}

for f in LICENSE.txt USE_POLICY.md config.json generation_config.json quantize_config.json \
         special_tokens_map.json tokenizer.json tokenizer_config.json; do
    get "$base/$f" "$dest/models/base/$f"
done
for f in adapter_config.json special_tokens_map.json tokenizer.json tokenizer_config.json; do
    get "$rdmm/$f" "$dest/models/adapter/$f"
done
get "$rdmm/train_dataset.json" "$dest/train_dataset.json"
get "$rdmm/dataset.json" "$dest/dataset.json"
get_large "$rdmm/adapter_model.safetensors" "$dest/models/adapter/adapter_model.safetensors" "$rdmm_sha"
get_large "$base/model.safetensors" "$dest/models/base/model.safetensors" "$base_sha"
