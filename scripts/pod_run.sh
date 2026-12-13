#!/usr/bin/env bash
# The whole GPU session: label, check, curate, score the baselines, train, export, score the student.
# Run from the repo root after pod_setup.sh: nohup bash scripts/pod_run.sh > run.log 2>&1 &
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
COUNT="${COUNT:-2000}"
WORKERS="${WORKERS:-8}"

uv run understudy generate --count "$COUNT"
uv run understudy teach --workers "$WORKERS" --yes
uv run understudy check
uv run understudy curate

# Score everything that does not need the student first, so a training failure still leaves a report.
for model in qwen-9b regex qwen-2b; do
  uv run understudy eval --model "$model" --workers "$WORKERS" --yes
done
uv run understudy report

# Free the GPU from both Ollama models before training.
ollama stop qwen3.5:9b-q4_K_M || true
ollama stop qwen3.5:2b-q4_K_M || true
.venv-train/bin/python -m understudy.train.lora

GGUF="$(find runs/student -iname '*q8_0*.gguf' ! -iname '*mmproj*' -print -quit)"
if [ -z "$GGUF" ]; then
  GGUF="$(find runs/student -iname '*.gguf' ! -iname '*mmproj*' -print -quit)"
fi
if [ -z "$GGUF" ]; then
  echo "Training finished, but no GGUF file was found under runs/student." >&2
  exit 1
fi

# Use Ollama's own Qwen3.5 renderer so the student sees prompts exactly as in training.
cat > runs/student/Modelfile <<MODELFILE
FROM $PWD/$GGUF
TEMPLATE {{ .Prompt }}
RENDERER qwen3.5
PARSER qwen3.5
PARAMETER temperature 0
MODELFILE
ollama create understudy-student -f runs/student/Modelfile

# One tiny request first, so an export problem shows up before a long eval.
if ! curl -sf http://localhost:11434/v1/chat/completions \
  -d '{"model": "understudy-student", "messages": [{"role": "user", "content": "Say OK"}],
       "max_tokens": 5, "reasoning_effort": "none"}' > /dev/null; then
  echo "Ollama could not run the trained model at $GGUF. Baseline scores are saved." >&2
  exit 1
fi

uv run understudy eval --model student --workers "$WORKERS" --yes
uv run understudy report

# Everything the Mac needs for the demo, except the large model file.
tar -czf results.tar.gz --exclude='runs/student/checkpoints' --exclude='runs/student/gguf*' \
  --exclude='*.gguf' data runs
echo "Done. Download results.tar.gz and $GGUF to your Mac, then terminate the pod."
