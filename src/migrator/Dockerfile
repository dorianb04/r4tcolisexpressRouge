FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gnupg unixodbc && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/ms.deb && dpkg -i /tmp/ms.deb && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 && rm -rf /var/lib/apt/lists/* /tmp/ms.deb
WORKDIR /app
COPY parcel_core/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --uid 10001 --create-home app
COPY parcel_core /app/parcel_core
COPY mobility /app/mobility
COPY operations /app/operations
COPY r4t_ai /app/r4t_ai
COPY r4t_rules /app/r4t_rules
COPY api/app/__init__.py api/app/init_store.py api/app/store.py api/app/models.py api/app/emissions.py /app/app/
RUN pip install --no-cache-dir -r /app/r4t_rules/requirements.txt requests
USER 10001
CMD ["python", "-m", "parcel_core.manage", "migrate"]
