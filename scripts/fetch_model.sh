#!/bin/sh
# Build-time download of the embedding model into models/ (gitignored, bundled into the
# Vercel function). Plain sh + curl only: Vercel's build image has no uv or project venv.
# Files are fetched at a pinned revision into a flat directory and loaded via fastembed's
# `specific_model_path`, which skips the HF cache layout and any network lookup.
set -eu

REPO="Qdrant/bge-small-en-v1.5-onnx-Q"
REVISION="aa8f8b060edb00e03bfdd08813a2949946c8ba55"
FILES="config.json model_optimized.onnx special_tokens_map.json tokenizer.json tokenizer_config.json"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/models/bge-small-en-v1.5"

all_present() {
    for f in $FILES; do
        [ -s "$DEST/$f" ] || return 1
    done
}

if all_present; then
    echo "Model already present in $DEST"
    exit 0
fi

mkdir -p "$DEST"
for f in $FILES; do
    echo "Fetching $f"
    curl --fail --silent --show-error --location --retry 3 \
        --output "$DEST/$f.part" \
        "https://huggingface.co/$REPO/resolve/$REVISION/$f"
    mv "$DEST/$f.part" "$DEST/$f"
done
echo "Model ready in $DEST"
