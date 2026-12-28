# Development guide

This page explains how to build, test and change wellspent. To start the app, see
[Deployment](../deploy/README.md).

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
- checks that the engine doesn't use web or database packages, and that features use only
  what modules share
- runs the Python tests, which include checking that each tax data file loads with the
  right year and place
- checks the Docker Compose file

## Python tests

After the build, you can run all the Python tests again from the main folder. This doesn't
run the web tests.

```sh
make test
```

The sign-in and migration tests that need PostgreSQL are skipped unless you set
`TEST_DATABASE_URL`. GitHub runs them for each pull request. To run them yourself, start
Docker, then run these commands in the main folder:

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
database has no password, but it accepts connections only from your computer.

You can use another PostgreSQL database instead. Choose one you don't mind losing, with a
user that can create schemas.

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

Some components also add a package to `package.json` and `package-lock.json`.

If the new component is missing styles, `src/web/src/styles/shadcn-vue.css` may need
updating from a newer version of shadcn-vue. When you're done, run the web tests and build
again.

## Folders

| Folder | What's in it |
| --- | --- |
| `src/web/` | The web app, built with Vue 3 |
| `src/api/` | The API that the web app uses, built with FastAPI |
| `src/engine/` | The Python code for financial projections. It has no projections yet, only a function that stores money as exact decimal amounts. |
| `src/taxdata/` | Canadian tax data for each year. The files have no tax figures yet. |
| `tests/` | Reserved for tests of the whole app, or of several parts together. It has no tests yet. The other tests are near the code they check. |
| `deploy/` | The main Docker Compose setup, with optional extras for local HTTPS, secret files and creating the first administrator |
| `deploy/tests/` | Checks of the deployment setup |
| `scripts/` | The build script and checks of the code |
| `scripts/tests/` | Checks of the repository itself |
| `factory/` | The rules for how much approval a change needs, explained in the [factory guide](../factory/README.md) |

### Modules and features

The web app (`src/web/src/`) and the API (`src/api/app/`) each have these two folders:

- `modules/` has guarded code, which the [factory guide](../factory/README.md) explains.
  In both apps that includes sign-in. In the API it also includes database access and
  migrations.
- `features/` has a separate folder for each feature.

To add a feature, create its folder and add it to a list. Screens go in the list in
`src/web/src/features/index.js`, and API routes go in the one in
`src/api/app/features/__init__.py`. A feature's API routes need a signed-in session.

Some code is outside both folders. That includes the shared web components and styles, and
the files that start each app, such as `src/web/src/main.js` and `src/api/app/main.py`.
