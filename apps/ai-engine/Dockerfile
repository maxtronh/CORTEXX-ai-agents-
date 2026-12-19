FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/apps/ai-engine
WORKDIR /app
COPY requirements-persistence.txt ./requirements-persistence.txt
COPY apps/ai-engine/requirements.txt ./apps/ai-engine/requirements.txt
RUN pip install --no-cache-dir -r requirements-persistence.txt -r apps/ai-engine/requirements.txt
COPY cortexx_core ./cortexx_core
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini
COPY apps/ai-engine/main.py apps/ai-engine/workflows.py apps/ai-engine/agent_runtime.py apps/ai-engine/model_gateway.py apps/ai-engine/model_catalog.py apps/ai-engine/model_catalog_api.py apps/ai-engine/model_evaluation.py apps/ai-engine/multi_agent_workflows.py apps/ai-engine/worker.py ./apps/ai-engine/
WORKDIR /app/apps/ai-engine
# Fail the image build if the worker's runtime imports are incomplete.
RUN python -c "import worker"
EXPOSE 8001
CMD ["sh","-c","cd /app && alembic -c /app/alembic.ini upgrade head && cd /app/apps/ai-engine && uvicorn main:app --host 0.0.0.0 --port 8001"]
