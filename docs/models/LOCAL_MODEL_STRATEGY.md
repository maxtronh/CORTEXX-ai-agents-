# TIMELORE local model strategy

## Provider policy

TIMELORE uses local Ollama inference only. No Gemini API, paid inference endpoint, or hosted model fallback is configured. The model catalogue is metadata only; model weights are downloaded into the Ollama data volume and are never committed to Git.

## Initial model set

| Role | Ollama tag | Approx. download | License | Use |
|---|---|---:|---|---|
| General | `qwen3:4b` | 2.5 GB | Apache-2.0 | Multilingual chat, planning, agent instructions |
| Coding / tool use | `granite4:micro` | 2.1 GB | Apache-2.0 | Code-related tasks, fill-in-middle, instruction following and tool calling |
| Embeddings | `nomic-embed-text` | 0.3 GB | Apache-2.0 | Local semantic retrieval |
| OCR (optional) | `glm-ocr` | 2.7 GB | MIT | Image and document OCR; the full layout pipeline also uses PP-DocLayoutV3 under Apache-2.0 |

License metadata was checked against the official Hugging Face model cards/repository files. In particular, the official Qwen2.5-Coder-3B-Instruct repository contains the Qwen Research License Agreement, which limits use to non-commercial purposes unless a separate commercial license is obtained. It is therefore **not** in the default TIMELORE catalogue. Do not substitute it into a commercial distribution without obtaining the applicable license.

The coding model in this first pool is Granite 4.0 Micro, a compact general instruction model whose published capabilities include code-related tasks and fill-in-middle completion. It is not being represented as a dedicated specialist coder. The evaluation suite must establish whether it is good enough for TIMELORE's coding tasks before it becomes the default.

## Download locally

From the repository root in PowerShell:

```powershell
./scripts/pull-local-models.ps1
```

To include the optional OCR model:

```powershell
./scripts/pull-local-models.ps1 -IncludeOcr
```

Or pull individual models from a local Ollama installation:

```powershell
ollama pull qwen3:4b
ollama pull granite4:micro
ollama pull nomic-embed-text
ollama pull glm-ocr
```

Weights persist in the Docker named volume `ollama_data`. Do not add model blobs to Git or Docker build contexts.

## Model evaluation

After Ollama is running and models are pulled:

```powershell
python apps/ai-engine/model_evaluation.py --models qwen3:4b,granite4:micro
```

The report includes per-task smoke checks, latency and response size. The keyword-based starter benchmark is not a validated accuracy, safety or coding benchmark. Extend it with held-out TIMELORE tasks, syntax/unit-test checks, structured-output validation and human-reviewed samples before selecting production defaults.

## Hardware and deployment boundary

The first set is intentionally small for a 16 GB RAM development laptop. Avoid running both generation models concurrently until measured memory headroom is known. The embedding model is a separate workload. OCR is optional. AMD acceleration depends on the host OS, GPU driver and Ollama build; CPU fallback is expected.

Render free web services are not a suitable place to host multi-GB model weights or run local inference: their filesystem is ephemeral and compute is constrained. Keep inference on a local Ollama host for development, or provision a separate GPU-capable inference host later. Render can host the TIMELORE web/API control plane, but it must not silently fall back to a paid model API.
