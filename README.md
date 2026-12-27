# wellspent

A self-hosted Canadian retirement planning application.

## Repository layout

- `web/` - Vue 3 browser application
- `api/` - FastAPI backend-for-frontend
- `engine/` - pure Python projection engine
- `taxdata/` - versioned Canadian tax parameter data
- `tests/` - cross-component acceptance and integration tests
- `deploy/` - local and production deployment configuration

## Clean-clone build

Use Python 3.14 and Node 26 LTS, then run:

```sh
./scripts/build.sh
```

The build verifies the frontend, Python packages, tax data, tests, and deployment configuration.
PostgreSQL-backed authentication tests require `TEST_DATABASE_URL` pointing to
a disposable PostgreSQL database whose user can create schemas. Without it,
those tests are skipped; CI supplies a test database.

For Compose and reverse proxy setup, see [Deployment](deploy/README.md).

For the bounded autonomous-work mission and its controls, see
[Software factory](docs/software-factory.md).

## Frontend development

The Vue frontend uses Tailwind CSS and shadcn-vue components in
`web/src/components/ui/`. Run its component tests and build with:

```sh
cd web
npm ci
npm run test:run
npm run build
```
