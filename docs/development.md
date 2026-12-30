# Development guide

This page explains how to build, test and change wellspent. To run it instead:

- To install the app, follow the [installation guide](install.md).
- To try it on your own computer, without a domain name or proxy, follow
  [Try it on your own computer](../deploy/README.md#try-it-on-your-own-computer).
- To set up a reverse proxy, see the
  [Reverse proxy contract](../deploy/README.md#reverse-proxy-contract).

Before you change anything, see [How work flows](../AGENTS.md#how-work-flows). It explains
the steps for each kind of change, and what the project's owner has to approve.

## Tools

You need:

- Python 3.14, available as `python3`
- Node 26 LTS, which includes `npm`
- Docker with Compose
- `git`, `make` and `openssl`

With an older Python, the build stops while installing packages. If that happens, install
Python 3.14 and delete the `.venv` folder before you try again.

With a different version of Node, the build shows a warning. The automated checks on
GitHub use Node 26, so they may give a different result.

## Build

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
   `deploy/docker-compose.release.yml` and in the installation guide, once the guide names one.
   A prerelease doesn't need this.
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
