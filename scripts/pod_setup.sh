#!/usr/bin/env bash
# One-command setup on a RunPod RTX 4090 pod. Run from the repo root: bash scripts/pod_setup.sh
set -euo pipefail

# Safety net: the pod stops itself after AUTO_STOP_HOURS, even if nobody is watching.
# Stopping wipes a pod that has no volume, so copy the results to your Mac before then.
AUTO_STOP_HOURS="${AUTO_STOP_HOURS:-4}"
if [ -z "${RUNPOD_POD_ID:-}" ]; then
  echo "RUNPOD_POD_ID is not set, so there is no auto-stop. Set a phone timer instead."
elif [ ! -f /tmp/autostop.pid ]; then
  nohup bash -c "sleep $((AUTO_STOP_HOURS * 3600)); runpodctl pod stop $RUNPOD_POD_ID || runpodctl stop pod $RUNPOD_POD_ID" > /tmp/autostop.log 2>&1 &
  echo $! > /tmp/autostop.pid
  echo "The pod stops itself in $AUTO_STOP_HOURS hours. To cancel: kill \$(cat /tmp/autostop.pid)"
fi

# Ollama's installer needs zstd to unpack and lshw to find the GPU.
if ! command -v zstd > /dev/null || ! command -v lshw > /dev/null; then
  apt-get update -qq && apt-get install -y -qq zstd lshw > /dev/null
fi

if ! command -v uv > /dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"

if ! command -v ollama > /dev/null; then
  curl -fsSL https://ollama.com/install.sh | sh
fi

# Eight parallel requests let the teacher label several invoices at once.
if ! curl -s http://localhost:11434 > /dev/null; then
  OLLAMA_NUM_PARALLEL=8 OLLAMA_CONTEXT_LENGTH=4096 nohup ollama serve > /tmp/ollama.log 2>&1 &
  sleep 5
fi
ollama pull qwen3.5:9b-q4_K_M

# The base student in Q8_0, the same format the trained student is exported in, so only training differs.
if ! ollama show qwen3.5-2b-q8 > /dev/null 2>&1; then
  curl -fL -o /tmp/Qwen3.5-2B-Q8_0.gguf \
    https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q8_0.gguf
  bash scripts/ollama_import.sh qwen3.5-2b-q8 /tmp/Qwen3.5-2B-Q8_0.gguf
  rm /tmp/Qwen3.5-2B-Q8_0.gguf
fi

# Fail fast if Ollama runs on the CPU: the teacher run would then take many hours.
curl -s http://localhost:11434/api/generate \
  -d '{"model": "qwen3.5-2b-q8", "prompt": "hi", "stream": false, "options": {"num_predict": 1}}' \
  > /dev/null
if ! ollama ps | grep -q "100% GPU"; then
  ollama ps
  echo "Ollama is not running on the GPU. Check /tmp/ollama.log before going on." >&2
  exit 1
fi

# The kit itself, in the normal environment.
uv sync

# Training libraries live in their own environment, so uv sync never removes them.
if [ ! -d .venv-train ]; then
  uv venv .venv-train --python 3.12
fi
VIRTUAL_ENV=.venv-train uv pip install unsloth -e .

echo "Pod ready. Next: nohup bash scripts/pod_run.sh > run.log 2>&1 & tail -f run.log"
