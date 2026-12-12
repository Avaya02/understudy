#!/usr/bin/env bash
# One-command setup on a RunPod RTX 4090 pod. Run from the repo root: bash scripts/pod_setup.sh
set -euo pipefail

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
ollama pull qwen3.5:2b-q4_K_M

# The kit itself, in the normal environment.
uv sync

# Training libraries live in their own environment, so uv sync never removes them.
if [ ! -d .venv-train ]; then
  uv venv .venv-train --python 3.12
fi
VIRTUAL_ENV=.venv-train uv pip install unsloth -e .

echo "Pod ready. Next: bash scripts/pod_run.sh"
