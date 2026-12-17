# CORTEXX AI Workforce

A modular, privacy-conscious data operations workspace with a real file-to-insight workflow. The first release focuses on CSV/XLSX ingestion, profiling, deterministic cleaning, SQLite storage, analytics, and downloadable deliverables. The 20-agent registry distinguishes implemented capabilities from planned agents; it does not imply every specialist is production-ready.

## MVP capabilities
- Upload CSV/XLSX, inspect schema and quality metrics
- Preview deterministic cleaning suggestions and export cleaned CSV
- Load tabular data into a session SQLite database
- Generate descriptive analytics and a downloadable ZIP bundle
- FastAPI API and browser dashboard

## Run locally
Python 3.11+

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000.

## Deployment notes
Render free instances have ephemeral storage and may sleep. Uploaded data and generated artifacts are temporary and are not durable across restarts. No paid API or hosted database is required.

## Security
Uploaded content is treated as data, not executable code. SQL files/macros/scripts are not executed. External database connectivity and arbitrary SQL execution are intentionally not part of this MVP.

## Status
MVP implementation in progress. See `/api/agents` for capability status.