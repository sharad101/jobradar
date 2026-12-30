# Build the page, then copy only the result into the Python image.
FROM node:26-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
RUN uv sync --locked --no-dev
COPY config.toml ./
# Show log lines straight away.
ENV PYTHONUNBUFFERED=1
COPY --from=web /web/dist web/dist
# /data is a disk that outlives the container: the database and about-me.toml.
CMD ["/app/.venv/bin/jobradar", "--db", "/data/jobradar.db", "--about-me", "/data/about-me.toml", \
     "serve", "--host", "0.0.0.0", "--port", "8080", "--fetch-hours", "24"]
