# Installation guide

This page takes you from nothing to signing in to wellspent as its first administrator, using
Docker Compose on your own server. You run a published release, so there's nothing to build. It
assumes you've used Docker Compose before, but haven't seen this project.

- **If you already run it from a clone,** [move to a published release](#move-from-a-clone)
  instead of installing it again. You keep your data.
- **To run your own version of the code,** see
  [Run it from a clone](development.md#run-it-from-a-clone).
- **To only try it on your own computer,** without a domain name or proxy, see
  [Try it on your own computer](../deploy/README.md#try-it-on-your-own-computer).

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
- **There's no backup or restore,** and no supported way to undo a change that an update makes
  to the database.
- **Sign-in through an identity provider has been tested only with a test provider,** not
  with a real one.
- **This guide hasn't had a full test on a Linux server,** or with a real domain name and
  public certificate. An earlier version of it was followed from start to finish on a Mac
  with OrbStack.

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

- A computer with an x86-64 or ARM64 processor. That includes Macs with Apple silicon.
- `openssl` and `curl`. You need Git only to move from a clone.
- Docker Engine 28 or later, with Compose. To check, run `docker version` and find the
  Engine version under Server. Before version 28, other people on your network could reach
  the app's port directly.
- A proxy that handles HTTPS. This guide uses
  [Caddy](https://caddyserver.com/docs/install), installed on the same server and not in a
  container.
- A name for the app, such as `wellspent.example.com`, that leads to your server and has a
  certificate your devices trust. Step 4 covers the certificate.

## 1. Get the files

First, check whether this computer already has a copy:

```sh
docker compose ls -a
docker volume ls
```

Look for a project named `deploy`, or a volume with a name that starts with `deploy_`.

- **If there's neither,** go on.
- **If you may already have wellspent,** don't install it again.
  [Move it](#move-from-a-clone) instead, or [update it](#update) if you installed it with this
  guide.
- **If they belong to something else,** choose another name for this project, one that isn't in
  either list. In step 2, add it to `.env`, such as `COMPOSE_PROJECT_NAME=wellspent`. Wherever
  this guide or the [deployment page](../deploy/README.md) has a name that starts with `deploy_`,
  use your name in place of `deploy`.

Make a new folder:

```sh
mkdir wellspent-app && cd wellspent-app
```

If that fails because the folder exists, use another name. Then download the Compose file and the
example settings:

```sh
curl -fsSL -o compose.yaml https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/deploy/docker-compose.release.yml
curl -fsSL -o .env.example https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/.env.example
```

If either one shows an error, don't go on. A `404` error means that the release isn't out yet, so
try again later.

Run every command below in this folder. Don't change `compose.yaml`, because each update replaces
it. If you want to change something in it, or keep passwords in files,
[use more Compose files](#use-more-compose-files). Download them now, but wait until step 2 has
made `.env` before you list them there.

## 2. Choose your settings

Finish this step before you start the app. If you use more Compose files, that includes listing
them in `.env`. The database keeps the password it first starts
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
docker compose up -d --wait
```

This downloads the app, sets up the database, and finishes when everything is ready.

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
docker compose run --rm app python -m app.modules.auth.bootstrap local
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

## Use more Compose files

You can add Compose files to the main one, such as one of your own or one of these examples.
Download only the ones you need:

- **[Passwords in files](../deploy/README.md#environment-and-secret-configuration):**

  ```sh
  curl -fsSL -o docker-compose.secrets.yml https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/deploy/docker-compose.secrets.example.yml
  ```

- **[First administrator through an identity provider](../deploy/README.md#first-administrator-through-an-identity-provider):**

  ```sh
  curl -fsSL -o docker-compose.oidc-bootstrap.yml https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/deploy/docker-compose.oidc-bootstrap.example.yml
  ```

List every file in `.env`, with `compose.yaml` first and a colon between them:

```sh
COMPOSE_FILE=compose.yaml:docker-compose.secrets.yml:my-proxy.yml
```

Every command in this guide then uses them all. Never use `-f` in this folder, because it
replaces that list. Paths in these files start from this folder, so secret files go in `secrets/`.

If you also use the [local HTTPS](../deploy/README.md#try-it-on-your-own-computer) file, list it
before the one for passwords in files. In the other order, the database gets its password twice
and won't start.

## Choose a version

`compose.yaml` names one complete version, `0.1.0`, and runs that one until you update. That's the
safest choice. To run another one, set it in `.env`, then follow [Update](#update):

```sh
WELLSPENT_VERSION=latest
```

You can use:

- **A complete version** from the
  [list of releases](https://github.com/lucus-labs/wellspent/releases), including a prerelease.
- **`latest`,** which is the newest release that isn't a prerelease. It changes only when you
  update. It can bring a database change that you can't undo, so read what's in the release first.

Never choose an older version than the one you have. If the newer one changed the database, the
older one won't start. If you have a prerelease, `latest` can be older.

To go back to the version in `compose.yaml`, delete the `WELLSPENT_VERSION` line. First check that
it isn't older than the one you have.

## Stop, start and update

To stop the app and start it again:

```sh
docker compose stop
docker compose start
```

After your server restarts, the app starts by itself, as long as
[Docker starts with the server](https://docs.docker.com/engine/install/linux-postinstall/#configure-docker-to-start-on-boot-with-systemd).
If you stopped the app, it stays off until you run the `start` command.

You can also run `docker compose down --remove-orphans` in place of `stop`. It removes the app's
containers but keeps your data. To start the app again after that, use step 3's command.

### Update

Before you update, remember that there's no backup or restore. There's also no supported way
to undo an update that changed the database.

These steps are for an app you installed with this guide. For a clone, see
[Update a clone](development.md#update-a-clone).

1. Download the new files. This guide always names the newest release that isn't a prerelease. For
   another complete version, put it in both addresses. If you already have a newer version than the
   one in the addresses, don't go on. Otherwise, run:

   ```sh
   curl -fsSL -o compose.yaml https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/deploy/docker-compose.release.yml
   curl -fsSL -o .env.example https://raw.githubusercontent.com/lucus-labs/wellspent/0.1.0/.env.example
   ```

   If either one shows an error, don't go on. A `404` error means that the release isn't out yet.
2. Compare `.env` with `.env.example`, and add any new settings you need.
3. If `.env` has `WELLSPENT_VERSION` with a complete version, change it to the new one. If it's
   `latest`, leave it.
4. Download and start the new version. This also updates the database:

   ```sh
   docker compose pull app
   docker compose up -d --wait --remove-orphans
   ```

`--remove-orphans` removes this project's containers that aren't in its Compose files. If you added
one, such as a proxy, make sure its file is in [`COMPOSE_FILE`](#use-more-compose-files).

If your proxy runs in a container, restart it after the update. Otherwise, it can keep using the
app's old address and answer 502.

## Move from a clone

Use these steps if you run wellspent from a clone, and want to run a published release instead.
You keep your accounts, household profiles and settings. The published app leaves out any changes
you made to the code, so stay on the clone to keep those.

There's no backup or restore, and no supported way to undo a change that the new version makes to
the database.

1. Check that the clone doesn't have a database update that the release leaves out. Commit any
   changes of your own, then run this in the clone's main folder:

   ```sh
   git fetch --tags
   git diff --name-only --no-renames --diff-filter=d 0.1.0 -- src/api/app/modules/migrations/versions
   ```

   Go on only if both commands work and the second one prints nothing. If it lists an update from
   `main`, wait for a newer release. If it lists one of your own, stay on the clone.
2. Find the project's name with `docker compose ls -a`. It's the one with your clone's folder under
   **Config files**, and is usually `deploy`. If it isn't listed, run `docker volume ls` and find
   the volume that ends in `_postgres-data`. The name is the part before that. If you can't tell
   which one is yours, start the app from the clone the way you usually do. Sign in and check that
   your household profile is there, then look at the first list again. If the profile isn't there,
   that's the wrong name. Stop that copy with the same command, but with `down` in place of `up` and
   its options. Don't add `--volumes`. Then try the name of another volume that ends in
   `_postgres-data`.
3. Make a new folder and download the two files, as in [step 1](#1-get-the-files). Copy your
   settings into it, with your clone's folder in place of `/path/to/clone`:

   ```sh
   cp -p /path/to/clone/.env .env
   ```

   Keep the passwords as they are. If the project's name isn't `deploy`, add it to the new `.env`,
   such as `COMPOSE_PROJECT_NAME=wellspent`. Without it, the app would start with an empty
   database. Then use that name in place of `deploy` wherever this guide or the
   [deployment page](../deploy/README.md) has a name that starts with `deploy_`.
4. If you use other Compose files, copy those too, and [list them in
   `.env`](#use-more-compose-files). For passwords in files, copy the folder that has them:

   ```sh
   cp -Rp /path/to/clone/deploy/secrets secrets
   ```

   If you never changed the example with passwords in files, download it as
   [Use more Compose files](#use-more-compose-files) says. Copy any other one, then check it:

   - Copy every file and folder that it uses too, such as a proxy's settings. Paths in it used to
     start from the clone's `deploy` folder, and now start from the new one. So `./proxy.conf` stays
     the same if you copy `deploy/proxy.conf` here, but change a path that starts with `../`.
   - If it has settings for `api` or `web`, rename both to `app`. If it has both, put their
     settings together. Delete any settings for `migrate`.
5. Check that the new folder uses the name you found in step 2. Go on only if this shows it, such
   as `name: deploy`:

   ```sh
   docker compose config | head -1
   ```

6. If you keep passwords in files, let only their owner read them. Otherwise, on Linux, Nginx could
   read them too, because it runs in the same container as the API. If yours aren't in `secrets/`,
   use their own folder:

   ```sh
   chmod 600 secrets/*
   ```

7. If `.env` has no `FRONTEND_SUBNET` line, [fix the proxy's address](#fix-the-proxys-address).
8. Compare `.env` with `.env.example`, and add any other new settings you need.
9. In the new folder, download and start the app. This replaces the clone's containers, and updates
   the database:

   ```sh
   docker compose pull app
   docker compose up -d --wait --remove-orphans
   ```

   If it doesn't start, and [the messages](#if-something-goes-wrong) say that the database is newer
   or that its update failed, go back to the clone. Run this in the clone's main folder, without
   `git pull`. If you use other Compose files there, add their `-f` options after the first one:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait --remove-orphans
   ```

10. If your proxy runs in a container of its own, restart it, so that it finds the new container.
11. Sign in, and check that your household profile is there. If you can't sign in, or it's empty,
    do step 5 again. If the name is wrong, your data is still in the clone's volume. Before you
    correct the name, remove the copy that has the wrong one:

    ```sh
    docker compose down
    ```

    Then correct the name, and go on from step 5. An empty volume with the wrong name stays behind,
    and does no harm.

    Once everything is there, you can
    [remove the networks that aren't used any more](#remove-networks-that-arent-used-any-more).

From now on, run every command in the new folder. Starting the app from the clone would replace the
published one.

### Fix the proxy's address

Do this once when you move from a clone or update one, if its `.env` has no `FRONTEND_SUBNET`
line. Otherwise, sign-in stops working afterwards.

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
   docker compose down --remove-orphans
   ```

   If you're updating a clone, use this instead. If you use other Compose files too, add their
   `-f` options after the first one:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml down --remove-orphans
   ```

4. Go on with the next step of the move or update.

If something else already uses that range, choose another one, as in
[step 2](#2-choose-your-settings).

### Remove networks that aren't used any more

The app used to have separate `web` and `api` containers. If you started using it then, moving
or updating leaves two networks behind. They do no harm. To remove them:

```sh
docker network rm deploy_gateway deploy_api-egress
```

You can also delete the `GATEWAY_SUBNET` line from `.env`.

## Where your data is

Everything the app saves is in a Docker volume named `deploy_postgres-data`. It's still
there after `stop`, `down` and updates.

**`down --volumes` deletes that volume and all your data.** You can't undo it.

Your settings are in `.env`, and so are your passwords, unless you keep them in files. They're only
on your server, so don't delete this folder.

## If something goes wrong

If the app doesn't start, this shows its messages:

```sh
docker compose logs app
```

If you run it from a clone,
[add the clone's options](development.md#run-it-from-a-clone) to each command here.

| What you see | Cause | Fix |
| --- | --- | --- |
| `Authentication requires an HTTPS PUBLIC_BASE_URL` or `PUBLIC_BASE_URL must be an absolute HTTP(S) URL` in the messages | `PUBLIC_BASE_URL` doesn't start with `https://` | Correct it, then run step 3's command. |
| `Wellspent couldn't connect to the database` in the messages | Usually, `POSTGRES_PASSWORD` isn't the password the database first started with, or you keep passwords in files and their Compose file isn't being used. The database's own messages then say `password authentication failed`. To see them, use the command above with `db` in place of `app`. | If a Compose file is missing, [add it](#use-more-compose-files), or in a clone, add its `-f`. Then run step 3's command. Otherwise, put the first password back, then run step 3's command. If you don't have it, [change the database's password](../deploy/README.md#environment-and-secret-configuration). |
| `The database update failed` in the messages, with the name of an update | A database update didn't work. The app doesn't start, and the database stays as it was. | Go back to the version you had before, which works because the database didn't change. If you were moving, [step 9](#move-from-a-clone) says how. For a clone, [go back to the earlier code](development.md#go-back-after-a-failed-update). Otherwise, [set the version you had](#choose-a-version) in `.env`, then run step 3's command. This is the only time to choose an older one. You can also [report the problem](https://github.com/lucus-labs/wellspent/issues). The app's messages leave out the values in your data. |
| `The database is newer than this version of Wellspent` in the messages | You started an older version than the one that last updated the database | Use the version you had before, or a newer one. If you were moving from a clone, go back to the clone as [step 9](#move-from-a-clone) says. |
| `port is already allocated` when you move or update, or the app can't be reached afterwards | The command ran without `--remove-orphans`, so an old container held the app's port. If you were moving, the project's name could be wrong instead. | If you were moving, first check the name with [step 5 of moving](#move-from-a-clone). If it's wrong, do what step 11 there says. Otherwise, run the same `up` command again, with `--remove-orphans --force-recreate` at the end. |
| `has neither an image nor a build context specified` when you move or update | A Compose file of your own still has settings for `api`, `web` or `migrate` | In that file, rename `api` and `web` to `app`, and put their settings together. Delete `migrate`. |
| "HTTPS required" and "Sign-in is unavailable" in the browser | The app doesn't trust your proxy | Do step 5's check. If this started after you moved or updated, [fix the proxy's address](#fix-the-proxys-address). |
| "Invalid request origin" when you sign in | `PUBLIC_BASE_URL` isn't the address in your browser | Correct it, then run step 3's command. |
| `Pool overlaps with other one on this address space` when you start the app | Another Docker network already uses the app's range. If you were moving, it could be your clone's, because the project's name is wrong. | If you were moving, first check the name with [step 5 of moving](#move-from-a-clone). If it's wrong, do what step 11 there says. Otherwise, change `FRONTEND_SUBNET`, as in step 2. Run [`docker compose down --remove-orphans`](#stop-start-and-update), then step 3's command. |
| `has active endpoints` when you move or update | Your proxy's container is still attached to the app's network | Follow [Update an older installation](../deploy/README.md#update-an-older-installation). |
