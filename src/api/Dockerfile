FROM node:24-bookworm-slim AS fabric-sdk
WORKDIR /fabric
COPY api/fabric-client/package.json api/fabric-client/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8080

WORKDIR /app
COPY r4t_ai/requirements.txt r4t_ai/requirements.txt
COPY api/requirements.txt api/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg unixodbc libstdc++6 libatomic1 \
    && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /app/ms.deb \
    && dpkg -i /app/ms.deb \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && rm /app/ms.deb \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir -r api/requirements.txt \
    && groupadd --system --gid 10001 r4t \
    && useradd --system --uid 10001 --gid r4t --no-create-home r4t
COPY parcel_core/ parcel_core/
COPY r4t_ai/ r4t_ai/
COPY api/ api/
COPY --from=fabric-sdk /usr/local/bin/node /usr/local/bin/node
COPY --from=fabric-sdk /fabric/node_modules/ api/fabric-client/node_modules/
USER 10001:10001
EXPOSE 8080
CMD ["sh", "-c", "exec python -m uvicorn api.main:app --host 0.0.0.0 --port \"${PORT}\" --no-access-log --no-server-header"]
