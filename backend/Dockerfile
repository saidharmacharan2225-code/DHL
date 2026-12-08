FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home --uid 10001 sentinel && mkdir -p /data/models && chown -R sentinel /data
USER sentinel
ENV SENTINEL_MODEL_DIR=/data/models SENTINEL_DATABASE_URL=sqlite:////data/sentinel.db
EXPOSE 8100
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8100/api/health').status==200 else 1)"
# One worker: the simulation engine and event bus live in-process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100", "--proxy-headers"]
