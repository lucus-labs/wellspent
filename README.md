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

For Compose and reverse proxy setup, see [Deployment](deploy/README.md).
