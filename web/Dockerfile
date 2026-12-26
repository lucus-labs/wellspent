FROM node:26 AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM nginx:alpine
COPY --from=build /web/dist /usr/share/nginx/html
COPY web/nginx.conf.template /etc/nginx/wellspent.conf.template
COPY web/proxy.conf /etc/nginx/wellspent-proxy.conf
COPY --chmod=755 web/docker-entrypoint.sh /usr/local/bin/wellspent-start
ENTRYPOINT ["/usr/local/bin/wellspent-start"]
CMD ["nginx", "-g", "daemon off;"]
