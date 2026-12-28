# Install the locked dependencies; uv itself stays out of the final image.
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python:3.12-slim
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
WORKDIR /srv
RUN useradd --no-create-home app
COPY --from=build /srv/.venv .venv
COPY app app
USER app
EXPOSE 8000
# Hosting platforms choose the port with PORT.
CMD ["sh", "-c", "exec fastapi run app/main.py --port ${PORT:-8000}"]
