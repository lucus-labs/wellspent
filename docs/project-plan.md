# Wellspent project plan

Build useful day-to-day spending tools first, then add Canadian retirement planning. The
initial scope is one Alberta household, in English, with rental property planning before
the optional corporation module.

This is a roadmap of ideas, not approval to build them. Requirements live in owner-filed
feature issues; each feature must be approved before design or implementation. See
[how work flows](../AGENTS.md#how-work-flows). The database grows one story at a time.

## Roadmap

| Order | Area | Delivers |
|---|---|---|
| 0 | Foundation | Secure, self-hosted app and same-origin FastAPI BFF. See [Phase 0](Phase-0-detailed-requirements.md). |
| 1 | Accounts | Add and maintain manual accounts; group them by purpose. |
| 2 | Transactions | Import and manage transactions; support recurring bills and scheduled transactions. |
| 3 | Planning | Set monthly budgets, compare budget with actual spending, and track goals. |
| 4 | Retirement plan | Enter household and retirement details; produce an annual, tax-aware projection, including rental property. |
| 5 | Scenarios and strategies | Compare retirement choices, then add simulation and strategy analysis as separate features. |
| 6 | Optional connections | Consider bank connectors only if manual accounts and imports are not enough. |
| 7 | Corporation | Add corporate planning last. |

The [feature map](feature-breakdown.md) lists possible slices within each area. It is a
catalog for discussion, not a set of fixed acceptance criteria.

## Constraints that apply throughout

- Preserve the BFF topology: Nginx and FastAPI share one `app` container; the browser uses
  the same origin; `/api/` is passed through unchanged; Postgres stays private.
- Sign-in is disabled by default. Keep new routes private and enforce the configured
  household authorization.
- Keep projections and shared money formulas in the pure-Python `src/engine/` package,
  using `Decimal`. Keep tax data versioned by year in `src/taxdata/<year>/`.
- Verify calculations against official sources and independently hand-calculated
  reference packs. See the [RetireePlan research inventory](research/retireeplan-research.md)
  for the owner's candidate-specific source decisions and the porting cautions.
- Use MoneyMatter as a product and implementation-behavior reference for spending features,
  not as code to copy or a backend architecture to adopt. Its implementation differs from
  Wellspent's stack; see [MoneyMatter research](research/moneymatter-research.md).
- Keep all sample data fictional. Do not put real financial details in this public
  repository.

## Stack

- Vue 3 and Vite frontend.
- FastAPI backend-for-frontend, with Nginx serving the app in the same container.
- Pure-Python calculation engine, separate from the web and database layers.
- Postgres with Alembic migrations; Docker Compose behind a compatible HTTPS reverse proxy.
