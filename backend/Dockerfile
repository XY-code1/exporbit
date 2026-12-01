# Exporbit all-in-one image: builds the prototype and serves it from FastAPI.
#
#   docker build -f backend/Dockerfile -t exporbit .
#   docker run -p 8010:8010 -e DATABASE_URL=... -e DEEPSEEK_API_KEY=... exporbit
#
# The frontend is built with VITE_API_BASE_URL=/api/v1 so it calls the API on the
# same origin (no CORS, no exposed port other than 8010).

FROM node:20-slim AS frontend
WORKDIR /src
COPY prototype/package.json prototype/package-lock.json ./
RUN npm ci
COPY prototype/ ./
ENV VITE_API_BASE_URL=/api/v1
RUN npm run build

FROM python:3.12-slim AS backend
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN groupadd --system appuser && useradd --system --gid appuser --uid 10001 appuser

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./
COPY --from=frontend /src/dist/client /app/frontend

RUN mkdir -p /app/uploads && chown -R appuser:appuser /app
USER appuser

EXPOSE 8010
CMD ["sh", "-c", "alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8010"]
