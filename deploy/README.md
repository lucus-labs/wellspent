# Deployment

Compose runs the Vue frontend and FastAPI BFF in separate `web` and `api`
containers, alongside PostgreSQL and the one-off migration job. The web
container serves static files and forwards API requests to the API container.
An external reverse proxy is optional; no specific proxy is required.

## Start the stack

For local use:

```sh
docker compose -f deploy/docker-compose.yml up --build
```

Open `http://localhost:8000/`. To configure a public URL and proxy, copy
`.env.example` in the repository root to `.env`, edit it, and start with:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml up --build
```

## Environment and secret configuration

Deployment settings can come from Compose environment variables or from a
secret file using a matching `_FILE` variable. The API supports
`PUBLIC_BASE_URL_FILE` and `DATABASE_URL_FILE`; PostgreSQL supports
`POSTGRES_PASSWORD_FILE`, and the migration job supports `PGPASSWORD_FILE`.
For example:

```sh
DATABASE_URL_FILE=/absolute/path/to/database-url.secret
PUBLIC_BASE_URL=https://example.com/wellspent
POSTGRES_PASSWORD_FILE=/absolute/path/to/postgres-password.secret
```

Secret files must contain only the value, without shell quotes. Files ending
in `.secret` and `deploy/secrets/` are ignored by Git. `_FILE` takes precedence
over the matching environment variable. The Compose file's database credentials
are development defaults only and should be replaced for any shared deployment.
Inside containers, `_FILE` paths must be mounted into the container. The API
also accepts `DATABASE_URL` directly for Compose-based deployments.

The default published port is `127.0.0.1:8000`. `APP_BIND_ADDRESS` and
`APP_PORT` can change the host-side binding when needed. A containerized
proxy can instead join the Compose `frontend` network and connect to `web:80`;
attach it using your proxy's own network configuration. Do not publish the
web port to untrusted networks. The API has no published host port.

## Reverse proxy contract

This works with Traefik, Caddy, Nginx, or another HTTP reverse proxy:

1. Terminate HTTPS at the proxy and forward requests to the web container.
2. Set `PUBLIC_BASE_URL` to the complete external URL, for example
   `https://example.com/wellspent`. The default is `http://localhost:8000`.
   A path prefix must consist of plain URL path segments.
3. Forward the **entire path unchanged**, including the prefix: for example,
   `/wellspent/api/health` must reach the web container unchanged.
   Do not use Traefik `StripPrefix`, Caddy `handle_path`, or a URI-rewriting
   Nginx `proxy_pass` for this route.
4. Preserve the public `Host` header, including any non-default port. Validate
   the public hostname at the proxy. The gateway does not use
   `X-Forwarded-Host` or `X-Forwarded-Prefix`.
5. Set `X-Forwarded-Proto` to the original request scheme and sanitize
   `X-Forwarded-For` at the trusted proxy; do not pass through arbitrary
   client-provided forwarding headers.
6. Set `FORWARDED_ALLOW_IPS` to a comma-separated list of the proxy's actual
   source IP addresses or CIDRs as seen by the web container. It defaults to
   loopback only. Docker networking may make a host-based proxy appear as a bridge
   gateway rather than `127.0.0.1`; a containerized proxy appears as a
   container address. Use a fixed address or a tightly isolated proxy network
   and only trust peers you control. The gateway ignores forwarding headers
   from other peers. Do not use `*`.

The web container forwards sanitized headers to the API over a private
`gateway` network. The API trusts only that network, whose default subnet is
`172.30.57.0/24`. Set `GATEWAY_SUBNET` if it overlaps another network; do not
attach the external proxy or other untrusted containers to `gateway` or `data`.
An external proxy container belongs on `frontend` instead.

For example, route ``Host(`example.com`)`` and ``PathPrefix(`/wellspent`)`` in
Traefik without a prefix-stripping middleware, or use Caddy `handle` with
`reverse_proxy` rather than `handle_path`. In Nginx, use a `proxy_pass` with
no URI suffix, forward `$http_host` as `Host`, and overwrite
`X-Forwarded-Proto` with the original scheme.

After configuration, verify that the application loads at the public URL and
that a request to `/wellspent/api/health/` redirects to the HTTPS URL
`/wellspent/api/health` (substitute your own prefix). The frontend's assets
and `/api/` routes use that same origin and prefix.

`GET /health` is the API liveness endpoint and `GET /ready` checks database
connectivity. Both also exist under `/api/`; restrict health
endpoints at the external proxy if they should not be public. The migration
job applies the Alembic revisions in `api/alembic/versions`, and the `postgres-data`
volume persists the database across restarts.

**Security:** authentication and authorization have not yet been implemented,
and the Compose database credentials are development defaults. HTTPS alone
does not make this stack safe to expose publicly.
