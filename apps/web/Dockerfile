# Multi-stage Dockerfile for Portline Web (Alpine Nginx Non-root with Healthcheck)

FROM alpine:3.20 AS builder
WORKDIR /src
COPY apps/web/ .

FROM nginx:1.27-alpine

# Use unprivileged port 8080 and security headers
RUN touch /var/run/nginx.pid && \
    chown -R nginx:nginx /var/run/nginx.pid /var/cache/nginx /etc/nginx/conf.d

COPY apps/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY apps/web/index.html /usr/share/nginx/html/index.html
COPY apps/web/manifest.webmanifest /usr/share/nginx/html/manifest.webmanifest
COPY apps/web/assets /usr/share/nginx/html/assets
COPY apps/web/data-adapter.js /usr/share/nginx/html/data-adapter.js
COPY apps/web/voice-core.js /usr/share/nginx/html/voice-core.js
COPY apps/web/config.docker.js /usr/share/nginx/html/config.js

RUN chown -R nginx:nginx /usr/share/nginx/html

USER nginx

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
