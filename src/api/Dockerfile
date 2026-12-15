FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8080

WORKDIR /app
COPY r4t_ai/requirements.txt r4t_ai/requirements.txt
COPY api/requirements.txt api/requirements.txt
RUN python -m pip install --no-cache-dir -r api/requirements.txt \
    && groupadd --system --gid 10001 r4t \
    && useradd --system --uid 10001 --gid r4t --no-create-home r4t
COPY r4t_ai/ r4t_ai/
COPY api/ api/
USER 10001:10001
EXPOSE 8080
CMD ["sh", "-c", "exec python -m uvicorn api.main:app --host 0.0.0.0 --port \"${PORT}\" --no-access-log --no-server-header"]
