# 1. Build the screens
FROM node:26-alpine AS screens
WORKDIR /screens
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. The app
FROM python:3.14-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH="/fursa/backend/.venv/bin:$PATH"
WORKDIR /fursa/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
COPY data /fursa/data
COPY tenders-to-upload /fursa/tenders-to-upload
COPY --from=screens /screens/dist /fursa/frontend/dist
RUN useradd --create-home fursa && mkdir /fursa/state && chown fursa /fursa/state
USER fursa
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# 3. The same app with the test tools
FROM app AS test
USER root
RUN uv sync --frozen --no-install-project
COPY backend/tests ./tests
USER fursa
CMD ["pytest", "-q", "-p", "no:cacheprovider"]
