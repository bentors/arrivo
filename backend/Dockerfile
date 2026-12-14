FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Production images skip dev dependencies; dev compose sets INSTALL_DEV=1.
ARG INSTALL_DEV=0
RUN uv sync --frozen $([ "$INSTALL_DEV" = 1 ] || echo --no-dev)
COPY . /app
RUN useradd --uid 1000 --create-home arrivo
USER arrivo
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
