# Phase 0: secure foundation

Phase 0 provides the secure, runnable base for Wellspent. It has no retirement projections
or day-to-day spending features. The product roadmap is in [project-plan.md](project-plan.md);
its feature ideas are not approved requirements.

Work on new features still follows [the repository workflow](../AGENTS.md#how-work-flows):
an owner-filed, approved feature issue comes before design and stories.

## What Phase 0 establishes

- One repository with `src/web/`, `src/api/`, `src/engine/`, `src/taxdata/`, tests and
  deployment files. Use the versions pinned by `.python-version`, `.nvmrc` and lock files.
- Vue is served by Nginx in the same `app` container as FastAPI. The browser calls the BFF
  through the same origin; Nginx passes `/api/` unchanged. Configure the public base URL
  and trusted proxy headers. Do not publish FastAPI or Postgres: the external proxy reaches
  Nginx, and only the app container connects to the private database.
- Keep health/readiness endpoints and persistent database storage. Apply Alembic migrations
  before serving requests; verify upgrade and downgrade on an empty database.
- Configuration comes from environment variables or secret files. Never commit secrets.
- CI checks lint, types, tests, the app image, dependencies and secrets; failures block
  merge.
- The engine has no web or database imports. New data and calculations are introduced only
  by approved stories, not by pre-building a complete future schema.

## Authentication and access requirements

- Administrators configure local-only, OIDC-only, or both sign-in modes. OIDC uses
  authorization code with PKCE and FastAPI as a confidential client. Require HTTPS.
  OIDC sign-in requests `max_age=30` and accepts only a validated, signed `auth_time` no
  more than 30 seconds old or more than 30 seconds in the future; clamp an accepted future
  time to server time. Local users are administrator-provisioned; users change their own
  passwords and administrators reset them. Public registration and self-service email
  reset are out of scope.
- One configured household has explicit account membership and authorization. Recheck
  account status, membership and household access on every data request. Keep every data
  route private; only documented health/readiness and necessary authentication-flow routes
  may be public.
- OIDC identity is keyed by stable `(issuer, subject)`. Automatic matching is allowed only
  when `email_verified=true` and the canonicalized email uniquely matches an active,
  authorized account's administrator-verified email, with no identity/account conflict.
  Missing, unverified, ambiguous or conflicting identities require administrator
  resolution. Explicit linking proves control first, remains unprivileged until an
  administrator approves the exact issuer/subject for the selected account, and is
  expiring and single-use.
- The browser holds only an opaque `HttpOnly`, `Secure`, `SameSite` session cookie. Session
  state and provider tokens stay server-side. Protect state-changing requests against CSRF;
  enforce idle and absolute expiry; invalidate server-side state on logout.
- Sensitive account, password, email-verification and identity-linking operations require
  reauthentication within five minutes. OIDC reauthentication uses the persisted,
  validated, clamped `auth_time`, not session issuance time. Local reauthentication follows
  the same limit.
- Local credentials do not provide MFA. Require strong password hashing and throttling, and
  document that local-MFA risk; OIDC users rely on their identity provider's MFA.
- Administrator bootstrap is one-time and transactional; it cannot recreate or override an
  administrator after bootstrap. Local bootstrap accepts secure CLI input. OIDC-only
  bootstrap uses a mounted issuer/subject secret once; remove it after confirmation.
- Do not store SINs or bank account numbers, and do not put financial values in logs.

## Current exit checks

- [x] Repository layout builds from a clean clone.
- [x] Database network isolation is checked; the database is not published.
- [ ] Demonstrate the stack behind the deployment's external reverse proxy, including real
  HTTP checks for the public origin, path prefix, health endpoints, redirects, assets and
  API routes.
- [ ] Demonstrate OIDC interoperability with a real authentik deployment; current OIDC tests
  use a test provider.
- [ ] Cover household authorization for every data route. Existing two-household coverage
  includes the household profile, but not every household/account route.
- [ ] Complete the remaining session expiry/revocation checks.

Encrypted backup/restore is a separate feature, not a Phase 0 exit requirement. Its
destination, key management and schedule remain undecided in
[encrypted-backup-restore.md](encrypted-backup-restore.md).

## Rules for later financial features

- Keep money and rates in decimal types. Put projections and shared money formulas in
  `src/engine/`, never in the web app. Keep year-specific tax data in `src/taxdata/<year>/`.
- Verify every tax or benefit rule against the applicable official source, record its URL
  and check date, and provide a reference pack with independently hand-calculated expected
  results. Upstream code and tests are not proof of correctness.
- Before the first retirement calculation is built, prepare made-up Alberta reference
  households and obtain owner sign-off on the independently hand-checked results.
- Use made-up people and amounts in repository examples and tests. Never add real financial
  details.
- Add only the saved data a story needs. Keep household facts separate from scenario
  assumptions.
- Before porting a RetireePlan calculation, start from the pinned source commit in the
  [research inventory](research/retireeplan-research.md), translate it to Python and
  `Decimal`, and independently verify the rule and expected values. The inventory records
  the owner's source-use decisions; a decision does not approve a feature.
