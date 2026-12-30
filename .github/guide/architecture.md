# Architecture and deployment

Read this when you change the build, deployment, proxy or the shared engine.

## Topology

Keep the approved BFF topology unless the owner explicitly approves a change:

- Nginx and FastAPI run together in one `app` container. Don't split them.
- The reverse proxy or the app's Compose-published port sends all traffic to that container.
- In it, Nginx serves the browser app at `/` and passes `/api/` traffic to FastAPI unchanged.
- Postgres and its migrations remain private.
- Do not publish the API directly to an untrusted network.
- Use one public origin for browser assets and API requests.

The default Compose port is `127.0.0.1:8000`. Public URL behavior is driven by
`PUBLIC_BASE_URL`; it must be an absolute HTTP(S) URL with an optional plain path prefix.

## External reverse proxy contract

Preserve these requirements for Traefik, Caddy, Nginx, or any other reverse proxy:

- Forward the entire request path unchanged. Do not strip a public path prefix before
  proxying to Wellspent.
- Preserve the public `Host` header, including non-default ports.
- Forward `$scheme`/forwarded-protocol information only through peers that are explicitly
  trusted.
- Sanitize `X-Forwarded-For`; do not accept arbitrary forwarding headers from untrusted peers.
- Set `FORWARDED_ALLOW_IPS` to actual trusted proxy source addresses or CIDRs, never `*`.
- Do not attach an external or untrusted proxy container to the private `data` network.

With a public prefix such as `/wellspent`, `/wellspent/api/health` must reach the FastAPI
health endpoint unchanged, and redirects must retain the HTTPS scheme and public prefix. Do
not model proxy behavior only in configuration; add or update proxy tests and perform an
end-to-end smoke check when changing this area.

## Project conventions

- Put projections and money formulas in `src/engine/`, with any calculation they use. A
  simple calculation that only one feature shows, such as an age, stays in that feature's API
  folder until a projection needs it, then moves to the engine. Never repeat a calculation in
  the web app. Each calculation needs a [reference pack](../skills/reference-packs/SKILL.md).
- Use `Decimal` for monetary values. The engine rejects binary `float` inputs and rejects
  floats before they can enter Decimal calculations.
- Keep Canadian federal and provincial tax parameters versioned under
  `src/taxdata/<year>/`. Update the matching tests when adding a tax year or required data
  file.
- When you add a migration, add sample rows for its tables and columns to
  `src/api/app/modules/migrations/tests/test_migration_data.py`.
- Use the API's existing public base path handling and `/api/health`, `/api/ready`,
  `/health`, and `/ready` endpoint conventions when extending health behavior.
- Keep cross-component behavior covered in `tests/`; add focused tests for engine
  calculations, API/proxy behavior, repository layout, and Compose deployment contracts.
- Keep deployment documentation synchronized with Compose and proxy behavior.
- Sign-in is built but off by default. `AUTH_MODE` is `disabled` until it is set to `local`,
  `oidc` or `both`, and every API route except health and the sign-in routes is refused while
  it is off. Keep new routes private, and do not imply that HTTPS or a proxy alone makes the
  application safe for public exposure.

## Verifying deployment changes

At least run:

```sh
docker compose -f deploy/docker-compose.yml config --quiet
docker compose -p wellspent-check -f deploy/docker-compose.yml up --build
```

Name your own project with `-p` in every Compose command that starts or removes something,
such as `up`, `down`, `down -v` or `rm`. Without it, the command can replace or remove the
owner's own installation and its data. Where behavior crosses the reverse proxy or browser,
verify an actual HTTP request as well: the public origin, path prefix, health endpoints,
redirects, assets and API routes. The workspace Playwright MCP server in `.mcp.json` is for
browser checks.
