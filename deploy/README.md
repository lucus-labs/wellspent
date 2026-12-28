# Deployment

Compose runs the Vue frontend and FastAPI BFF in separate `web` and `api`
containers, alongside PostgreSQL and the one-off migration job. The web
container serves static files and forwards API requests to the API container.
An external reverse proxy is optional; no specific proxy is required.

The API is not published to the host. PostgreSQL and migrations remain on the
private `data` network, while the web/API connection remains on the private
`gateway` network. Only the API joins `api-egress` for outbound identity
provider discovery, token exchange and JWKS retrieval. This is network
separation, **not** a destination firewall: a normal Docker bridge does not
restrict which destinations the API can reach. Apply outbound filtering
outside Compose if destination restrictions are required.

Isolation between these networks is enforced by the container engine. Docker
Engine on Linux does so; OrbStack routes between all container networks, so
there a container on `frontend` can reach PostgreSQL by address. Check a
running stack with the same options used to start it:

```sh
./scripts/check_network_isolation.sh -f deploy/docker-compose.yml
```

## Start the stack

For the existing unauthenticated, health-only skeleton:

```sh
docker compose -f deploy/docker-compose.yml up --build
```

With the default `AUTH_MODE=disabled`, the stack may be opened at
`http://localhost:8000/`; this mode is only for the existing health-only
skeleton and does not provide authenticated data access. To configure a public
URL and proxy, copy `.env.example` in the repository root to `.env`, edit it,
and start with:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml up --build
```

## Environment and secret configuration

Settings can come from Compose environment variables or from a mounted secret
file using a matching `_FILE` variable. The API supports
`DATABASE_URL_FILE`, `AUTH_CSRF_SECRET_FILE`, and
`OIDC_CLIENT_SECRET_FILE`; PostgreSQL supports `POSTGRES_PASSWORD_FILE`.
Mount secret files into each container that reads them. For example:

```sh
DATABASE_URL_FILE=/run/secrets/database_url
AUTH_CSRF_SECRET_FILE=/run/secrets/auth_csrf
OIDC_CLIENT_SECRET_FILE=/run/secrets/oidc_client_secret
POSTGRES_PASSWORD_FILE=/run/secrets/postgres_password
```

Each file must contain only its value, without shell quotes. `DATABASE_URL`
contains the full PostgreSQL connection URL. `_FILE` takes precedence over the
matching environment variable. The example `deploy/docker-compose.secrets.example.yml`
mounts file-backed Compose secrets for PostgreSQL, the database URL, the CSRF
secret, and the OIDC client secret. Create those files under `deploy/secrets/`,
then add `-f deploy/docker-compose.secrets.example.yml` to the normal Compose
command. If OIDC is not enabled, remove the OIDC client secret from the API
environment and `secrets` list and from the top-level `secrets` declarations.
Compose database credentials are development defaults only. With any
authentication mode enabled, the API refuses to start while `DATABASE_URL`
uses one of the published passwords (`wellspent` or `replace-me`). Set
`POSTGRES_PASSWORD` to a private value such as the output of
`openssl rand -hex 24`; Compose builds `DATABASE_URL` from it unless you set
`DATABASE_URL` yourself, in which case percent-encode special characters.

PostgreSQL reads `POSTGRES_PASSWORD` only when it creates its volume. To
change the password of an existing database, start only `db`, run this, and
then update `POSTGRES_PASSWORD` (and `DATABASE_URL` if you set it):

```sh
docker compose --env-file .env -f deploy/docker-compose.yml exec db \
  psql -U wellspent -d wellspent -c '\password wellspent'
```

### Authentication configuration

`AUTH_MODE` accepts `disabled` (default), `local`, `oidc`, or `both`. Keep it
disabled until a deployment is configured and verified; it exposes only the
current health-only skeleton, not authenticated financial data. For any
enabled mode:

- Set `PUBLIC_BASE_URL` to the complete public **HTTPS** URL, including any
  path prefix (for example `https://example.com/wellspent`).
- Provide `DATABASE_URL` (or `DATABASE_URL_FILE`) and a random
  `AUTH_CSRF_SECRET` of at least 32 bytes (or `AUTH_CSRF_SECRET_FILE`).
- `AUTH_IDLE_SECONDS` defaults to 1800 (30 minutes) and
  `AUTH_ABSOLUTE_SECONDS` to 43200 (12 hours).
- For `oidc` or `both`, set `OIDC_ISSUER` to the exact HTTPS issuer,
  `OIDC_CLIENT_ID`, and `OIDC_CLIENT_SECRET` or `OIDC_CLIENT_SECRET_FILE`.
  The provider must be reachable from the API egress network.
  Configure authentik's OAuth2 provider with an asymmetric signing key, PKCE
  S256, the exact callback URL `<PUBLIC_BASE_URL>/api/auth/oidc/callback`,
  and support for `max_age=30` and the signed `auth_time` claim. The IdP may
  reuse an authentication up to 30 seconds old. Automatic email matching additionally requires
  the provider to assert `email_verified=true` only for addresses it has
  actually verified; authentik's default email scope mapping may report
  `false`. Do not change that mapping to assert verification without a
  trustworthy verification process. An explicitly linked identity can sign
  in without an email claim.
- If the provider's certificate comes from a private CA, mount the CA's PEM
  file into the API container and set `OIDC_CA_FILE` to its path. It is
  trusted in addition to the public CAs, for provider requests only.

Switching `AUTH_MODE` ends sessions created by a method that is no longer
enabled. Upgrading to the revision that records the sign-in method signs
everyone out once.

