# wellspent

A self-hosted Canadian retirement planning application.

## Repository layout

- `src/web/` - Vue 3 browser application
- `src/api/` - FastAPI backend-for-frontend
- `src/engine/` - pure Python projection engine
- `src/taxdata/` - versioned Canadian tax parameter data
- `tests/` - end-to-end and cross-component tests
- `deploy/` - local and production deployment configuration
- `scripts/tests/` - repository checks
- `factory/` - rules for how much approval a change needs
- `deploy/tests/` - deployment checks

The browser app (`src/web/src/`) and the API (`src/api/app/`) are each split into:

- `modules/` - guarded code: sign-in, database access and migrations
- `features/` - everything else. A feature lives in its own folder and is added
  to the list in `features/index.js` or `features/__init__.py`. Its API routes
  need a signed-in session.

## Clean-clone build

Use Python 3.14 and Node 26 LTS, then run:

```sh
./scripts/build.sh
```

The build verifies the frontend, Python packages, tax data, tests, and deployment configuration.
Run all Python test suites with `make test`; the root `tests/` directory is
reserved for future end-to-end coverage.
PostgreSQL-backed sign-in and migration tests require `TEST_DATABASE_URL` pointing to
a disposable PostgreSQL database whose user can create schemas. Without it,
those tests are skipped; CI supplies a test database.

For Compose and reverse proxy setup, see [Deployment](deploy/README.md).

Changes to some folders need an approved plan. See the
[Factory guide](factory/README.md).

## Frontend development

The Vue frontend uses Tailwind CSS and shadcn-vue components in
`src/web/src/components/ui/`. Run its component tests and build with:

```sh
cd src/web
npm ci
npm run test:run
npm run build
```

The tool that adds components isn't installed with the project. To add one, run this
in `src/web`:

```sh
npx shadcn-vue@latest add <component>
```

Then check `src/web/src/styles/style.css`. The tool adds a Google Fonts link there.
Remove it, because the app doesn't use that font. If the new component is missing
styles, `src/web/src/styles/shadcn-vue.css` may need updating from a newer version of
shadcn-vue.

## License and disclaimer

wellspent is available under the [MIT License](LICENSE). Third-party code
included in this repository is listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) under its own licenses.

This is a personal project. It is not tax or financial advice.
