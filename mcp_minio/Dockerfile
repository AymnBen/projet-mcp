FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV UV_LINK_MODE=copy
ENV PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./

RUN uv sync --locked --no-dev --no-install-project

COPY mcp_minio/ mcp_minio/

RUN useradd --create-home mcpuser \
    && mkdir -p /app/logs \
    && chown -R mcpuser:mcpuser /app/logs

USER mcpuser

EXPOSE 8000

CMD ["python", "-m", "mcp_minio.server"]