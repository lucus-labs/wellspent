# Phase 0: detailed requirements

Phase 0 delivers a running skeleton, sign-in and five hand-checked answers. It contains no projection logic.

**Anything here that isn't built is background, not approved requirements.** The [exit checklist](#exit-checklist) shows what's missing. New work is agreed in an issue the owner approves, as [How work flows](../AGENTS.md#how-work-flows) describes.

## Repository and platform

| ID | Requirement | Accepted when |
| --- | --- | --- |
| PLT-1 | One repo with `src/web/`, `src/api/`, `src/engine/`, `src/taxdata/`, `tests/`, `deploy/` | Each builds from a clean clone |
| PLT-2 | Pin versions: Python 3.14, PostgreSQL 18 or later, [Node 26 LTS](https://dev.to/its2pawan/the-latest-nodejs-packages-worth-updating-in-december-2026-nlk), [Vue 3.5 and Vite 8.4](https://dev.to/digitechgenai/whats-new-in-front-end-december-2026-j9n) | Lock files committed |
| PLT-3 | Compose services: app, db. The app updates the database before it serves requests. | `docker compose up` yields healthy services |
| PLT-4 | Health and readiness endpoints; db has a persistent volume | Data survives a restart |
| PLT-5 | Runs behind a reverse proxy with configurable base URL and trusted proxy headers | Redirects use the public HTTPS URL |
| PLT-6 | Config through environment variables or secret files | No secrets in the repo; `.env.example` provided |
| PLT-7 | Alembic migrations | Upgrade and downgrade work on an empty database |
| PLT-8 | CI: lint, type check, tests, image build, dependency and secret scan | A failure blocks merge |
| PLT-9 | Engine has no web or database imports | A CI check enforces it |

## Sign-in and security

This is built, except for what the [exit checklist](#exit-checklist) says is missing. The FastAPI app is the backend for frontend (BFF): it handles configured local and/or OIDC authentication and serves the browser-facing API for Vue through the same origin. The reverse proxy routes Vue and API requests under that origin. The browser holds only an opaque session cookie; session state and provider tokens stay server-side. This is the backend-for-frontend pattern described in [RFC 10017](https://datatracker.ietf.org/doc/rfc10017/).

| ID | Requirement | Accepted when |
| --- | --- | --- |
| SEC-1 | Support administrator-configured local-only, OIDC-only, or both authentication modes. OIDC uses authorization code flow with PKCE and FastAPI as a confidential client. OIDC sign-in requests authentication no more than 30 seconds old (`max_age=30`) and requires a validated, signed `auth_time` claim. A claimed authentication time must be no more than 30 seconds old and no more than 30 seconds in the future; future timestamps are clamped to server current time for reauthentication accounting. Local users are administrator-provisioned; public registration and self-service email reset are out of scope. HTTPS is required, including for local sign-in, with Secure cookies and no insecure development bypass. | Startup rejects invalid mode/configuration combinations. Automated tests cover all three modes and reject missing, stale or excess-future `auth_time`; an actual authentik deployment proves OIDC interoperability |
| SEC-2 | Vue calls the FastAPI BFF through the same origin; the browser-facing API is not exposed on a separate origin | Browser requests use the app origin and reverse-proxy routing |
| SEC-3 | Session cookie is opaque and HttpOnly, Secure and SameSite; session state and provider tokens are stored server-side | No OIDC tokens or session data are exposed to browser scripts or stored in browser storage; the browser holds only the opaque cookie identifier |
| SEC-4 | Protect state-changing requests against CSRF | Automated tests show a request without valid CSRF protection is rejected |
| SEC-5 | Maintain one configured household with explicit account membership and authorization. Admit a previously authorized OIDC identity by stable `(issuer, subject)` or use only the approved verified-email rule for an existing authorized account. Recheck account status, membership and household authorization on every data request. Administrators create and disable local users, establish and verify matching emails, and approve explicit identity links. | Unlisted accounts, mismatches, inactive accounts and requests outside the authorized household are rejected. Authorization tests cover every route and use a genuine household-scoped endpoint |
| SEC-6 | Define and enforce both idle and absolute session expiry | Automated tests show idle and maximum-lifetime expiration reject the session |
| SEC-7 | Logout invalidates server-side session state and expires the browser cookie | The logged-out cookie cannot be used to access an authenticated route |
| SEC-8 | Every data API route requires an authenticated session and household authorization; only explicitly documented health/readiness and necessary authentication-flow routes are public | Automated tests cover route inventory and authorization requirements, including fail-closed behavior for future routes |
| SEC-9 | No SIN or bank account numbers stored; no financial values in logs | Schema and log review pass |
| SEC-10A | The database is private: only the app container, which runs the BFF and the database updates, shares a network with it. The BFF listens only inside that container, behind its Nginx. | Compose inspection and network tests confirm that the database publishes no port, and that the network an external proxy joins can reach neither the database nor the BFF's own port |
| SEC-10B | Encrypted backup and restore is moved to the independently prioritized feature specification in [`encrypted-backup-restore.md`](encrypted-backup-restore.md); it is not an acceptance requirement for Phase 0. | The standalone feature has unresolved destination/key decisions and explicit acceptance criteria, while Phase 0 remains limited to database isolation |

OIDC identity linking is deliberately strict:

- The stable identity key is `(issuer, subject)`, and one key may belong to at most one account.
- Automatic matching is an exception, not a general email lookup: a newly authenticated identity from the configured trusted issuer may be linked only when the provider supplies `email_verified=true`, the canonicalized email uniquely matches the administrator-verified email of an active, household-authorized account, and no account conflict exists.
- Missing or unverified email claims, ambiguous matches, inactive accounts, existing identities and provider/account conflicts require administrator resolution and never automatically merge accounts.
- Administrators establish and verify account matching emails; an IdP claim alone cannot create or change that trusted address. IdP email reassignment or provider verification mistakes can make automatic matching unsafe, so trustworthy provider verification policies are mandatory and this risk must be documented.
- Explicit linking keeps proof of identity control separate from approval: the person proves control of an issuer/subject, that proof remains unprivileged until an administrator approves the exact issuer/subject for the selected account, and the transaction is expiring and single-use.

Privileged administrator operations require recent authentication. Sensitive account, password, email-verification and linking operations have a five-minute reauthentication bound. OIDC authorization must provide a signed `auth_time` claim from the validated ID token and persist the validated authentication time in server-side session state. The deadline is derived from that persisted, clamped authentication time, never from session issuance time: session issuance must not extend the remaining reauthentication window. Future timestamps are accepted only within 30 seconds of server current time and are clamped to current time. Timestamps older than 30 seconds are rejected at sign-in. Local reauthentication is also required for sensitive operations under the same five-minute bound.

Local credentials do not add MFA in this phase. That creates a higher account-takeover risk than IdP-backed MFA and must be treated as a limitation: strong, maintained password hashing and throttling are required, while MFA remains at the identity provider for OIDC users. Administrators reset local passwords; users change their own. The product must disclose this local-MFA risk in deployment and sign-in documentation.

Initial administrator bootstrap is one-time and transactional. Local deployment may use a secure password CLI input. An OIDC-only deployment may use a mounted Docker secret containing configured issuer and subject, consumed once and never allowed to recreate or override an administrator after bootstrap. Operators must remove the mount/secret after confirmation.

## Data model

**Background, not approved requirements.** So far, the database has a basic household table, a household profile with the names and birth dates of one or two adults, and saved pay for each adult and year, and each household's spending categories with one typed total for each category and month. The database grows one story at a time: each story adds only the tables and columns it uses, and its design decides their shape. Use this list for ideas, not as a schema to build first.

Store facts about the household separately from scenario assumptions, so one change never rewrites history.

| Entity | Key fields |
| --- | --- |
| Household | Province, base year |
| Person | Birth date, years of Canadian residency, CPP history, contribution room |
| Account | Type, owner, balance, ACB, as-of date |
| Income and expense | Type, amount, owner, start and end age, indexing |
| Debt | Balance, rate, payment, frequency, renewal, linked property |
| Property | Use (home or rental), ownership %, value, ACB, land and building split, UCC, sale date |
| Rental line | Property, year, income or expense category, amount |
| Pension | Start date, pre and post 65 amounts, indexing, survivor % |
| Scenario | Assumptions and overrides only |

| ID | Requirement | Accepted when |
| --- | --- | --- |
| DAT-1 | Money and rates use decimal types, never floats | Schema and lint check pass |
| DAT-2 | Values record whether they are in today’s or future dollars | Required on every projected input |
| DAT-3 | Joint ownership as percentages that total 100 | Invalid splits are rejected |
| DAT-4 | Household export and import as JSON | Round trip is identical |

## Tax parameters

**Background, not approved requirements.** The 2026 and 2027 files exist but are empty. Each story adds only the values it uses.

| ID | Requirement | Accepted when |
| --- | --- | --- |
| TAX-1 | One versioned file per year and jurisdiction: federal and Alberta, 2026 and 2027 | Validates against a schema |
| TAX-2 | Covers brackets, credits, dividend rates, capital gains inclusion, CPP/CPP2, EI, OAS, GIS, CCB, Alberta benefits, registered account limits, RRIF/LIF factors, CCA class rates | Checklist complete |
| TAX-3 | Each value records its source URL and date checked against CRA or the government source | Missing source fails CI |
| TAX-4 | Rule for years past the last file: index by an assumed inflation rate, with per-item exceptions | Documented and tested on a sample |

## Reference households

**Background, not approved requirements.** None of these cases exist yet.

These are the answer key for Phase 1. Use made-up figures, so no real financial data lands in the repo.

| ID | Household | What it proves |
| --- | --- | --- |
| REF-1 | Single employee | Federal and Alberta tax, CPP, CPP2, EI |
| REF-2 | Working couple with a home | RRSP, TFSA, mortgage, child benefit, cash flow |
| REF-3 | Couple with a rental condo | Net rental income, interest, CCA on and off |
| REF-4 | Retired couple over 65 | CPP, OAS clawback, DB pension, RRIF minimum, pension splitting |
| REF-5 | Rental sale, then a death | Capital gain, CCA recapture, spousal rollover, estate tax |

| ID | Requirement | Accepted when |
| --- | --- | --- |
| REF-6 | Each case has inputs and expected line items for at least one tax year, as JSON or YAML | The engine test runner can load it |
| REF-7 | Calculate by hand from CRA forms, then cross-check with a second tool | Differences explained in writing |
| REF-8 | Set tolerance; I suggest $1 per tax line per year | Recorded in the test config |

## Exit checklist

- [ ] Stack starts with one command behind your proxy — Missing: startup with the deployment's reverse proxy has not been demonstrated.
- [ ] Configured local, OIDC, or both sign-in works and unlisted users are refused — Missing: OIDC tests use a test provider; interoperability with an actual authentik deployment has not been demonstrated.
- [x] Verified-email matching and explicit administrator linking work only under the required rules ([matching and linking tests](../src/api/app/modules/auth/tests/test_auth.py#L287), [identity rules](../src/api/app/modules/auth/auth.py#L264))
- [ ] One household authorizes every data route and session expiry/revocation is enforced — Missing: session expiry/revocation tests pass, and a test with two households covers the household profile ([two-household test](../src/api/app/features/household_profile/tests/test_routes.py#L178)), but no test like it covers the household and account routes.
- [x] Database isolation passes; encrypted backup/restore remains separately unimplemented ([network isolation check](../scripts/check_network_isolation.sh#L27), [backup status](encrypted-backup-restore.md#L3))
- [ ] 2026 and 2027 parameter files verified — Missing: both years' files are empty placeholders without sources or checked dates.
- [ ] Five reference cases signed off — Missing: there are no hand-checked reference cases, and owner sign-off is outstanding.
- [x] CI passing on the main branch ([latest main CI run](https://github.com/lucus-labs/wellspent/actions/runs/52206217391))

## Open decisions

- [ ] Git host and CI runner: Github, Actions
- [ ] Backup destination, key management and schedule: deferred to `encrypted-backup-restore.md`
- [ ] Component library for Vue? shadcn-vue, tailwind
