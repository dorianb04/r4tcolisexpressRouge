FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gnupg unixodbc && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/ms.deb && dpkg -i /tmp/ms.deb && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 && rm -rf /var/lib/apt/lists/* /tmp/ms.deb
WORKDIR /app
COPY parcel_core/requirements.txt /tmp/requirements.txt
COPY r4t_rules/requirements.txt /tmp/rules-requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/rules-requirements.txt && useradd --uid 10001 --create-home app
COPY parcel_core /app/parcel_core
COPY operations /app/operations
COPY r4t_ai /app/r4t_ai
COPY r4t_rules /app/r4t_rules
USER 10001
EXPOSE 8080
CMD ["uvicorn", "operations.main:factory", "--factory", "--host", "0.0.0.0", "--port", "8080"]
