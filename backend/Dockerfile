# The API only. Settings come from the environment, and the dataset is loaded from a checkout.
FROM ghcr.io/astral-sh/uv:0.14.0-python3.12-trixie-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Before the code, so that changing code doesn't install everything again.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.12-slim-trixie
WORKDIR /app
RUN useradd --system --no-create-home twiggy
COPY --from=build /app/.venv .venv
COPY pyproject.toml alembic.ini ./
COPY migrations migrations
COPY app app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Last, because it changes with every build.
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=$GIT_COMMIT
USER twiggy
EXPOSE 8000
# Hosts such as Cloud Run and Render choose the port through PORT.
CMD ["sh", "-c", "exec uvicorn app.main:api --host 0.0.0.0 --port ${PORT:-8000}"]
