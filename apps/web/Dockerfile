FROM nginx:1.27-alpine

COPY apps/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY apps/web/index.html /usr/share/nginx/html/index.html
COPY apps/web/data-adapter.js /usr/share/nginx/html/data-adapter.js
COPY apps/web/config.docker.js /usr/share/nginx/html/config.js

EXPOSE 80
