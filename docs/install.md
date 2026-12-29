# Installation guide

This page takes you from a new copy of wellspent to signing in as its first administrator,
using Docker Compose on your own server. It assumes you've used Docker Compose before, but
haven't seen this project.

## Before you start

You can sign in, manage your account, save one adult's name and birth date in the household
profile and, as an administrator, manage other people's accounts. There are no planning
features yet.

Know these limits first:

- **Don't open it to the internet.** HTTPS protects the connection, but it doesn't make the
  app safe for anyone to reach. Keep it on a private network, and read
  [Sign-in risks and limits](../deploy/README.md#sign-in-risks-and-limits).
- **There's no backup or restore.**
- **Sign-in through an identity provider has been tested only with a test provider,** not
  with a real one.
- **This guide has been followed from start to finish only on a Mac with OrbStack.** It
  hasn't had a full test on a Linux server, or with a real domain name and public
  certificate.

### Choose how the first administrator signs in

The first administrator can be created only once, so choose before you go on:

- **With a username and password:** follow every step below.
- **Through an identity provider:** follow steps 1 to 5 and step 7, with two changes. In
  step 2, set `AUTH_MODE` to `oidc` instead of `local`, and add the identity provider
  settings from
  [Authentication configuration](../deploy/README.md#authentication-configuration). Instead
  of step 6, follow
  [First administrator through an identity provider](../deploy/README.md#first-administrator-through-an-identity-provider).

## What you need

- Git, `openssl` and `curl`.
- Docker Engine 28 or later, with Compose. To check, run `docker version` and find the
  Engine version under Server. Before version 28, other people on your network could reach
  the app's port directly.
- A proxy that handles HTTPS. This guide uses
  [Caddy](https://caddyserver.com/docs/install), installed on the same server and not in a
  container.
- A name for the app, such as `wellspent.example.com`, that leads to your server and has a
  certificate your devices trust. Step 4 covers the certificate.

If you don't have a name or a proxy and only want to try the app on your own computer, do
step 1, then follow
[Try it on your own computer](../deploy/README.md#try-it-on-your-own-computer) instead.

## 1. Get the code

```sh
git clone https://github.com/lucusc/wellspent.git
cd wellspent
```

Run every command below in this folder.

## 2. Choose your settings

Finish this step before you start the app. The database keeps the password it first starts
with, so changing the setting later isn't enough. If you ever need to change it, see
[Environment and secret configuration](../deploy/README.md#environment-and-secret-configuration).

Copy the example settings, and let only your user read the copy:

```sh
cp .env.example .env
chmod 600 .env
```

Make two random values:

```sh
openssl rand -hex 32
openssl rand -hex 24
```

Open `.env` in a text editor and change these four settings:

| Setting | Change it to |
| --- | --- |
| `PUBLIC_BASE_URL` | The address you'll open in your browser, such as `https://wellspent.example.com`. It must start with `https://`. |
| `AUTH_MODE` | `local` |
| `AUTH_CSRF_SECRET` | The first random value. The app uses it to protect sign-in. |
| `POSTGRES_PASSWORD` | The second random value. This is the database's password. |

Leave the other settings alone for now. If port 8000 or the network range `172.30.57.0/24`
is already in use, change `APP_PORT` or `GATEWAY_SUBNET` too.

## 3. Start the app

```sh
docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait
```

This builds the app, sets up the database, and finishes when everything is ready.

## 4. Set up HTTPS

Add this to your Caddyfile, with your own name. If you changed `APP_PORT`, use that port
instead of 8000.

```caddyfile
wellspent.example.com {
	reverse_proxy 127.0.0.1:8000
}
```

Then reload Caddy. If you installed it from a Linux package, the Caddyfile is usually
`/etc/caddy/Caddyfile`, and `sudo systemctl reload caddy` reloads it. Otherwise, use
[`caddy reload`](https://caddyserver.com/docs/command-line#caddy-reload).

Caddy usually gets a public certificate by itself, but the internet has to be able to reach
your server for that. On a private network, choose one of these instead:

- A public certificate for a domain you own, using the
  [DNS challenge](https://caddyserver.com/docs/automatic-https#dns-challenge).
- A certificate that Caddy makes, using
  [`tls internal`](https://caddyserver.com/docs/caddyfile/directives/tls). Each device you
  use has to trust Caddy's root certificate, including this server for step 5's check.

For a different proxy, or one in a container, follow the
[Reverse proxy contract](../deploy/README.md#reverse-proxy-contract) instead.

## 5. Trust the proxy

Sign-in works only if the app knows the request came over HTTPS. It believes your proxy
about that once you give it the proxy's address.

The app sees a proxy on the same server as the gateway of one of its Docker networks. Find
that address:

```sh
docker network inspect deploy_frontend \
  --format '{{(index .IPAM.Config 0).Gateway}}'
```

In `.env`, replace the value of `FORWARDED_ALLOW_IPS` with the address it shows. Then run
the start command again:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait
```

Check that it worked, using your own name:

```sh
curl -sS -o /dev/null -w '%{redirect_url}\n' https://wellspent.example.com/api/health/
```

This should show an address that starts with `https://`. If it starts with `http://`, the
app doesn't trust your proxy yet.

## 6. Create the administrator

```sh
docker compose --env-file .env -f deploy/docker-compose.yml run --rm api \
  python -m app.modules.auth.bootstrap local
```

It asks for a username, then a password twice. The password needs at least 15 characters,
and you won't see it as you type. If it's refused as too easy to guess, run the command
again with a less predictable one.

When it works, it says "Administrator provisioned." It also mentions a secret mount, but
these steps don't use one, so there's nothing to remove.

## 7. Sign in

Open your address in a browser and sign in. The household profile opens by itself the first
time each person signs in. You don't have to fill it in. After that, signing in opens
**Account**.

The menu above the profile has **Account**, **Household profile** and **Administration**.
**Administration** is only for administrators. Use it to create accounts for other people.

## Stop, start and update

To stop the app and start it again:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml stop
docker compose --env-file .env -f deploy/docker-compose.yml start
```

The app stays off after your server restarts, until you run the `start` command.

Use `stop` instead of `down`. After `down`, the proxy's address can change, which stops
sign-in. If you do use `down`, start the app with step 3's command, then repeat step 5.

### Update

Before you update, remember that there's no backup or restore. There's also no supported way
to undo an update that changed the database.

1. Get the new version:

   ```sh
   git pull
   ```

2. Compare `.env` with `.env.example`, and add any new settings you need.
3. Build and start the new version. This also updates the database:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait
   ```

## Where your data is

Everything the app saves is in a Docker volume named `deploy_postgres-data`. It's still
there after `stop`, `down` and updates.

**`down --volumes` deletes that volume and all your data.** You can't undo it.

Your settings and passwords are in `.env`. Git ignores that file, so it's only on your
server.

## If something goes wrong

If the app doesn't start, this shows its messages:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml logs migrate api web
```

| What you see | Cause | Fix |
| --- | --- | --- |
| `Authentication requires an HTTPS PUBLIC_BASE_URL` or `PUBLIC_BASE_URL must be an HTTP(S) origin` in the messages | `PUBLIC_BASE_URL` doesn't start with `https://` | Correct it, then run step 3's command. |
| `password authentication failed` in the messages | `POSTGRES_PASSWORD` isn't the password the database first started with | Put the first password back, then run step 3's command. If you don't have it, [change the database's password](../deploy/README.md#environment-and-secret-configuration). |
| "HTTPS required" and "Sign-in is unavailable" in the browser | The app doesn't trust your proxy | Repeat step 5. |
| "Invalid request origin" when you sign in | `PUBLIC_BASE_URL` isn't the address in your browser | Correct it, then run step 3's command. |
