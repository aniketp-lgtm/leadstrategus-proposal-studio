FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PDF_ENGINE=libreoffice

RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer fonts-dejavu-core fonts-liberation fonts-noto-core fontconfig \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY production_foundation/requirements.txt /tmp/requirements-all.txt
RUN sed '/^[[:space:]]*aspose-words/d' /tmp/requirements-all.txt > /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements-all.txt /tmp/requirements.txt

COPY production_foundation/*.py ./production_foundation/
COPY production_foundation/assets/leadstrategus-logo.jpg ./production_foundation/assets/leadstrategus-logo.jpg
COPY production_frontend/ ./production_frontend/

RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin appuser
USER appuser

CMD ["sh", "-c", "exec uvicorn main:app --app-dir production_foundation --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-access-log"]
