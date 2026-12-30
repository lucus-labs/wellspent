# Installation guide

This page takes you from a new copy of wellspent to signing in as its first administrator,
using Docker Compose on your own server. It assumes you've used Docker Compose before, but
haven't seen this project.

## Before you start

You can sign in, manage your account, save the names and birth dates of one or two adults in
the household profile, save each adult's salary and pay schedule for 2026 or 2027, and type
one spending total for each category for this month.
Pay shows each payday's full pay and the month and year totals, before deductions.
Spending starts with nine categories: Housing, Food, Transportation, Household costs,
Clothing, Health, Personal care, Recreation and Other. Everyone in the household sees and
changes the same totals.
Administrators can also manage other people's accounts.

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
git clone https://github.com/lucus-labs/wellspent.git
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

Open `.env` in a text editor and change these five settings:

| Setting | Change it to |
| --- | --- |
| `PUBLIC_BASE_URL` | The address you'll open in your browser, such as `https://wellspent.example.com`. It must start with `https://`. |
| `AUTH_MODE` | `local` |
| `AUTH_CSRF_SECRET` | The first random value. The app uses it to protect sign-in. |
| `POSTGRES_PASSWORD` | The second random value. This is the database's password. |
| `FORWARDED_ALLOW_IPS` | `172.30.58.1`, which is how the app sees a proxy on this server. For any other proxy, see the [Reverse proxy contract](../deploy/README.md#reverse-proxy-contract). |

Leave the other settings alone for now, unless something else already uses one of these:

- **Port 8000:** change `APP_PORT`.
- **The network range `172.30.58.0/24`:** change `FRONTEND_SUBNET`, and set
  `FORWARDED_ALLOW_IPS` to the first address in the new range. For `172.30.60.0/24`, that's
  `172.30.60.1`.

## 3. Start the app

```sh
docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait
```

This builds the app, sets up the database, and finishes when everything is ready.

If you use other Compose files too, such as the one for
[passwords in files](../deploy/README.md#environment-and-secret-configuration), add their `-f`
options after the first one. Do that in every command in this guide, including when you come
back to this step after an update or a problem.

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

## 5. Check that the app trusts the proxy

Sign-in works only if the app knows the request came over HTTPS. It believes your proxy
about that because `FORWARDED_ALLOW_IPS` is the proxy's address.

Check that it works, using your own name:

```sh
curl -sS -o /dev/null -w '%{redirect_url}\n' https://wellspent.example.com/api/health/
```

This should show an address that starts with `https://`. If it starts with `http://`, the
app doesn't trust your proxy. Correct `FORWARDED_ALLOW_IPS` using step 2, run step 3's
command, then check again.

## 6. Create the administrator

```sh
docker compose --env-file .env -f deploy/docker-compose.yml run --rm app \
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

The menu has **Account**, **Household profile**, **Pay**, **Spending** and **Administration**.
**Administration** is only for administrators. Use it to create accounts for other people.

## Stop, start and update

To stop the app and start it again:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml stop
docker compose --env-file .env -f deploy/docker-compose.yml start
```

After your server restarts, the app starts by itself, as long as
[Docker starts with the server](https://docs.docker.com/engine/install/linux-postinstall/#configure-docker-to-start-on-boot-with-systemd).
If you stopped the app, it stays off until you run the `start` command.

You can also use `down --remove-orphans` in place of `stop`. It removes the app's containers
but keeps your data. To start the app again after that, use step 3's command.

### Update

Before you update, remember that there's no backup or restore. There's also no supported way
to undo an update that changed the database.

1. If you changed one of the example files in `deploy/`, first
   [make it a file of your own](#keep-your-changes-to-an-example-file). Otherwise, Git can
   refuse the next command, and say that your local changes `would be overwritten`.

   Get the new version:

   ```sh
   git pull
   ```

2. If `.env` has no `FRONTEND_SUBNET` line, [fix the proxy's address](#fix-the-proxys-address).
3. Compare `.env` with `.env.example`, and add any other new settings you need.
4. If you wrote a Compose file of your own that has settings for `api` or `web`, rename both
   to `app`. If it has both, put their settings together. Delete any settings for `migrate`.
5. If you keep passwords in files, let only their owner read them. Otherwise, on Linux,
   Nginx could read them too, because it now runs in the same container as the API. If yours
   aren't in `deploy/secrets/`, use their own folder:

   ```sh
   chmod 600 deploy/secrets/*
   ```

6. Build and start the new version. This also updates the database:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait --remove-orphans
   ```

   If you use other Compose files too, add their `-f` options after the first one, as in
   [step 3](#3-start-the-app).

   Keep `--remove-orphans`. It removes containers that the new version no longer uses, which
   would otherwise hold the app's port.

#### Keep your changes to an example file

Do this before `git pull`, or after it refused. To see which files you changed, run
`git status --short deploy`. Each one has an `M` in front of it.

1. Copy the file to a new name, then put the original back. For the example with passwords
   in files:

   ```sh
   cp deploy/docker-compose.secrets.example.yml deploy/docker-compose.secrets.yml
   git restore deploy/docker-compose.secrets.example.yml
   ```

2. From now on, use your copy in place of the example in every command, such as
   `-f deploy/docker-compose.secrets.yml`.
3. Go on with the update. Step 4 is about your copy too.

#### Fix the proxy's address

Do this once, if you installed the app before `.env` had a `FRONTEND_SUBNET` line.
Otherwise, sign-in stops working after the update.

If your proxy runs in a container, follow
[Update an older installation](../deploy/README.md#update-an-older-installation) instead.
For a proxy on the same server:

1. Add this line to `.env`:

   ```sh
   FRONTEND_SUBNET=172.30.58.0/24
   ```

2. Change `FORWARDED_ALLOW_IPS` to `172.30.58.1`.
3. Remove the app's containers and networks. This keeps your data:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml down --remove-orphans
   ```

4. Go on with the update.

If something else already uses that range, choose another one, as in
[step 2](#2-choose-your-settings).

#### Remove networks that aren't used any more

The app used to have separate `web` and `api` containers. If you installed it then, the update
leaves two networks behind. They do no harm. To remove them:

```sh
docker network rm deploy_gateway deploy_api-egress
```

You can also delete the `GATEWAY_SUBNET` line from `.env`.

## Where your data is

Everything the app saves is in a Docker volume named `deploy_postgres-data`. It's still
there after `stop`, `down` and updates.

**`down --volumes` deletes that volume and all your data.** You can't undo it.

Your settings and passwords are in `.env`. Git ignores that file, so it's only on your
server.

## If something goes wrong

If the app doesn't start, this shows its messages:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml logs app
```

| What you see | Cause | Fix |
| --- | --- | --- |
| `Authentication requires an HTTPS PUBLIC_BASE_URL` or `PUBLIC_BASE_URL must be an absolute HTTP(S) URL` in the messages | `PUBLIC_BASE_URL` doesn't start with `https://` | Correct it, then run step 3's command. |
| `Wellspent couldn't connect to the database` in the messages | Usually, `POSTGRES_PASSWORD` isn't the password the database first started with, or you keep passwords in files and left out their Compose file. The database's own messages then say `password authentication failed`. To see them, use the command above with `db` in place of `app`. | If you left out a Compose file, run step 3's command with it. Otherwise, put the first password back, then run step 3's command. If you don't have it, [change the database's password](../deploy/README.md#environment-and-secret-configuration). |
| `The database update failed` in the messages, with the name of an update | A database update didn't work. The app doesn't start, and the database stays as it was. | Go back to the version you had before, or [report the problem](https://github.com/lucus-labs/wellspent/issues). The app's messages leave out the values in your data. |
| `The database is newer than this version of Wellspent` in the messages | You started an older version than the one that last updated the database | Use the version you had before, or a newer one. |
| `port is already allocated` when you update, or the app can't be reached afterwards | The update ran without `--remove-orphans`, so an old container held the app's port | Run the [update](#update) command again with `--force-recreate` added. |
| `has neither an image nor a build context specified` when you update | A Compose file of your own still has settings for `api`, `web` or `migrate` | Follow step 4 of the [update](#update). |
| "HTTPS required" and "Sign-in is unavailable" in the browser | The app doesn't trust your proxy | Do step 5's check. If this started after an update, [fix the proxy's address](#fix-the-proxys-address). |
| "Invalid request origin" when you sign in | `PUBLIC_BASE_URL` isn't the address in your browser | Correct it, then run step 3's command. |
| `Pool overlaps with other one on this address space` when you start the app | Another Docker network already uses the app's range | Change `FRONTEND_SUBNET`, as in step 2. Run [`down --remove-orphans`](#stop-start-and-update), then step 3's command. |
| `has active endpoints` when you update | Your proxy's container is still attached to the app's network | Follow [Update an older installation](../deploy/README.md#update-an-older-installation). |
