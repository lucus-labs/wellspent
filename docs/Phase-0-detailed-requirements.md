# Phase 0: detailed requirements

Phase 0 delivers a running skeleton, an agreed data model and five hand-checked answers. It contains no projection logic.

## Repository and platform

| ID | Requirement | Accepted when |
| --- | --- | --- |
| PLT-1 | One repo with `web/`, `api/`, `engine/`, `taxdata/`, `tests/`, `deploy/` | Each builds from a clean clone |
| PLT-2 | Pin versions: Python 3.14, PostgreSQL 18 or later, [Node 26 LTS](https://dev.to/its2pawan/the-latest-nodejs-packages-worth-updating-in-december-2026-nlk), [Vue 3.5 and Vite 8.4](https://dev.to/digitechgenai/whats-new-in-front-end-december-2026-j9n) | Lock files committed |
| PLT-3 | Compose services: web, api, db, one-off migration job | `docker compose up` yields healthy services |
| PLT-4 | Health and readiness endpoints; db has a persistent volume | Data survives a restart |
| PLT-5 | Runs behind a reverse proxy with configurable base URL and trusted proxy headers | Redirects use the public HTTPS URL |
| PLT-6 | Config through environment variables or secret files | No secrets in the repo; `.env.example` provided |
| PLT-7 | Alembic migrations | Upgrade and downgrade work on an empty database |
| PLT-8 | CI: lint, type check, tests, image build, dependency and secret scan | A failure blocks merge |
| PLT-9 | Engine has no web or database imports | A CI check enforces it |

## Sign-in and security

The existing FastAPI app is the backend for frontend (BFF): it handles OIDC and serves the browser-facing API for Vue through the same origin. The reverse proxy routes Vue and API requests under that origin. The browser holds only an opaque session cookie; session state and provider tokens stay server-side. This is the backend-for-frontend pattern described in [RFC 10017](https://datatracker.ietf.org/doc/rfc10017/).

| ID | Requirement | Accepted when |
| --- | --- | --- |
| SEC-1 | OIDC authorization code flow with PKCE, FastAPI as confidential client | Works with authentik; only issuer, client ID and secret change per provider |
| SEC-2 | Vue calls the FastAPI BFF through the same origin; the browser-facing API is not exposed on a separate origin | Browser requests use the app origin and reverse-proxy routing |
| SEC-3 | Session cookie is opaque and HttpOnly, Secure and SameSite; session state and provider tokens are stored server-side | No OIDC tokens or session data are exposed to browser scripts or stored in browser storage; the browser holds only the opaque cookie identifier |
| SEC-4 | Protect state-changing requests against CSRF | Automated tests show a request without valid CSRF protection is rejected |
| SEC-5 | Allow-list users or an IdP group and authorize access to the household on every data route | Unlisted accounts and requests outside the authorized household are rejected |
| SEC-6 | Define and enforce both idle and absolute session expiry | Automated tests show idle and maximum-lifetime expiration reject the session |
| SEC-7 | Logout invalidates server-side session state and expires the browser cookie | The logged-out cookie cannot be used to access an authenticated route |
| SEC-8 | Every data API route requires an authenticated session and household authorization; only documented health and OIDC flow routes are public | Automated tests cover every route and its authorization requirements |
| SEC-9 | No SIN or bank account numbers stored; no financial values in logs | Schema and log review pass |
| SEC-10 | Database not exposed outside the Compose network; encrypted backups | Restore test passes |

MFA stays in the identity provider.

## Data model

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

| ID | Requirement | Accepted when |
| --- | --- | --- |
| TAX-1 | One versioned file per year and jurisdiction: federal and Alberta, 2026 and 2027 | Validates against a schema |
| TAX-2 | Covers brackets, credits, dividend rates, capital gains inclusion, CPP/CPP2, EI, OAS, GIS, CCB, Alberta benefits, registered account limits, RRIF/LIF factors, CCA class rates | Checklist complete |
| TAX-3 | Each value records its source URL and date checked against CRA or the government source | Missing source fails CI |
| TAX-4 | Rule for years past the last file: index by an assumed inflation rate, with per-item exceptions | Documented and tested on a sample |

## Reference households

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

- [ ] Stack starts with one command behind your proxy
- [ ] Sign-in works and unlisted users are refused
- [ ] First migration creates the data model
- [ ] 2026 and 2027 parameter files verified
- [ ] Five reference cases signed off
- [ ] CI passing on the main branch

## Open decisions

- [ ] Git host and CI runner: Github, Actions
- [ ] Where do encrypted backups go?
- [ ] Component library for Vue? shadcn-vue, tailwind
