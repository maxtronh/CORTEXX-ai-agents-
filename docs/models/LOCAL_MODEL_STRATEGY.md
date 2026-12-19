# TIMELORE local model strategy

## Provider policy

TIMELORE uses local Ollama inference only. No Gemini API, paid inference endpoint, or hosted model fallback is configured. The model catalogue is metadata only; model weights are downloaded into the Ollama data volume and are never committed to Git.

## Initial model set

| Role | Ollama tag | Approx. download | License | Use |
|---|---|---:|---|---|
| General | `qwen3:4b` | 2.5 GB | Apache-2.0 | Multilingual chat, planning, agent instructions |
| Coding | `qwen2.5-coder:3b` | 1.9 GB | Apache-2.0 | Code generation and debugging |
| Embeddings | `nomic-embed-text` | 0.3 GB | Apache-2.0 | Local semantic retrieval |
| OCR (optional) | `glm-ocr` | 2.7 GB | Verify upstream terms | Document and table OCR; not part of the default pull |

The Qwen and Nomic licenses are recorded from the published model cards/library entries. GLM-OCR is deliberately marked unverified in the registry; do not use it commercially until the upstream license is checked. Model license is separate from the Ollama runtime license.

## Download locally

From the repository root in PowerShell:

```powershell
./scripts/pull-local-models.ps1
```

Or pull an individual model from a local Ollama installation:

```powershell
ollama pull qwen3:4b
ollama pull qwen2.5-coder:3b
ollama pull nomic-embed-text
```

Weights persist in the Docker named volume `ollama_data`. Do not add model blobs to Git or Docker build contexts.

## Model evaluation

After Ollama is running and models are pulled:

```powershell
python apps/ai-engine/model_evaluation.py --models qwen3:4b,qwen2.5-coder:3b
```

The harness checks a small fixed set of tasks, pass rate, response size and latency, and writes `model-evaluation-report.json`. Its keyword-based checks are only a smoke benchmark; they do not establish factual accuracy, safety, or production readiness. Extend the evaluation dataset with held-out TIMELORE tasks before choosing a production default.

## Hardware and deployment boundary

The first set is intentionally small for a 16 GB RAM development laptop. Avoid running both generation models concurrently until measured memory headroom is known. The embedding model is a separate workload. OCR is optional. AMD acceleration depends on the host OS, GPU driver and Ollama build; CPU fallback is expected.

Render free web services are not a suitable place to host multi-GB model weights or run local inference: their filesystem is ephemeral and compute is constrained. Keep inference on a local Ollama host for development, or provision a separate GPU-capable inference host later. Render can host the TIMELORE web/API control plane, but it must not silently fall back to a paid model API.
