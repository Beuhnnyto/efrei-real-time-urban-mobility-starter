# Build statique Vite, servi par nginx non root (port 8080) qui relaie /api vers FastAPI.
FROM node:24.11.1-alpine3.22 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js ./
COPY public ./public
COPY src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29.3-alpine
ARG VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="voltaire-dashboard" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"
# API_UPSTREAM est injecté au démarrage par le mécanisme envsubst de l'image nginx
ENV API_UPSTREAM=http://voltaire-api:8000
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
