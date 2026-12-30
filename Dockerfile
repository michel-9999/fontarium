# Build the Vue client from the same commit as the API.
FROM node:24-trixie-slim AS client
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/public/ ./public/
COPY frontend/src/ ./src/
COPY frontend/tests/ ./tests/
RUN npm run build

# requirements.txt pins the CPython 3.12 Linux x86-64 wheels and their hashes.
FROM python:3.12-slim-trixie AS dependencies
WORKDIR /build
COPY requirements.txt ./
RUN python -m venv /opt/fontarium \
    && /opt/fontarium/bin/pip install --disable-pip-version-check --no-cache-dir \
        --only-binary=:all: --require-hashes -r requirements.txt \
    && /opt/fontarium/bin/pip check

FROM python:3.12-slim-trixie AS runtime
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        git ca-certificates libseccomp2 tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 99 -g 100 -m 0770 /config /library /inbox
COPY --from=dependencies /opt/fontarium /opt/fontarium
ENV PATH="/opt/fontarium/bin:${PATH}" HOME=/config PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    FONTARIUM_CONFIG_DIR=/config FONTARIUM_LIBRARY_DIR=/library FONTARIUM_INBOX_DIR=/inbox TZ=Europe/Brussels
WORKDIR /app
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY --from=client /build/dist/ ./frontend/dist/
COPY LICENSE THIRD_PARTY.md ./
RUN chmod -R a+rX /app
USER 99:100
EXPOSE 8080
LABEL org.opencontainers.image.title="Fontarium" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/michel-9999/fontarium" \
      org.opencontainers.image.version="1.1.0"
HEALTHCHECK --interval=30s --timeout=6s --start-period=45s --retries=3 CMD ["python","-c","from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/readyz', timeout=4).close()"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-proxy-headers", "--no-access-log"]
