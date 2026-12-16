# API + repair worker image: Python service, the Rust runner, and Chromium for render=browser sites.
FROM rust:1-slim AS runner
WORKDIR /src
COPY runner/Cargo.toml runner/Cargo.lock ./
COPY runner/src ./src
RUN cargo build --release

FROM mcr.microsoft.com/playwright/python:v1.66.0-noble
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY corpus ./corpus
COPY evals/results ./evals/results
RUN uv sync --frozen --no-dev
COPY --from=runner /src/target/release/template-runner /usr/local/bin/template-runner
ENV PATH="/app/.venv/bin:$PATH" RUNNER_BIN=/usr/local/bin/template-runner DATA_DIR=/data
RUN mkdir -p /data && chown pwuser /data
USER pwuser
EXPOSE 8000
CMD ["uvicorn", "template_scraper.api:app", "--host", "0.0.0.0", "--port", "8000"]
