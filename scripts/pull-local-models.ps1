$ErrorActionPreference = "Stop"

# Start the optional local Ollama service. Model weights stay in the ollama_data volume.
docker compose --profile models up -d ollama

$models = @(
  "qwen3:4b",
  "qwen2.5-coder:3b",
  "nomic-embed-text"
)

foreach ($model in $models) {
  Write-Host "Pulling $model into the local Ollama volume..."
  docker compose exec ollama ollama pull $model
  if ($LASTEXITCODE -ne 0) {
    throw "Ollama failed to pull $model"
  }
}

Write-Host "Base local model set is ready. GLM-OCR is intentionally excluded until its upstream license is verified."
docker compose exec ollama ollama list
