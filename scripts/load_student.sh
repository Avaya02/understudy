#!/usr/bin/env bash
# Load the published student into Ollama, once. docker-compose.yml runs this on every deploy.
# On your own machine: bash scripts/load_student.sh
set -euo pipefail
NAME="understudy-student-v3"
SOURCE="hf.co/Avaya03/understudy-gst-invoice-2b:understudy-gst-invoice-2b-v3-q8_0.gguf"

until ollama list > /dev/null 2>&1; do sleep 2; done
if ollama show "$NAME" > /dev/null 2>&1; then
  echo "$NAME is already loaded."
  exit 0
fi
ollama pull "$SOURCE"
# Ollama's own Qwen3.5 renderer, so prompts look exactly as they did in training.
cat > /tmp/Modelfile <<MODELFILE
FROM $SOURCE
TEMPLATE {{ .Prompt }}
RENDERER qwen3.5
PARSER qwen3.5
PARAMETER temperature 0
PARAMETER stop <|im_end|>
MODELFILE
ollama create "$NAME" -f /tmp/Modelfile
echo "$NAME is ready."
