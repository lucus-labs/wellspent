# Phased project plan

Start with a thin budgeting slice, then build the retirement engine and prove it against hand-checked cases before adding planning UI, deeper tracking and optimization. Scope is your household, Alberta, English, with rentals early and the corporation module last.

**In the phases below, only checked items are built. The rest is background, not approved requirements.** It shows the direction and the order. What to build is agreed in a feature issue the owner approves, as [How work flows](../AGENTS.md#how-work-flows) describes.

**The database grows one story at a time.** Each story adds only the tables and columns it uses, so no phase adds the whole data model first.

| Phase | Delivers | Depends on |
| --- | --- | --- |
| 0. Design | Skeleton, sign-in, test cases | None |
| 1. Budgeting | Manual accounts, transaction imports, categories and monthly budget | 0 |
| 2. Engine MVP | Annual projection with tax, benefits and rental | 0 |
| 3. Planning UI | Scenarios, charts, success rate | 2 |
| 4. Tracking | Net worth, bills, portfolio and plan vs actual | 1, 2, 3 |
| 5. Optimizer | Ranked retirement strategies | 2, 3; 4 for allocation checkup |
| 6. Connectors | Optional bank sync | 1 |
| 7. Corporation | HoldCo/OpCo planning | 2, 5 |

The [RetireePlan research inventory](research/retireeplan-research.md) identifies possible
reference material, not approved requirements or verified calculations.

## Architecture

- **Web:** Vue 3 and Vite, shadcn-vue, Tailwind.
- **BFF and API:** FastAPI acts as the backend for frontend (BFF), with Pydantic models and Alembic migrations. One app container runs FastAPI beside Nginx, which serves Vue and forwards same-origin API requests to FastAPI; any compatible external reverse proxy can route requests to the app container.
- **Authentication:** FastAPI supports configurable local-only, OIDC-only, or both modes and performs OIDC sign-in through authentik or another provider. Local users are administrator-provisioned; local password MFA is not provided in Phase 0.
- **Identity linking:** A trusted OIDC issuer may auto-match a provider-verified email to one unique, administrator-verified email on an active household account. Ambiguous, unverified or conflicting identities require separate administrator-approved linking, which proves issuer/subject control before approval and never merges accounts.
- **Sessions:** FastAPI issues an opaque `HttpOnly`, `Secure`, `SameSite` session cookie. Session state and provider tokens stay server-side.
- **Request security:** Protect state-changing requests against CSRF. Recheck account status and enforce household authorization on every data route; expire sessions according to explicitly configured idle and absolute timeouts, and invalidate server-side state on logout or relevant account changes. Sensitive administrator operations require reauthentication within five minutes. OIDC operations persist validated `auth_time` in server session state and derive the deadline from it, not session issuance time; future timestamps are limited to 30 seconds of clock skew and clamped, while timestamps older than 30 seconds are rejected at sign-in.
- **Engine:** pure Python package with no web or database imports, so it can be tested alone.
- **Data:** Postgres; tax parameters as versioned files by year and province.
- **Deploy and sign-in:** Docker Compose behind a reverse proxy with HTTPS. You run a published image, or build one from a clone. Keep the database private and the API unpublished. Local sign-in and local MFA risk must be documented; OIDC MFA remains at the identity provider.

## Phase 0: Design and foundations

Outcome: a secure app that runs, and the correct answers agreed before writing calculations.

- [x] Repo layout: web, api, engine, tax data ([layout test](../scripts/tests/test_repository_layout.py#L36))
- [x] Compose stack with Postgres, one app container and health checks ([Compose for a clone](../deploy/docker-compose.yml#L1), [Compose for a published release](../deploy/docker-compose.release.yml), [latest main CI run](https://github.com/lucus-labs/wellspent/actions/runs/52206217391))
- [ ] Same-origin Vue-to-FastAPI BFF with configurable local-only, OIDC-only, or both sign-in — Missing: OIDC tests use a test provider; interoperability with an actual authentik deployment has not been demonstrated.
- [x] Verified-email auto-matching and separate administrator-approved OIDC linking ([matching and linking tests](../src/api/app/modules/auth/tests/test_auth.py#L287), [explicit-link test](../src/api/app/modules/auth/tests/test_auth.py#L449))
- [ ] One-household authorization rechecked on every data route — Missing: a test with two households covers the household profile ([two-household test](../src/api/app/features/household_profile/tests/test_routes.py#L178)), but no test like it covers the household and account routes.
- [x] Opaque server-backed session cookie, CSRF protection, configured expiry, and logout invalidation ([session tests](../src/api/app/modules/auth/tests/test_auth.py#L138), [expiry test](../src/api/app/modules/auth/tests/test_auth.py#L224))
- [x] Private database network isolation; no Phase 0 backup implementation ([network isolation check](../scripts/check_network_isolation.sh#L27), [backup status](encrypted-backup-restore.md#L3))
- [ ] Tax parameter schema and 2026/2027 federal and Alberta files, verified against CRA — Missing: the 2026/2027 files are empty placeholders with no source or checked date, and schema/CRA verification is absent.
- [ ] 5 reference households calculated by hand, including one with a rental — Missing: there are no hand-checked reference cases; owner sign-off is still needed.

**Done when:** the stack starts with one command, the configured sign-in modes pass their acceptance checks, household authorization is enforced, database isolation is verified, and the reference cases are signed off. Encrypted backup/restore remains a separate, unscheduled feature with a specification at [`docs/encrypted-backup-restore.md`](encrypted-backup-restore.md).

## Phase 1: Budgeting

Outcome: maintain a monthly budget from manually managed accounts and imported transactions, independently of retirement planning.

- [ ] Manual accounts
- [ ] CSV/OFX transaction import with duplicate detection
- [ ] Transaction categories and monthly budget

The [import and spending research](research/retireeplan-research.md#import-and-budget) is
reference material; its account snapshot matching is not transaction duplicate detection,
and it does not establish a monthly budget implementation.

**Done when:** one month of imported transactions can be categorized and compared with a monthly budget without duplicate transactions.

## Phase 2: Engine MVP and rental property

Outcome: an accurate year-by-year projection.

- [ ] Household profile, income and spending phases by age
- [ ] RRSP/RRIF, TFSA, FHSA, non-registered with ACB, LIRA/LIF, workplace plans
- [ ] Contribution room, RRIF/LIF minimums and maximums
- [ ] Debts and mortgages, including renewal rate
- [ ] Federal and Alberta tax, CPP/CPP2, EI, OAS, GIS, CCB and Alberta benefits
- [ ] DB pensions and pension splitting
- [ ] Rental property: ownership share, income, expenses, mortgage interest, optional CCA, recapture, sale and capital gain
- [ ] Return, inflation and fee assumptions
- [ ] Estate tax and spousal rollover
- [ ] Basic input screens and projection table

See the research on [Canadian rules](research/retireeplan-research.md#canadian-rules),
[cash flow](research/retireeplan-research.md#cash-flow-and-strategies) and
[rental property](research/retireeplan-research.md#property-and-simulation).

**Done when:** tax, balances and rental cash flow match the reference cases within a tolerance you set in phase 0.

## Phase 3: Planning UI and scenarios

Outcome: compare retirement choices without editing data by hand.

- [ ] Guided input flow that shows only relevant fields
- [ ] Copy, lock and compare scenarios
- [ ] Per-year overrides
- [ ] Home purchase, sale and downsize events
- [ ] Charts for spending, income, net worth and cash flow Sankey
- [ ] Historical success rate and Monte Carlo
- [ ] Lifetime tax, benefits, fees, estate and percent funded
- [ ] Today’s or future dollars toggle

See the research on [property and simulation](research/retireeplan-research.md#property-and-simulation).

**Done when:** two retirement ages compare side by side with charts and lifetime totals.

## Phase 4: Tracking and portfolio

Outcome: keep the plan fed with real data.

- [ ] Net worth history and plan vs actual
- [ ] Transaction tags and bills
- [ ] Holdings, prices, allocation and fee analyzer (pick a price data source)
- [ ] Debt payoff plan and emergency fund
- [ ] RESP planner
- [ ] Rental metrics: cash flow, cap rate, cash-on-cash
- [ ] Action items, reports and document storage
- [ ] Encrypted backup/restore integration only after the separately prioritized feature spec is scheduled

**Done when:** one month of real data reconciles to your statements. A backup/restore milestone will be defined separately rather than inferred from this phase.

## Phase 5: Strategy optimizer

Outcome: rank retirement strategies by after-tax outcome.

- [ ] Contribution and withdrawal order across RRSP, TFSA and non-registered
- [ ] RRSP meltdown targets and RRIF conversion timing
- [ ] CPP and OAS start ages, GIS maximization, income splitting
- [ ] Spending levels, cash wedge and survivor scenarios
- [ ] Rental keep vs sell timing
- [ ] Target allocation checkup

See the [retirement strategy research](research/retireeplan-research.md#cash-flow-and-strategies).

**Done when:** strategies are ranked by after-tax estate, lifetime spending and success rate, and any result can be saved as a scenario.

## Phase 6: Bank connectors (optional)

Outcome: cut manual imports if they become a chore.

- [ ] Plug-in connector interface
- [ ] Check what a personal app can access from aggregators and at what cost
- [ ] Encrypted token storage and sync error handling

**Done when:** one institution syncs reliably, with CSV/OFX still working as the fallback.

## Phase 7: Corporation module

Outcome: model a corporation alongside the household.

- [ ] HoldCo/OpCo setup, corporate assets, debts, income and expenses
- [ ] Salary vs dividend scenarios
- [ ] CDA, RDTOH and GRIP balances
- [ ] Corporate life insurance, wind-up and share sale

**Done when:** salary and dividend scenarios match hand-checked corporate test cases.
