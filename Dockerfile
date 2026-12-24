# ---- Backend image: FastAPI + RAG pipeline ----
FROM python:3.12-slim

# uv (the same package manager you use locally), copied from its official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# System libraries that docling / OpenCV need at runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1 \
    UV_LINK_MODE=copy \
    HF_HOME=/app/.cache/huggingface \
    PATH="/app/.venv/bin:$PATH"

# 1) Install dependencies only. This layer is cached until pyproject.toml / uv.lock change,
#    so editing your code doesn't re-download torch, docling, etc.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project

# 2) Copy the code and install the project itself (fast).
COPY src ./src
RUN uv sync --locked --no-dev

EXPOSE 3000
# --proxy-headers: take the visitor's IP from nginx's X-Forwarded-For (needed for per-IP rate limits)
CMD ["uvicorn", "business_rag.backend.server:app", "--host", "0.0.0.0", "--port", "3000", "--proxy-headers", "--forwarded-allow-ips", "*"]
