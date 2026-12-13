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
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--workers", "1"]
