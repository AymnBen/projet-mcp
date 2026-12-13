FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV UV_LINK_MODE=copy
ENV PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./

RUN uv sync --locked --no-dev --no-install-project

COPY mcp_kubernetes/k8s_client.py mcp_kubernetes/
COPY mcp_kubernetes/server.py mcp_kubernetes/
COPY mcp_kubernetes/audit.py mcp_kubernetes/
COPY mcp_kubernetes/rate_limit.py mcp_kubernetes/

RUN useradd --create-home mcpuser \
    && mkdir -p /app/logs \
    && chown -R mcpuser:mcpuser /app/logs

USER mcpuser

CMD ["python", "-m", "mcp_kubernetes.server"]