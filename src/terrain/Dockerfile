FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app R4T_APP=terrain
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115.12,<1" "uvicorn>=0.34,<1" && useradd --uid 10001 --create-home app
COPY portal /app/portal
USER 10001
EXPOSE 8080
CMD ["uvicorn", "portal.main:factory", "--factory", "--host", "0.0.0.0", "--port", "8080"]
