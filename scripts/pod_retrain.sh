#!/usr/bin/env bash
# Retrain the student after mining: label the new invoices, train, then sit every exam.
# Expects data/ with the invoices, the cached teacher traces and the eval sets already in it.
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
WORKERS="${WORKERS:-8}"
# The new student is named after its output folder in understudy.toml, e.g. runs/student-v3.
STUDENT="$(uv run python -c 'from understudy.config import load_config; print(load_config().training.output_dir.name)')"

if [ -z "$(find data/evals -name '*.jsonl' -print -quit 2>/dev/null)" ]; then
  echo "data/evals is missing, so eval invoices could leak into training. Upload data/ first." >&2
  exit 1
fi

# Cached answers are reused, so only invoices the teacher has never seen are paid for.
if [ -f data/invoices.jsonl ]; then
  uv run understudy teach --workers "$WORKERS" --yes
fi
if [ -f data/agent/invoices.jsonl ]; then
  uv run understudy teach --source agent --workers "$WORKERS" --yes
fi
# Real calls are only used once a person has confirmed an exam from them.
if [ -f data/calls.jsonl ] && [ -f data/evals/real/reviewed.jsonl ]; then
  uv run understudy teach --source calls --workers "$WORKERS" --yes
fi
uv run understudy check
uv run understudy curate
for model in qwen-9b qwen-2b; do
  uv run understudy eval --model "$model" --workers "$WORKERS" --yes
done
# Can the teacher itself do the invoices the student failed? Its scores say so.
uv run understudy eval --model qwen-9b --set all --workers "$WORKERS" --yes

# Free the GPU from both Ollama models before training.
ollama stop qwen3.5:9b-q4_K_M || true
ollama stop qwen3.5-2b-q8 || true
.venv-train/bin/python -m understudy.train.lora

GGUF="$(find "runs/$STUDENT" -iname '*q8_0*.gguf' ! -iname '*mmproj*' -print -quit)"
if [ -z "$GGUF" ]; then
  echo "Training finished, but no Q8_0 GGUF was found under runs/$STUDENT." >&2
  exit 1
fi
bash scripts/ollama_import.sh "understudy-$STUDENT" "$GGUF"

uv run understudy eval --model "$STUDENT" --workers "$WORKERS" --yes
uv run understudy eval --model "$STUDENT" --set all --workers "$WORKERS" --yes
uv run understudy check --model "$STUDENT"
echo "Done. Download the results, then run: understudy gate --candidate $STUDENT"
