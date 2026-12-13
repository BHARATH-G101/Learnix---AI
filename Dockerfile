# Multi-stage build: compile the React PWA, then serve it from the FastAPI app (single container).

FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
# Optional neural embeddings (adds ~1 GB): docker build --build-arg WITH_ML=1 .
ARG WITH_ML=0
COPY backend/requirements-ml.txt ./
RUN if [ "$WITH_ML" = "1" ]; then pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-ml.txt; fi
COPY backend/ ./
COPY samples/ /app/samples/
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN useradd --create-home --uid 1000 app && mkdir -p /app/backend/data && chown -R app:app /app
USER app
# PORT is set by hosts such as Render/Railway/Fly (default 8000). FORWARDED_ALLOW_IPS lists the proxies whose
# X-Forwarded-For header is trusted for the visitor's IP (rate limiting, audit log); hosting platforms put
# their own proxy in front, so "*" is right there. Keep the default when the container is reachable directly.
ENV PORT=8000 FORWARDED_ALLOW_IPS=127.0.0.1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '8000'))"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT}\" --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\" --workers 1"]
