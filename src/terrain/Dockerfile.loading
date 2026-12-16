FROM node:22-bookworm-slim AS build
WORKDIR /build
COPY terrain/package*.json ./
RUN npm ci --ignore-scripts
COPY terrain/index.html terrain/tsconfig.json terrain/vite.config.ts ./
COPY terrain/src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY --from=build /build/dist /usr/share/nginx/html
COPY terrain/nginx.conf.template /etc/nginx/templates/default.conf.template
ENV NGINX_ENVSUBST_FILTER=R4T_API_URL
USER 101
EXPOSE 8080
