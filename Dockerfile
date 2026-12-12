FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends libgomp1 && \
    rm -rf /var/lib/apt/lists/* && \
    addgroup --system orenai && adduser --system --ingroup orenai orenai

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/backend/requirements.txt "psycopg2-binary>=2.9.9"

COPY backend /app/backend
COPY agents /app/agents
COPY mapda /app/mapda
COPY xai /app/xai
COPY experiments/models /app/experiments/models
COPY docs/API_CONTRACT.md /app/docs/API_CONTRACT.md
COPY alembic.ini /app/alembic.ini
COPY alembic /app/alembic

RUN chown -R orenai:orenai /app
USER orenai

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import json, sys, urllib.request; data = json.loads(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()); sys.exit(0 if data.get('db_ok') is True else 1)" || exit 1

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
