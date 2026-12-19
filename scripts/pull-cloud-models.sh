#!/usr/bin/env sh
set -eu

# Run inside the Ollama container after its server is available.
# Model weights are stored in the Ollama data directory/attached volume.
models="qwen3:4b granite4:micro nomic-embed-text"

if [ "${INCLUDE_OCR:-0}" = "1" ]; then
  models="$models glm-ocr"
fi

for model in $models; do
  echo "Pulling $model into the persistent Ollama model volume..."
  ollama pull "$model"
done

echo "Installed models:"
ollama list
