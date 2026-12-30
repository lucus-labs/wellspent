FROM node:26 AS web
WORKDIR /web
COPY src/web/package.json src/web/package-lock.json ./
RUN npm ci
# Stops the build if a package that ends up in the web app has no license to include.
COPY scripts/collect_web_licenses.mjs /scripts/
RUN node /scripts/collect_web_licenses.mjs /web /licenses
COPY src/web/ ./
RUN npm run build

FROM python:3.14-slim
# gettext-base has envsubst, which start.sh uses to fill in Nginx's settings.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends nginx gettext-base \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.lock ./
# Before the code, so a code change doesn't install every package again.
RUN python -m pip install --disable-pip-version-check -r requirements.lock
COPY src/api/pyproject.toml ./
COPY src/api/app ./app
COPY src/engine/*.py ./engine/
COPY src/api/alembic.ini ./
RUN python -m pip install --disable-pip-version-check --no-deps .
COPY --from=web /web/dist ./web
COPY src/web/nginx.conf.template src/web/proxy.conf ./
COPY LICENSE THIRD_PARTY_NOTICES.md ./licenses/
COPY --from=web /licenses ./licenses/web
COPY deploy/update_database.py ./
COPY --chmod=755 deploy/start.sh ./

EXPOSE 80
# A default, not an ENTRYPOINT, so "run --rm app python -m ..." can run something else.
CMD ["/app/start.sh"]
