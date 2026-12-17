FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /uvx /bin/

WORKDIR /app
COPY --from=sdk . /agentic-sdk
COPY . /app

RUN uv sync --no-dev --frozen

ENV PATH="/app/.venv/bin:${PATH}"
ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["sh", "-c", "python -m agentic_platform.migrate && uvicorn agentic_platform.main:app --host 0.0.0.0 --port 8000"]
