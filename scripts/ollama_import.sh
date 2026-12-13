#!/usr/bin/env bash
# Import a Qwen3.5 GGUF into Ollama, using Ollama's own Qwen3.5 renderer so prompts match training.
# Usage: bash scripts/ollama_import.sh <ollama-name> <path/to/model.gguf>
set -euo pipefail
NAME="$1"
GGUF="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
MODELFILE="$(mktemp)"
cat > "$MODELFILE" <<MODELFILE
FROM $GGUF
TEMPLATE {{ .Prompt }}
RENDERER qwen3.5
PARSER qwen3.5
PARAMETER temperature 0
MODELFILE
ollama create "$NAME" -f "$MODELFILE"
rm "$MODELFILE"