The application does not configure HTTPS itself. For local authentication
testing, use an **already available, trusted HTTPS reverse proxy** with a
certificate trusted by the browser and forward to the Compose-published web
port. Do not enable insecure cookies or use plain HTTP as a local-auth
workaround. Preserve the proxy contract below.

For a reproducible local-only proxy, the optional
`deploy/docker-compose.local-https.yml` overlay binds HTTPS to loopback and
trusts only its proxy's fixed frontend-network address. Generate a local
certificate and CSRF secret (these commands create development-only files):

```sh
mkdir -p deploy/secrets
openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
  -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' \
  -keyout deploy/secrets/local-tls.key -out deploy/secrets/local-tls.crt
openssl rand -base64 48 > deploy/secrets/local-auth-csrf
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f deploy/docker-compose.yml \
  -f deploy/docker-compose.local-https.yml up --build
```

Keep that `POSTGRES_PASSWORD`; later commands against the same database
volume need it. Trust the generated certificate in the browser or replace it with a
locally trusted certificate, then open `https://localhost:8443/`. Use
`LOCAL_HTTPS_PORT`, `LOCAL_PROXY_SUBNET`, `LOCAL_PROXY_POOL` and
`LOCAL_PROXY_IP` to avoid local conflicts; the proxy address must belong to
the subnet but be outside the dynamic pool. This overlay enables
local authentication only. It is not a production deployment and does not make the app
safe to expose publicly.

Create the initial local administrator interactively, so the password is
prompted securely and never passed as a command argument or environment
variable:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml run --rm api \
  python -m app.modules.auth.bootstrap local
```

When using the local HTTPS overlay, use the same two `-f` options for the
bootstrap command so the API receives its local configuration and secret.

For an OIDC-only initial administrator, configure `AUTH_MODE=oidc` and the
issuer/client settings first. Prepare a one-time JSON secret with the exact
configured issuer and the administrator's OIDC subject:

```json
{"issuer":"https://id.example.com","subject":"provider-subject","username":"admin"}
```

Create `deploy/secrets/oidc-bootstrap.json` securely, then run the bootstrap
with the example override:

```sh
docker compose --env-file .env \
  -f deploy/docker-compose.yml \
  -f deploy/docker-compose.oidc-bootstrap.example.yml \
  run --rm api python -m app.modules.auth.bootstrap oidc
```

After confirming bootstrap succeeded, remove the override from any subsequent
Compose command, delete the source secret file and ensure the secret mount is
removed. The secret file is not deleted by the application; do not leave it
mounted. The local `deploy/secrets/` directory is Git-ignored. Never store
bootstrap credentials in an image, ordinary environment variable, command
line, or logs.

### Linking identities

Verified-email matching links an identity only to an active account that has
no identity yet. If an account already has one, a new identity with the same
email is refused, because the provider may have reassigned the address.
Every other link needs an administrator:

- A signed-in user chooses **Start identity linking** (within five minutes of
  signing in). The request is recorded against their account and expires
  after 15 minutes.
- Someone without an account session chooses **Request access with identity
  provider** on the sign-in page. The request expires after 24 hours.

Either way the person proves control of the identity at the provider and gains
nothing until an administrator approves it for a chosen account. The name and
email shown with a request are unverified provider claims, so confirm the
subject with the person through another channel first.

Administrators can also unlink an identity. That ends the account's sessions
and clears its verified-email status, so the removed identity cannot match and
relink itself; verify the email again to restore automatic matching.

### Sign-in risks and limits

There is no local MFA. A stolen or guessed local password is therefore enough
to take over that account, which makes local sign-in riskier than an identity
provider that enforces MFA. Prefer OIDC with MFA for administrators where you
can. New local passwords must have at least 15 characters and pass a
guessability check. Sign-in allows, per 15 minutes, 5 attempts per username
from one client, 50 per username overall, and 30 per client; an IPv6 /64 counts
as one client. The overall limit means a widely distributed attack can still
lock out a username temporarily.

For OIDC, enforce MFA and strong account
recovery/provider controls at the identity provider. Verified-email
auto-linking relies on the configured provider correctly verifying and not
reassigning email addresses; a provider mistake can grant access to an
existing account, including an administrator. A deleted or disabled IdP user
may retain an already-created application session until that session is
revoked or expires; disabling the application account/revoking its sessions
is the immediate control. Verify sign-in, authorization, proxy behavior and
recovery procedures before calling a deployment ready.

The default published web port is `127.0.0.1:8000`. `APP_BIND_ADDRESS` and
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
   loopback only. Docker networking may make a host-based proxy appear as a
   bridge gateway rather than `127.0.0.1`; a containerized proxy appears as a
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
connectivity. Both also exist under `/api/`; restrict health endpoints at the
external proxy if they should not be public. The migration job applies the
Alembic revisions in `src/api/app/modules/migrations/versions`, and the
`postgres-data` volume persists the database across restarts.

## Request logging

The web gateway's Nginx access log and Uvicorn's API access log are disabled
so request targets and query strings (including OIDC authorization codes)
are not written to those logs. Nginx and application operational error logs
remain enabled. Any external reverse proxy or hosting platform has its own
logging configuration; disable or redact query strings there as well, and
never log credentials, session tokens or financial request values.

The API logs sign-in, throttling, linking and administrator actions to its
container log using account IDs, never usernames, credentials or tokens.

The Compose database runs with `log_error_verbosity=terse`, so a failed save
doesn't write names or birth dates to its log. If you use your own PostgreSQL
server, set the same option there.

**Security:** Compose database credentials are development defaults. HTTPS
alone does not make this stack safe to expose publicly.
