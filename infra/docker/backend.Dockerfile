# Image de l'API backend (FastAPI + CLI `groundtruth`), voir docs/ARCHITECTURE.md §6.
# Construite depuis la racine du dépôt (context: ..) pour accéder à backend/.
FROM python:3.12-slim
ARG GT_SOURCE_REVISION=unknown
LABEL org.opencontainers.image.revision=$GT_SOURCE_REVISION

RUN pip install --no-cache-dir uv==0.13.12

WORKDIR /app

# Couche de dépendances (cache tant que pyproject/uv.lock ne changent pas).
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ .
RUN uv sync --frozen --no-dev

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "groundtruth.api:app", "--host", "0.0.0.0", "--port", "8000"]
