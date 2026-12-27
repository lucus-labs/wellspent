FROM node:26 AS build
WORKDIR /web
COPY src/web/package.json src/web/package-lock.json ./
RUN npm ci
COPY src/web/ ./
RUN npm run build

FROM nginx:alpine
COPY --from=build /web/dist /usr/share/nginx/html
COPY src/web/nginx.conf.template /etc/nginx/wellspent.conf.template
COPY src/web/proxy.conf /etc/nginx/wellspent-proxy.conf
COPY --chmod=755 src/web/docker-entrypoint.sh /usr/local/bin/wellspent-start
ENTRYPOINT ["/usr/local/bin/wellspent-start"]
CMD ["nginx", "-g", "daemon off;"]
