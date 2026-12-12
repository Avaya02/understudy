#!/usr/bin/env bash
# The whole GPU session: label, check, curate, train, export, evaluate.
# Run from the repo root after pod_setup.sh: bash scripts/pod_run.sh
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
COUNT="${COUNT:-2000}"
WORKERS="${WORKERS:-8}"

uv run understudy generate --count "$COUNT"
uv run understudy teach --workers "$WORKERS" --yes
uv run understudy check
uv run understudy curate

# Free the GPU from the teacher before training.
ollama stop qwen3.5:9b-q4_K_M || true
.venv-train/bin/python -m understudy.train.lora

# Use Ollama's own Qwen3.5 renderer so the student sees prompts exactly as in training.
GGUF="$(find runs/student -name '*.gguf' ! -name '*mmproj*' | head -n 1)"
cat > runs/student/Modelfile <<MODELFILE
FROM $PWD/$GGUF
TEMPLATE {{ .Prompt }}
RENDERER qwen3.5
PARSER qwen3.5
PARAMETER temperature 0
MODELFILE
ollama create understudy-student -f runs/student/Modelfile

for model in regex qwen-2b student qwen-9b; do
  uv run understudy eval --model "$model" --workers "$WORKERS" --yes
done
uv run understudy report

echo "Done. Copy runs/scores, runs/student/Modelfile and $GGUF to your Mac, then terminate the pod."
