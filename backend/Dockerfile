FROM ghcr.io/astral-sh/uv:0.7.13 AS uv

FROM python:3.12-slim

COPY --from=uv /uv /uvx /bin/

WORKDIR /app/backend

COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/src ./src

RUN uv sync --frozen --no-dev

COPY data /app/data

EXPOSE 8000

CMD ["sh", "-c", "uv run --no-sync fairtoy pipeline && uv run --no-sync uvicorn fairtoy.api.app:create_app --factory --host 0.0.0.0 --port 8000"]