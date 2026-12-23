# VEP: API + arayüz tek kapsayıcıda. Projeler /data altında (kalıcı birim).
# Derleme: docker build -t vep .     Çalıştırma: deploy/docker-compose.yml

FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    VEP_WORKSPACE=/data VEP_UI_DIR=/app/ui/dist
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install --no-cache-dir ".[api]" && useradd --system --uid 10001 vep && mkdir -p /data && chown vep /data
COPY --from=ui /ui/dist ./ui/dist
USER vep
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "vep_api.asgi:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
