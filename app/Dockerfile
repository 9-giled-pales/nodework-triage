FROM python:3.12-slim
WORKDIR /code
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Cloud Run injects $PORT (8080) and probes that port; local compose sets
# PORT=8000 explicitly. Hardcoding 8000 here made Cloud Run revisions
# fail their startup probe.
CMD exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}
