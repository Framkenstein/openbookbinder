# Multi-stage Dockerfile for permanent cloud deployment of OpenBookBinder (openbookbinder.com)
FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.10-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation2 fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY scripts/prewarm_covers.py ./scripts/prewarm_covers.py
COPY data/catalog_1000.json ./data/catalog_1000.json
COPY data/raw_artwork/ ./data/raw_artwork/
COPY data/bespoke_art/ ./data/bespoke_art/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist
RUN python -m scripts.prewarm_covers

ENV PORT=8000
ENV MALLOC_ARENA_MAX=2
EXPOSE 8000
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
