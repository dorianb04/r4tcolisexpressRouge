FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app R4T_APP=terrain
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115.12,<1" "uvicorn>=0.34,<1" "Pillow>=11.3,<13" && useradd --uid 10001 --create-home app
COPY portal /app/portal
COPY r4t_network /app/r4t_network
COPY r4t_ai /app/r4t_ai
USER 10001
EXPOSE 8080
CMD ["uvicorn", "portal.main:factory", "--factory", "--host", "0.0.0.0", "--port", "8080"]
