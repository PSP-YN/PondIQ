FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PONDIQ_ENV=production \
    PONDIQ_DB_PATH=/data/pondiq.db \
    PORT=8080

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --no-compile -r requirements.txt \
    && groupadd --system --gid 10001 pondiq \
    && useradd --system --uid 10001 --gid pondiq --home-dir /nonexistent --shell /usr/sbin/nologin pondiq \
    && mkdir -p /data /tmp \
    && chown -R pondiq:pondiq /data

COPY --chown=pondiq:pondiq backend ./backend
COPY --chown=pondiq:pondiq docs ./docs

USER 10001:10001
EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import os,urllib.request; p=os.environ.get('PORT','8080'); urllib.request.urlopen(f'http://127.0.0.1:{p}/api/health/ready', timeout=2).read()" || exit 1

CMD ["sh", "-c", "exec uvicorn backend.asgi:app --host 0.0.0.0 --port \${PORT:-8080} --workers 1 --no-proxy-headers --limit-concurrency 128 --timeout-keep-alive 5 --timeout-graceful-shutdown 30"]
