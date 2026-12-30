FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEMO_MODE=true \
    PORT=7860

COPY apps/api/requirements.txt ./apps/api/requirements.txt
RUN pip install --no-cache-dir -r apps/api/requirements.txt

COPY apps ./apps
COPY services ./services
COPY scripts ./scripts
COPY datasets ./datasets
COPY pyproject.toml ./

RUN mkdir -p /app/apps/api/data/uploads && python -m apps.api.app.seed

EXPOSE 7860
CMD ["sh", "-c", "uvicorn apps.api.app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
