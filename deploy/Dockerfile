# EyeGuard server image (CPU). Build from the project folder:
#     docker compose -f deploy/docker-compose.yml up -d --build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/tmp \
    EYEGUARD_DATA=/data EYEGUARD_LLM_CONFIG=/data/llm_config.json \
    EYEGUARD_PUBLIC=1 EYEGUARD_TRUST_PROXY=1

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r backend/requirements.txt

COPY backend/ backend/
COPY frontend/ frontend/
COPY training/config.py training/preprocessing.py training/
RUN rm -rf backend/data backend/.env backend/llm_config.json backend/models/*.part* backend/models/_old \
 && useradd --system --uid 10001 --no-create-home eyeguard \
 && mkdir -p /data && chown eyeguard:eyeguard /data && chmod 700 /data

USER eyeguard
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", \
     "--limit-concurrency", "100", "--timeout-keep-alive", "15", "--no-server-header"]
