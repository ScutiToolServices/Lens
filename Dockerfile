# syntax=docker/dockerfile:1
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" SERVICE_DATA_DIR=/data SERVICE_HOST=0.0.0.0 SERVICE_PORT=29403
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock ./
ARG BUILTIN=1
RUN set -e; \
  EXTRA_ARGS="--extra service"; \
  [ "$BUILTIN" = "1" ] && EXTRA_ARGS="$EXTRA_ARGS --extra builtin"; \
  uv sync --frozen --no-dev --no-cache --no-install-project $EXTRA_ARGS
COPY src ./src
RUN set -e; \
  EXTRA_ARGS="--extra service"; \
  [ "$BUILTIN" = "1" ] && EXTRA_ARGS="$EXTRA_ARGS --extra builtin"; \
  uv sync --frozen --no-dev --no-cache --no-editable $EXTRA_ARGS

EXPOSE 29403
CMD ["python", "-m", "scuti_lens.service"]
