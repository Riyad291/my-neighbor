# Neighbor web app, for Render or any Docker host. The host's PORT is used (7860 if unset).
FROM python:3.12-slim

RUN useradd -m -u 1000 user
WORKDIR /app

COPY requirements-tested.txt .
RUN pip install --no-cache-dir -r requirements-tested.txt

COPY --chown=user . .
USER user

ENV PYTHONUNBUFFERED=1
EXPOSE 7860
CMD uvicorn src.web:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips "*"
