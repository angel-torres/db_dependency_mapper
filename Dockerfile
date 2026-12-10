# Stage 1: Build dependencies
FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# Stage 2: Rootless runtime
FROM python:3.12-slim

# Create unprivileged user and group
RUN groupadd --gid 10001 appgroup && \
    useradd --uid 10001 --gid 10001 --shell /usr/sbin/nologin --create-home appuser

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY --chown=appuser:appgroup main.py sql_parser.py graph_engine.py ./
COPY --chown=appuser:appgroup static ./static
COPY --chown=appuser:appgroup sample_sql ./sample_sql

# Create writable directory for SQLite persistence
RUN mkdir -p /data && chown -R appuser:appgroup /data

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/lineage_metadata.db

USER appuser

EXPOSE 8777

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8777/api/graph')" || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8777"]