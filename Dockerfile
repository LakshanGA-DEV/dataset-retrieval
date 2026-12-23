FROM node:24-slim AS interface
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
RUN pip install --no-cache-dir uv==0.11.32
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --extra postgres --no-install-project
COPY backend/ ./
RUN uv sync --frozen --no-dev --extra postgres --no-editable
COPY --from=interface /build/dist /app/static
RUN useradd --uid 10001 --no-create-home datafindr && install -d -o datafindr /data
USER datafindr
ENV PATH=/app/.venv/bin:$PATH \
    DATAFINDR_ENVIRONMENT=production \
    DATAFINDR_DATABASE_URL=sqlite:////data/datafindr.db \
    DATAFINDR_STATIC_DIR=/app/static
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/ready', timeout=4)"]
CMD ["python", "-m", "datafindr", "--host", "0.0.0.0"]
