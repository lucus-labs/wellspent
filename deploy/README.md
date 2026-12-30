# Deployment

To install wellspent for the first time, follow the
[installation guide](../docs/install.md). This page is the reference for its
settings, sign-in methods, proxy rules and limits.

Most commands here are for a published release that you installed with that guide.
Run them in the folder with its `compose.yaml` and `.env`. If you run wellspent from
a clone, [change them first](../docs/development.md#run-it-from-a-clone). The
sections that need a clone say so.

Compose runs two containers: `app` and `db`, which is PostgreSQL. In `app`, Nginx
serves the Vue frontend and forwards API requests to the FastAPI BFF, which runs
beside it. An external reverse proxy is optional; no specific proxy is required.

Each time `app` starts, it updates the database before it answers any request. If
an update fails, the database stays as it was, the app doesn't answer, and its
log names the update and the kind of error. The log leaves out the error's own
text, because that can contain private values.

The API listens only inside the container, so no other container or computer can
reach it directly. Only Nginx's port is published. PostgreSQL is on the private
`data` network, which only `app` and `db` join. The app reaches an identity
provider through the `frontend` network, which an external proxy container can
join too. This is network separation, **not** a destination firewall: a normal
Docker bridge does not restrict which destinations the app can reach. Apply
outbound filtering outside Compose if destination restrictions are required.

Nginx handles requests as a user without root's rights, and gets none of the app's
settings or passwords. It still shares a container with the API, so someone who
broke into Nginx could reach the database's network. On Linux, let only root or
the owner read your secret files (`chmod 600`), so that Nginx can't read them.

Isolation between these networks is enforced by the container engine. Docker
Engine on Linux does so; OrbStack routes between all container networks, so
there a container on `frontend` can reach PostgreSQL by address. If you run
wellspent from a clone, check it with the same options you used to start it:

```sh
./scripts/check_network_isolation.sh -f deploy/docker-compose.yml
```

Docker restarts `db` and `app` if they fail, and starts them again when Docker
itself starts, unless you stopped them. If either Nginx or the API stops, the
whole `app` container stops, so that Docker restarts both.

## Start the stack

This needs [a clone](../docs/development.md#run-it-from-a-clone).

**This creates the database with a public password, `wellspent`.** The database
keeps that password, so turning on sign-in later fails until you change it. If
you want sign-in, follow the [installation guide](../docs/install.md) instead.

Don't run this command if you've already installed wellspent, even without a
clone. It uses the same containers and database, but not your `.env` settings.

For the existing unauthenticated, health-only skeleton:

```sh
docker compose -f deploy/docker-compose.yml up --build
```

With the default `AUTH_MODE=disabled`, the stack may be opened at
`http://localhost:8000/`; this mode is only for the existing health-only
skeleton and does not provide authenticated data access.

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
matching environment variable. The example Compose file for passwords in files
mounts file-backed Compose secrets for PostgreSQL, the database URL, the CSRF
secret, and the OIDC client secret. To use it:

1. Download it as `docker-compose.secrets.yml`, and add it to `COMPOSE_FILE` in
   `.env`. The installation guide's
   [Use more Compose files](../docs/install.md#use-more-compose-files) has both steps.
2. Run `mkdir -p secrets`, then create the files that it names in `secrets/`. Let only
   their owner read them:

   ```sh
   chmod 600 secrets/*
   ```

3. If OIDC is not enabled, remove the OIDC client secret from the app's environment
   and `secrets` list and from the top-level `secrets` declarations.

In a clone, the example is `deploy/docker-compose.secrets.example.yml`, and the files
go in `deploy/secrets/`. Don't edit the example itself, because then `git pull` can
refuse to update it. Copy it to `deploy/docker-compose.secrets.yml`, and use that.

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
docker compose exec db \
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
  The provider must be reachable from the app container.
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
  file into the app container and set `OIDC_CA_FILE` to its path. It is
  trusted in addition to the public CAs, for provider requests only.

Switching `AUTH_MODE` ends sessions created by a method that is no longer
enabled. Upgrading to the revision that records the sign-in method signs
everyone out once.

The application does not configure HTTPS itself. Use an **HTTPS reverse proxy**
with a certificate trusted by the browser and forward to the Compose-published
app port. To test without one, see
[Try it on your own computer](#try-it-on-your-own-computer). Do not enable
insecure cookies or use plain HTTP as a local-auth workaround. Preserve the proxy
contract below.

#### First administrator through an identity provider

First follow steps 1 to 5 of the [installation guide](../docs/install.md) to make
`.env`, start the app and set up the proxy. In step 2, set `AUTH_MODE=oidc`
instead of `local`, and add the issuer/client settings above. The first
administrator can be created only once, whichever way they sign in.

Prepare a one-time JSON secret with the exact configured issuer and the
administrator's OIDC subject:

```json
{"issuer":"https://id.example.com","subject":"provider-subject","username":"admin"}
```

Run `mkdir -p secrets`, then create `secrets/oidc-bootstrap.json` securely. In a
clone, use `deploy/secrets` in place of `secrets` here. Let only its owner read
the file:

```sh
chmod 600 secrets/oidc-bootstrap.json
```

Download the example for the first administrator, and add it to `COMPOSE_FILE` in
`.env`, as in [Use more Compose files](../docs/install.md#use-more-compose-files).
In a clone, use `deploy/docker-compose.oidc-bootstrap.example.yml` for this one
command instead. Then run:

```sh
docker compose run --rm app python -m app.modules.auth.bootstrap oidc
```

After confirming bootstrap succeeded, take that file off the `COMPOSE_FILE` list,
delete the source secret file and ensure the secret mount is
removed. The secret file is not deleted by the application; do not leave it
mounted. In a clone, `deploy/secrets/` is Git-ignored. Never store
bootstrap credentials in an image, ordinary environment variable, command
line, or logs.

#### Try it on your own computer

The optional `deploy/docker-compose.local-https.yml` overlay adds a local-only
HTTPS proxy, so you can try sign-in without a domain name or a proxy of your own.
It binds HTTPS to loopback and trusts only its proxy's fixed frontend-network
address. It enables local authentication only. It is not a production deployment
and does not make the app safe to expose publicly.

This needs a clone. If you don't have one, get it first:

```sh
git clone https://github.com/lucus-labs/wellspent.git
cd wellspent
```

Run these steps in the repository's main folder, in one terminal. They use their
own project name, `wellspent-try`, so they don't touch the containers or database
of an installed copy.

1. If you've installed a copy, or a port or network range is taken, choose others
   first. A stopped copy still holds its network range. `export` any of
   `APP_PORT`, `LOCAL_HTTPS_PORT`, `LOCAL_PROXY_SUBNET`,
   `LOCAL_PROXY_POOL` and `LOCAL_PROXY_IP`. The proxy address must belong to the
   subnet but be outside the dynamic pool.

2. Make a certificate, a CSRF secret and a database password. They are for this
   trial only:

   ```sh
   mkdir -p deploy/secrets
   openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
     -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' \
     -keyout deploy/secrets/local-tls.key -out deploy/secrets/local-tls.crt
   openssl rand -base64 48 > deploy/secrets/local-auth-csrf
   chmod 600 deploy/secrets/local-auth-csrf
   export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
   ```

3. Start the app, then create an administrator. The second command asks for a
   username and password:

   ```sh
   docker compose -p wellspent-try -f deploy/docker-compose.yml \
     -f deploy/docker-compose.local-https.yml up --build -d --wait
   docker compose -p wellspent-try -f deploy/docker-compose.yml \
     -f deploy/docker-compose.local-https.yml run --rm app \
     python -m app.modules.auth.bootstrap local
   ```

4. Open `https://localhost:8443/`, or the port you chose. Accept the browser's
   certificate warning, or trust `deploy/secrets/local-tls.crt`, then sign in.

5. When you're done, remove the trial and its data. Until you do, it starts again
   whenever Docker does. Clear its settings too, because they would replace the
   ones in `.env` if you installed the app from this terminal:

   ```sh
   docker compose -p wellspent-try -f deploy/docker-compose.yml \
     -f deploy/docker-compose.local-https.yml down --volumes --remove-orphans
   unset POSTGRES_PASSWORD APP_PORT
   ```

If you've closed the terminal, run step 2's `export` line again before step 5.
Compose needs a password to be set, but any value works for removing the trial.

Removing the trial keeps the images it built and its files in `deploy/secrets/`.

Remove the trial before you start another one. Step 2 makes a new password, which
the old database would refuse.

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

The default published port is `127.0.0.1:8000`. `APP_BIND_ADDRESS` and
`APP_PORT` can change the host-side binding when needed. A containerized
proxy can instead [join the `frontend` network](#a-proxy-in-a-container). Do
not publish that port to untrusted networks. The API has no published host
port.

## Reverse proxy contract

This works with Traefik, Caddy, Nginx, or another HTTP reverse proxy:

1. Terminate HTTPS at the proxy and forward requests to the app container.
2. Set `PUBLIC_BASE_URL` to the complete external URL, for example
   `https://example.com/wellspent`. The default is `http://localhost:8000`.
   A path prefix must consist of plain URL path segments.
3. Forward the **entire path unchanged**, including the prefix: for example,
   `/wellspent/api/health` must reach the app container unchanged.
   Do not use Traefik `StripPrefix`, Caddy `handle_path`, or a URI-rewriting
   Nginx `proxy_pass` for this route.
4. Preserve the public `Host` header, including any non-default port. Validate
   the public hostname at the proxy. The app's Nginx does not use
   `X-Forwarded-Host` or `X-Forwarded-Prefix`.
5. Set `X-Forwarded-Proto` to the original request scheme and sanitize
   `X-Forwarded-For` at the trusted proxy; do not pass through arbitrary
   client-provided forwarding headers.
6. Set `FORWARDED_ALLOW_IPS` to the proxy's address as seen by the app
   container. It defaults to loopback only, which matches neither proxy below.
   - **On the same server, not in a container:** the first address in
     `FRONTEND_SUBNET`, which is `172.30.58.1` by default. Docker uses it as the
     network's gateway. This trusts every program on the server, not only the
     proxy. Keep `APP_BIND_ADDRESS` on loopback, because connections from other
     computers can also appear to come from this address.
   - **In a container:** the [fixed address you give it](#a-proxy-in-a-container).

   For more than one proxy, separate the addresses with commas. Trust only
   proxies you control, and never the whole range or `*`. The app ignores
   forwarding headers from other peers.

Nginx forwards sanitized headers to the API inside the app container, and the API
trusts only that. Do not attach the external proxy or other untrusted containers
to `data`.
An external proxy container belongs on `frontend` instead. That network's
default subnet is `172.30.58.0/24`. If you change it with `FRONTEND_SUBNET`,
change the proxy's address to match.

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
external proxy if they should not be public. At each start, the app applies the
Alembic revisions in `src/api/app/modules/migrations/versions`, and the
`postgres-data` volume persists the database across restarts.

### A proxy in a container

Attach the proxy to the `frontend` network, which Docker names
`deploy_frontend`. If you chose another project name, use it here in place of
`deploy`. Forward requests to `app:80`. A proxy that still
uses the older name, `web:80`, works too. Give the proxy a fixed address, so the
app can trust that one address:

1. In `.env`, set `FORWARDED_ALLOW_IPS=172.30.58.254`. If you changed
   `FRONTEND_SUBNET`, use an address near the end of your range, because Docker
   gives out the first ones itself.
2. Start the app with step 3 of the
   [installation guide](../docs/install.md#3-start-the-app). In a clone, use its
   [start command](../docs/development.md#run-it-from-a-clone).
3. Add the network and address to your proxy's own Compose file, next to any
   networks it already uses, then run `docker compose up -d` there:

   ```yaml
   services:
     your-proxy:
       networks:
         wellspent:
           ipv4_address: 172.30.58.254

   networks:
     wellspent:
       external: true
       name: deploy_frontend
   ```

   If you don't run the proxy with Compose, use this instead:

   ```sh
   docker network connect --ip 172.30.58.254 deploy_frontend your-proxy
   ```

   Then restart the proxy. Otherwise, Nginx keeps using the app's old address and
   answers 502:

   ```sh
   docker restart your-proxy
   ```

#### Update an older installation

If `.env` has no `FRONTEND_SUBNET` line, the update has to replace the
`frontend` network. Docker refuses while your proxy is attached, and says that
the network `has active endpoints`. Do this once, when the steps for
[moving from a clone](../docs/install.md#move-from-a-clone) or
[updating one](../docs/development.md#update-a-clone) send you to fix the proxy's
address. Do the steps before that first. It keeps your data, and also works if an
update has already failed that way.

If you use other Compose files too, such as the one for passwords in files, make
sure that every command here uses them. Without the one for passwords, the app
can't start.

1. Detach the proxy, using its container's name, then remove the app's
   containers and networks:

   ```sh
   docker network disconnect deploy_frontend your-proxy
   docker compose down --remove-orphans
   ```

   In a clone, use this as the second command:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml down --remove-orphans
   ```

2. Add `FRONTEND_SUBNET=172.30.58.0/24` to `.env`.
3. Follow the steps in [A proxy in a container](#a-proxy-in-a-container).
4. Go on with the next step of the move or update.

## Request logging

The app's Nginx access log and Uvicorn's API access log are disabled
so request targets and query strings (including OIDC authorization codes)
are not written to those logs. Nginx and application operational error logs
remain enabled. Any external reverse proxy or hosting platform has its own
logging configuration; disable or redact query strings there as well, and
never log credentials, session tokens or financial request values.

The API logs sign-in, throttling, linking and administrator actions to the app
container's log using account IDs, never usernames, credentials or tokens.

**Security:** Compose database credentials are development defaults. HTTPS
alone does not make this stack safe to expose publicly.
