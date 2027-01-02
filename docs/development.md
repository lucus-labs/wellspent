# Development guide

Start here to get a fresh clone running on your own computer, with HTTPS and sign-in.
Use made-up accounts and financial data only.

- [First run](#first-run-local-development): clone, configure, start and sign in.
- [Everyday development](#everyday-development): rebuild, restart, logs and cleanup.
- [Troubleshooting](#local-development-troubleshooting): startup and sign-in problems.
- [Build and test](#build): check your changes with Python and Node installed locally.
- [Run a clone on a server](#run-it-from-a-clone): a separate deployment, not local setup.
- To install a published release instead, follow the [installation guide](install.md).

Before you change anything, see [How work flows](../AGENTS.md#how-work-flows). It explains
the steps for each kind of change, and what the project's owner has to approve.

## First run: local development

All commands below run from the repository's main folder, in a macOS or Linux shell.
This setup uses its own Compose project, `wellspent-local`, and its own database. It
doesn't replace a server installation or use the root `.env` file.

### 1. Install the tools and get the code

Install Git, OpenSSL and Docker with Compose. On macOS, install and start Docker Desktop.
You don't need Python, Node or a separately installed PostgreSQL for this first run:
Docker builds and runs them.

Check the tools before continuing:

```sh
git --version
openssl version
docker info >/dev/null
docker compose version
```

If `docker info` fails, start Docker and wait for it to be ready. Then clone:

```sh
git clone https://github.com/lucus-labs/wellspent.git
cd wellspent
```

If you already have the clone, just open a terminal in its main folder.

### 2. Create local settings and secrets once

Don't copy the server's `.env`, use its database, or change the shared Compose files.
The local HTTPS overlay supplies the sign-in and proxy settings.

Run this block **once**. It creates private files in Git-ignored `deploy/secrets/`, saves
the database password for future starts, and creates a localhost certificate valid for
30 days. It does not print passwords:

```sh
(
  set -eu
  umask 077
  mkdir -p deploy/secrets
  if [ -e deploy/secrets/local-dev.env ]; then
    echo "Local settings already exist. Continue with step 3." >&2
    exit 1
  fi
  password=$(openssl rand -hex 24)
  cat > deploy/secrets/local-dev.env <<'EOF'
APP_PORT=8001
LOCAL_HTTPS_PORT=8443
LOCAL_PROXY_SUBNET=172.31.91.0/24
LOCAL_PROXY_POOL=172.31.91.0/25
LOCAL_PROXY_IP=172.31.91.254
LOCAL_TLS_CERT_FILE=./secrets/local-dev-tls.crt
LOCAL_TLS_KEY_FILE=./secrets/local-dev-tls.key
LOCAL_CSRF_FILE=./secrets/local-dev-auth-csrf
EOF
  printf 'POSTGRES_PASSWORD=%s\n' "$password" >> deploy/secrets/local-dev.env
  openssl rand -base64 48 > deploy/secrets/local-dev-auth-csrf
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
    -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' \
    -keyout deploy/secrets/local-dev-tls.key \
    -out deploy/secrets/local-dev-tls.crt
)
```

Keep these files between sessions. **Don't generate a new database password after the
database has been created:** changing the setting doesn't change PostgreSQL's saved password.
Don't commit or share the files.

The browser uses port `8443`; the app also binds port `8001` to loopback. If either is
already taken, change `LOCAL_HTTPS_PORT` or `APP_PORT` in `deploy/secrets/local-dev.env`
before starting. If the subnet is taken, choose a free `/24` and change all three
`LOCAL_PROXY_*` settings together, keeping `.254` outside the `.0/25` dynamic pool.

### 3. Define the local command

Paste this function into your terminal. **Repeat this step in each new terminal**, from
the repository's main folder. Every `localdev` command below uses the same project,
settings and HTTPS overlay:

```sh
localdev() {
  docker compose -p wellspent-local \
    --env-file deploy/secrets/local-dev.env \
    -f deploy/docker-compose.yml \
    -f deploy/docker-compose.local-https.yml "$@"
}
```

Don't export server settings in this terminal: exported variables override the settings
file. Don't replace `localdev` with a bare `docker compose` command, which could target
another installation.

### 4. Build and start

```sh
localdev config --quiet
localdev up --build -d --wait
localdev ps
curl --insecure --fail https://localhost:8443/ready
```

The first build downloads images and packages. Startup also applies database migrations.
Continue when `db` and `app` are healthy, `local-https` is running, and the readiness
response is `{"status":"ready","database":"ok"}`. Use your chosen HTTPS port if you changed it.
`--insecure` is only for checking this self-signed local certificate.

### 5. Create your administrator and sign in

Run this **once**, after the app is healthy:

```sh
localdev exec app python -m app.modules.auth.bootstrap local
```

Enter a made-up username and a unique password when prompted. The password must have
15 to 256 characters and not be easy to guess. Password input is hidden.

Open **<https://localhost:8443/>**. Accept the warning for your self-signed localhost
certificate, or trust `deploy/secrets/local-dev-tls.crt`, then sign in with the account
you just created. Use this HTTPS address, not `http://localhost:8001`: sign-in requires
secure cookies.

You now have a running local copy. Your account and made-up data survive container rebuilds
and restarts.

## Everyday development

Open the repository in your editor. In a new terminal, first repeat
[step 3](#3-define-the-local-command) to define `localdev`.

| Task | Command |
| --- | --- |
| Start again, keeping data | `localdev up -d --wait` |
| See status | `localdev ps` |
| Follow startup messages | `localdev logs --tail 100 -f app local-https` |
| Rebuild after changing code | `localdev up --build -d --wait` |
| Restart after renewing the certificate | `localdev restart local-https` |
| Stop, keeping containers and data | `localdev stop` |
| Remove containers and networks, keeping data | `localdev down` |

This Docker setup has **no hot reload**. It runs the code baked into the image; rebuild
after changing Python or web code. Use `up -d --wait` after changing local settings:
`restart` alone doesn't reload the environment file.

To renew an expired certificate, repeat only the `openssl req` command in step 2 with
`umask 077`, then restart `local-https`. Don't regenerate the database password or CSRF secret.

**Delete local data only if you intend to start over:**

```sh
localdev down --volumes
```

That deletes this project's database, including its administrator and all entered data.
It keeps the files in `deploy/secrets/`. Start again with the existing settings and repeat
step 5 to create an administrator. Never run this against a server installation.

## Local development troubleshooting

Start with `localdev ps` and `localdev logs --tail 100 app`. Don't share your secret files
or unredacted logs containing credentials.

| Symptom or message | What to do |
| --- | --- |
| `app` keeps restarting | Read its logs. A healthy `db` alone doesn't mean the app started. Fix the specific error, then run `localdev up -d --wait`. |
| `DATABASE_URL and a 32-byte AUTH_CSRF_SECRET are required` | Sign-in is enabled without its secret. Use the local settings **and both Compose files**, as the `localdev` function does; check that `deploy/secrets/local-dev-auth-csrf` exists. |
| `Authentication requires a private database password` | The default development password cannot be used with sign-in. Use the generated local settings and a separate local database, not the server's `.env`. |
| `Authentication requires an HTTPS PUBLIC_BASE_URL` | The local HTTPS overlay is missing or overridden. Repeat step 3 and remove conflicting exported settings from your terminal. |
| Database password authentication fails | Restore the password used when this database was created. Don't generate another one. Only if the local data is disposable, remove it with `localdev down --volumes` and start again. |
| Port already allocated, or a network pool overlaps | Adjust the ports or all three subnet settings as described in step 2. Don't stop unrelated installations or delete their networks. |
| Browser certificate warning | Expected for this local self-signed certificate. Accept it only for this localhost address, or trust the local certificate. Renew it if expired. |
| `Administrator bootstrap has already been completed` | Sign in with the account you created earlier. Bootstrap runs once per database, not once per start. |
| Changes don't appear | Run `localdev up --build -d --wait`, then reload the browser. |
| `localdev: command not found` | Repeat step 3 in this terminal, from the repository's main folder. |

## Build

To run checks outside Docker, also install Python 3.14 (available as `python3`), Node 26
(including `npm`) and `make`. Check `python3 --version` and `node --version` first. If you
use nvm, `nvm install` followed by `nvm use` selects the version in `.nvmrc`.

With an older Python, package installation fails. Install Python 3.14 and recreate
`.venv` if it was created with the wrong interpreter. Other Node versions may give different
results from GitHub's checks, which use Node 26.

Run this in the repository's main folder:

```sh
./scripts/build.sh
```

The build:

- creates `.venv`, installs the Python packages there and checks that they work together
- builds and tests the web app
- checks the style and types of the Python code
- checks that the engine doesn't use web or database packages, and that feature code doesn't
  use any part of a module that it doesn't share
- runs the Python tests, which include checking that each tax data file loads with the
  right year and place
- checks the Docker Compose file

## Run it from a clone

This builds the app from your copy of the code, including any changes you made, and runs it on
your own server. **This is not the local development setup above.** It uses the server's
`.env` and reverse proxy; don't mix its commands with `localdev`. For local development,
use [First run](#first-run-local-development) instead.

First, check whether this computer already has a copy. A clone and a published release use the same
project name, `deploy`, so starting one replaces the other:

```sh
docker compose ls -a
docker volume ls
```

If you see a project named `deploy`, or a volume with a name that starts with `deploy_`, you may
already have wellspent. If you run it from a clone, [update that clone](#update-a-clone). If you
run a published release, stop here, or your clone will replace it. If they belong to something
else, choose another name, as in [step 1](install.md#1-get-the-files) of the installation guide.

1. Get the code:

   ```sh
   git clone https://github.com/lucus-labs/wellspent.git
   cd wellspent
   ```

2. Follow the installation guide from [step 2](install.md#2-choose-your-settings), in this folder.
   In step 3, use this command, which builds the app:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait
   ```

**Change the guides' commands to work in a clone.** In every command for the app, add
`--env-file .env -f deploy/docker-compose.yml` after `docker compose`. For example,
`docker compose stop` becomes:

```sh
docker compose --env-file .env -f deploy/docker-compose.yml stop
```

Three other things are different in a clone:

- **More Compose files:** keep them in `deploy/`, and don't set `COMPOSE_FILE`. Instead, add `-f`
  for each one, after the first `-f`, in every command. Put `docker-compose.local-https.yml` before
  the file for passwords, or the database won't start. The example files are already in `deploy/`.
  Before you change one, [make it a file of your own](#keep-your-changes-to-an-example-file).
- **Secret files:** keep them in `deploy/secrets/`, which Git ignores.
- **Versions:** you run the code you have, so don't set `WELLSPENT_VERSION` or run
  `docker compose pull app`. To get a newer version, [update the clone](#update-a-clone).

To run published releases from now on, see [Move from a clone](install.md#move-from-a-clone).

### Update a clone

Before you update, remember that there's no backup or restore. There's also no supported way
to undo an update that changed the database.

1. If you changed one of the example files in `deploy/`, first
   [make it a file of your own](#keep-your-changes-to-an-example-file). Otherwise, Git can
   refuse `git pull`, and say that your local changes `would be overwritten`.

   Note the commit you have now, in case you need to go back. Then get the new version:

   ```sh
   git rev-parse HEAD
   git pull
   ```

2. If you wrote a Compose file of your own that has settings for `api`, `web` or `migrate`, keep a
   copy of it. Then rename `api` and `web` to `app`. If it has both, put their settings together.
   Delete any settings for `migrate`.
3. If you keep passwords in files, let only their owner read them. Otherwise, on Linux,
   Nginx could read them too, because it now runs in the same container as the API. If yours
   aren't in `deploy/secrets/`, use their own folder:

   ```sh
   chmod 600 deploy/secrets/*
   ```

4. If `.env` has no `FRONTEND_SUBNET` line,
   [fix the proxy's address](install.md#fix-the-proxys-address).
5. Compare `.env` with `.env.example`, and add any other new settings you need.
6. Build and start the new version. This also updates the database:

   ```sh
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d --wait --remove-orphans
   ```

   If you use other Compose files too, add their `-f` options after the first one.

   Keep `--remove-orphans`. It removes containers that the new version no longer uses, which
   would otherwise hold the app's port.

7. If your proxy runs in a container of its own, restart it, so that it finds the new container.

If you started using the app when it had separate `web` and `api` containers, you can then
[remove the networks that aren't used any more](install.md#remove-networks-that-arent-used-any-more).
If something goes wrong, see the
[installation guide](install.md#if-something-goes-wrong).

#### Go back after a failed update

Do this only if the app's messages say `The database update failed`. The database didn't change,
so the code you had before still works.

1. Go back to the commit you noted before `git pull`, in place of `<commit>`:

   ```sh
   git switch --detach <commit>
   ```

2. If you changed a Compose file of your own in step 2 of the update, put your copy of the old one
   back.
3. Do steps 6 and 7 of the update again.

When a fixed version is out, switch back to the branch you use, such as with `git switch main`.
Then update again. If that update fails too, go back to the same commit as this time.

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
3. If you're updating, go on with the update. Step 2 is about your copy too.

## App image

The app runs as one image, built from the `Dockerfile` in the main folder. To check a real
image, start Docker, then run:

```sh
docker build --tag wellspent-check .
.venv/bin/python scripts/check_app_image.py wellspent-check
docker image rm wellspent-check
```

The check takes about two minutes. It sets up the image as someone who installs a release
does, with `deploy/docker-compose.release.yml`. It uses a made-up database, people and
passwords, and its own project name, ports and networks, so it doesn't touch an installed
copy. It then removes everything it started. GitHub runs it for each pull request, on x86-64
and ARM64. A few parts of it work only on Linux, and it says when it skips one.

### Licenses in the image

The image has `LICENSE`, `THIRD_PARTY_NOTICES.md` and the licenses of the web app's packages,
in `/app/licenses/`. While the image is built, `scripts/collect_web_licenses.mjs` collects the
license of Tailwind, and of each package that `package-lock.json` doesn't mark as only for
development. If a package has no license text, the build stops and names it. Find out what its
license is before you use the package.

## Releases

Publishing a GitHub release starts `.github/workflows/release.yml`. It checks the release's
rules, builds an image for x86-64 and for ARM64, and checks each one. It then publishes those
same images as one version at `ghcr.io/lucus-labs/wellspent`. A published version never
changes. `latest` moves only to a newer normal release, after both images could be pulled
without signing in.

### Try the publishing steps

This runs the real steps from `scripts/release_image.py`, with small made-up images and a
registry on your own computer. Start Docker first:

```sh
.venv/bin/python scripts/rehearse_release.py
```

It takes less than a minute, can't reach GitHub's registry, and removes everything it started.
It leaves the registry's own image, which it downloads the first time. GitHub runs it for each
pull request.

### Publish a release

Only the project's owner does this. Nobody else, and no agent, creates or publishes a release,
pushes a version tag, or changes the package.

1. For a normal release, first merge a pull request that changes the version in
   `deploy/docker-compose.release.yml` and everywhere in the [installation guide](install.md). A
   test fails if they don't match. A prerelease doesn't need this.
2. Straight away, create a release on GitHub from `main`. For the tag, use a complete version
   with no `v`, such as `0.1.0`. For a prerelease, add a suffix, such as `0.1.0-rc.1`, and tick
   the prerelease box. Tick it only for those.
3. Publish it, then wait for the **Release** workflow to finish.

The first release has to be the prerelease `0.1.0-rc.1`, because no pull request can try the
workflow on GitHub. It must not create `latest`. After that, publish `0.1.0`, and check that
`latest` points to it.

If three releases overlap, GitHub cancels the middle one. Run that one again.

### If a release fails

The run shows a message that says what to do. To run a job again, open the run on GitHub and
choose **Re-run failed jobs**. That's safe, because it never changes a version that's already
published. GitHub allows it for 30 days.

| The message | What to do |
| --- | --- |
| It can't pull the image without signing in | The version is published, but `latest` didn't move. If the package is private, make it public in its settings, which can't be undone. Then re-run the failed job. |
| GitHub refused the upload | If a package named `wellspent` already exists, give this repository write access in the package's settings. Then re-run the failed job. |
| The answer about the version isn't clear | Re-run the failed job. If it happens again, the workflow needs a fix before the next normal release. |
| The answer about latest isn't clear | The version is published, but `latest` didn't move. Re-run the failed job. If it happens again, the workflow needs a fix. |
| GitHub didn't confirm the version, or that latest moved | It may or may not have worked. Re-run the failed job, which checks first. |
| The upload didn't finish, or pulling it without signing in failed | Re-run the failed job. |
| The checked image is missing or has changed | Re-run all the jobs. |
| This version is already published from another commit | Publish a release with a new version. |
| A rule about the tag, its commit, the prerelease box or the Compose file | This attempt published nothing, and running it again won't help. Fix what the message names. Then delete the refused release and its tag, and publish it again from `main`. If an earlier attempt may have published that version, use a new one instead. |

## Python tests

After the build, you can run all the Python tests again from the main folder. This doesn't
run the web tests.

```sh
make test
```

The tests run in four processes at once. If one fails with "Different tests were
collected", a test's name changes from run to run, for example because it includes the
current time. Give that test a fixed `id`.

The tests that need PostgreSQL are skipped unless you set `TEST_DATABASE_URL`. They cover
sign-in, migrations, shared database access, the household profile, Pay and Spending. GitHub runs them
for each pull request. To run them yourself, start Docker, then run these commands in the
main folder:

```sh
docker run --detach --rm --name wellspent-test-db \
  --publish 127.0.0.1:55432:5432 \
  --env POSTGRES_HOST_AUTH_METHOD=trust postgres:18
docker exec wellspent-test-db sh -c \
  'until pg_isready --quiet --host localhost; do sleep 1; done'
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres make test
docker stop wellspent-test-db
```

These start an empty database, wait until it's ready, run the tests, then delete it. The
database has no password, so its port is open only to your own computer. Before Docker
Engine 28, others on your local network could still reach it, so use 28 or later. Docker
Desktop has its own version number, so run `docker version` and look for the Engine
version under Server.

You can use another PostgreSQL database instead. Choose one you don't mind losing, with a
user that can create databases. The tests make their own, named `wellspent_test_` and a
random code, and delete them at the end. If the tests are killed, some can be left behind.

If that user has a password, put it in the address, as in
`postgresql://user:password@host:5432/name`. Encode any special characters in it, such as
`%40` for `@`. The API tests move it to a private temporary file before they start, so that a
failing test doesn't print it.

### Add a test that uses the database

Use the `database_url` fixture in `src/api/conftest.py`. It gives each test its own
database with every migration already applied, by copying one that was migrated at the
start. That takes a fraction of the time that running the migrations does.

To test a migration, use `empty_database_url` and run the migrations in the test. Don't
connect to `TEST_DATABASE_URL` itself, because every test would share it.

## Web app

The web app uses Vue, Tailwind CSS and shadcn-vue components, which are in
`src/web/src/components/ui/`. To test and build only the web app, start in the main folder
and run:

```sh
cd src/web
npm ci
npm run test:run
npm run build
```

### Add a component

The tool that adds shadcn-vue components isn't installed with the project. Run it in
`src/web`, with the component's name in place of `<component>`:

```sh
npx shadcn-vue@latest add <component>
```

The tool also adds two lines near the top of `src/web/src/styles/style.css`. Remove both:

- The `@import` line for Google Fonts. The app doesn't use that font.
- The line that starts with `@custom-variant dark`. The app follows the device's light or
  dark setting, and a web test fails if this line is there.

Some components also add a package to `package.json` and `package-lock.json`. Those files
are guarded, so say in the pull request why the package is needed, its license and its
risks. If the component is part of a story, its approved design must list both files too.

If the new component is missing styles, `src/web/src/styles/shadcn-vue.css` may need
updating from a newer version of shadcn-vue. When you're done, run the web tests and build
again.

## Folders

| Folder | What's in it |
| --- | --- |
| `src/web/` | The web app, built with Vue 3 |
| `src/api/` | The API that the web app uses, built with FastAPI |
| `src/engine/` | The Python code for financial projections. It has no projections yet. It handles exact decimal amounts and works out ages, paydays and full pay. |
| `src/taxdata/` | Canadian tax data for each year. The files have no tax figures yet. |
| `tests/` | Reserved for tests of the whole app, or of several parts together. It has no tests yet. Most tests for the web app, API, engine and tax data are inside those parts' folders. |
| `deploy/` | The Docker Compose setup for a clone, the one for a published release, the scripts that start the app and update its database, with optional extras for local HTTPS, secret files and setting up the first administrator when you sign in through an identity provider |
| `deploy/tests/` | Checks of the deployment setup |
| `scripts/` | The build script, the steps that publish a release and their rehearsal, and checks of the code, its history and the running containers |
| `scripts/tests/` | Checks of the repository itself, and a few of the API, engine and tax data |
| `factory/` | The rules for how much approval a change needs, and the code that applies them and picks work for agents. The [factory guide](../factory/README.md) explains both. |

### Modules and features

The web app (`src/web/src/`) and the API (`src/api/app/`) each have these two folders:

- `modules/` has guarded code. The [factory guide](../factory/README.md) explains what that
  means and which changes need approval. In both apps this includes sign-in. In the API it
  also includes database access and migrations.
- `features/` has a separate folder for each feature.

To add a feature, create its folder and add it to a list. Screens go in the list in
`src/web/src/features/index.js`, and API routes go in the one in
`src/api/app/features/__init__.py`. A feature's API routes need a signed-in session.

A screen can open by itself when someone signs in. Its entry in the screen list needs a
`claimFirstOpen` function, which asks the API whether to open it. The household profile uses
this to open once for each account. The comment in `src/web/src/features/index.js` explains
how it works.

A feature reaches the database only through `run_query` from `app.modules.database`. Write
each value as `%s` in the statement, and pass the values separately. If a query fails, the
error doesn't include them.

Some code is outside both folders. That includes the shared web components and styles, and
the files that start each app, such as `src/web/src/main.js` and `src/api/app/main.py`.
