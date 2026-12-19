param(
  [switch]$IncludeOcr
)

$ErrorActionPreference = "Stop"

# Start the optional local Ollama service. Model weights stay in the ollama_data volume.
docker compose --profile models up -d ollama

$models = @(
  "qwen3:4b",
  "granite4:micro",
  "nomic-embed-text"
)

if ($IncludeOcr) {
  $models += "glm-ocr"
}

foreach ($model in $models) {
  Write-Host "Pulling $model into the local Ollama volume..."
  docker compose exec ollama ollama pull $model
  if ($LASTEXITCODE -ne 0) {
    throw "Ollama failed to pull $model"
  }
}

Write-Host "Local model set is ready."
docker compose exec ollama ollama list
