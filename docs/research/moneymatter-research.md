# MoneyMatter repository research

**Research snapshot:** 2026-12-26. Primary-source review of `letehaha/moneymatter` at development branch commit [`07e80445b45844d894140c313a60a4ebb43df28d`](https://github.com/letehaha/moneymatter/commit/07e80445b45844d894140c313a60a4ebb43df28d).

## Bottom line

**Fork viability: viable as a tracking application foundation, not viable as the basis for the planned Canadian retirement projection engine.**

MoneyMatter provides substantial overlap with the project’s tracking and UI phases: accounts and transactions, budgets, imports, investments, loans, net worth, real-asset tracking, household sharing, Docker self-hosting, Postgres, and a mature test/CI setup. It does **not** implement the core planned engine: versioned Canadian tax parameters, federal/Alberta tax calculations, CPP/OAS/GIS/benefit calculations, RRSP/TFSA/RRIF/LIF modeling, rental CCA/recapture, estate/spousal rollover, Monte Carlo/success simulation, or retirement strategy optimization.

The repository is written primarily in TypeScript/JavaScript on Node/Express/Sequelize, while the local plan specifies a pure-Python engine and FastAPI/Vue BFF architecture ([project-plan.md lines 12-31](project-plan.md#L12-L31), [Phase-0-detailed-requirements.md lines 5-17](Phase-0-detailed-requirements.md#L5-L17)). A fork would therefore require a large architectural addition and substantial feature adaptation, even where the tracking data model is reusable. I recommend **fork only to reuse tracking groundwork** (after a deeper maintenance/license review), or start the planned engine separately and integrate tracking later. I do not recommend transplanting the entire MoneyMatter codebase under the assumption that its FIRE planner substitutes for the Canadian projection engine.

## Evidence and scope

### Local plan

Confirmed requirements and target scope:

- Build and prove a pure projection engine before UI polish; self-host for one Alberta household in English, with rental support early and corporation last ([project-plan.md lines 1-31](project-plan.md#L1-L31), [feature-breakdown.md lines 1-7](feature-breakdown.md#L1-L7)).
- The stack is Vue 3/Vite, FastAPI BFF, Pydantic/Alembic/Postgres, Docker Compose, and OIDC with server-backed cookies ([project-plan.md lines 12-31](project-plan.md#L12-L31)).
- Engine MVP must cover annual tax/benefits, retirement accounts, debts, pensions, rentals/sale, estate/spousal rollover and basic projection input/output ([project-plan.md lines 33-48](project-plan.md#L33-L48)).
- Phase 2 adds scenario copies/locks/comparison, per-year overrides, home events, charts, Monte Carlo/historical success, lifetime totals and today/future-dollar selection ([project-plan.md lines 50-63](project-plan.md#L50-L63)).
- Tracking includes CSV/OFX, net worth, budget/transactions, holdings/allocation/fees, debt payoff, RESP, rental metrics and backups ([project-plan.md lines 65-78](project-plan.md#L65-L78)).
- Phase 4 and Phase 6 are strategy optimization and the corporation module ([project-plan.md lines 80-96](project-plan.md#L80-L96)).
- Phase 0 requires the repository layout, decimal money, tax parameter files for 2026/2027, and five hand-checked reference households ([Phase-0-detailed-requirements.md lines 1-106](Phase-0-detailed-requirements.md#L1-L106)).

### MoneyMatter primary sources

Confirmed from upstream:

- Product/feature summary and self-host/tech-stack summary: [README.md](https://github.com/letehaha/moneymatter/blob/dev/README.md)
- Repository metadata and dev branch: [GitHub repository](https://github.com/letehaha/moneymatter), [`07e80445`](https://github.com/letehaha/moneymatter/tree/07e80445b45844d894140c313a60a4ebb43df28d)
- Monorepo workspaces and scripts: [`package.json`](https://github.com/letehaha/moneymatter/blob/dev/package.json), [`packages/backend/package.json`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/package.json), [`packages/frontend/package.json`](https://github.com/letehaha/moneymatter/blob/dev/packages/frontend/package.json)
- Express route registration: [`packages/backend/src/setup-routes.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/setup-routes.ts)
- Vue route/screen registration: [`packages/frontend/src/routes/index.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/frontend/src/routes/index.ts)
- Postgres/Sequelize schema and migrations: [`packages/backend/src/models/`](https://github.com/letehaha/moneymatter/tree/dev/packages/backend/src/models), [`packages/backend/src/migrations/`](https://github.com/letehaha/moneymatter/tree/dev/packages/backend/src/migrations)
- Docker single-origin self-host stack: [`self-hosting/docker-compose.yml`](https://github.com/letehaha/moneymatter/blob/dev/self-hosting/docker-compose.yml)
- Authentication configuration: [`packages/backend/src/config/auth.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/config/auth.ts), [`packages/backend/src/config/oidc.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/config/oidc.ts)
- Household sharing: [`packages/backend/src/routes/share.route.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/routes/share.route.ts), [`packages/backend/src/migrations/20260514000000-extend-resource-types-household.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/migrations/20260514000000-extend-resource-types-household.ts)
- Decimal money migration: [`packages/backend/src/migrations/20261115100000-money-columns-to-decimal.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/backend/src/migrations/20261115100000-money-columns-to-decimal.ts)
- Tests and CI: [`packages/backend/src/tests/`](https://github.com/letehaha/moneymatter/tree/dev/packages/backend/src/tests), [`packages/frontend/e2e/`](https://github.com/letehaha/moneymatter/tree/dev/packages/frontend/e2e), [`.github/workflows/check-source-code.yml`](https://github.com/letehaha/moneymatter/blob/dev/.github/workflows/check-source-code.yml)
- License: [`LICENSE`](https://github.com/letehaha/moneymatter/blob/dev/LICENSE), [`LICENSING.md`](https://github.com/letehaha/moneymatter/blob/dev/LICENSING.md)
- FIRE planner: [`packages/docs/src/content/docs/stats/fire-planner.mdx`](https://github.com/letehaha/moneymatter/blob/dev/packages/docs/src/content/docs/stats/fire-planner.mdx), [`packages/frontend/src/composable/fire/build-fire-plan.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/frontend/src/composable/fire/build-fire-plan.ts), [`packages/frontend/src/composable/fire/fire-math.ts`](https://github.com/letehaha/moneymatter/blob/dev/packages/frontend/src/composable/fire/fire-math.ts)
- Real-estate tracking: [`packages/docs/src/content/docs/accounts/real-estate-and-valuables.mdx`](https://github.com/letehaha/moneymatter/blob/dev/packages/docs/src/content/docs/accounts/real-estate-and-valuables.mdx)

## Precise overlap

| Area | Confirmed overlap | Limits relative to local plan |
|---|---|---|
| Accounts and net worth | Manual/synced accounts, currencies, balances, investments, vehicles, ventures and real assets; route and model inventory confirms tracking breadth. | No Canadian household/projection entities for people, pensions, contribution rooms or tax scenarios. |
| Transactions and cash flow | Categories, payees, tags, splits, refunds/transfers, automation, subscriptions, bills and reports are implemented. | Useful source data, but not an engine input model or annual projection ledger. |
| Budgeting | Budget plans, trackers, goals and debt payoff/loans are in routes and models. | No tax-aware spending phases or retirement-goal scenario system. |
| Imports/exports | CSV, OFX/QFX, YNAB, Wallet, Microsoft Money, AI statement parsing, JSON/CSV/XLSX export and backup/restore. | More complete than the plan’s tracking requirements, but no stated Canadian tax-file round trip. |
| Investments | Portfolios, holdings, securities, crypto, prices and allocation/analytics. | No RRSP/RRIF/TFSA/FHSA/LIRA/LIF account semantics or contribution-room logic. |
| Loans and property | Loans, linked assets/vehicles, manual real-estate values and purchase details. | Property is value-tracking, not rental projections, CCA, ACB, recapture or sale-gain modeling. |
| Household sharing | The sharing route authenticates sessions and supports household resource sharing; DB migration extends resource types to `household` and constrains read/write permissions. | It is account-sharing RBAC, not a complete household data model or proof of per-route authorization equivalent to the plan. |
| Auth and security | Better-auth supports password, social providers, passkeys, TOTP, email, OIDC plugins, database-backed sessions and encrypted credentials. OIDC accepts issuer/client ID/secret. | It is not the stated confidential FastAPI OIDC BFF or custom PKCE/opaque-cookie architecture. Session expiry is shown as 7 days in upstream source, but idle/absolute and CSRF behavior were not exhaustively verified here. |
| Self-host deployment | Docker Compose exposes one host entrypoint, internally proxies `/api` to the backend, uses Postgres/Redis, and has persistent volumes and health checks. | Stack is Node/Express/Sequelize/Postgres/Redis, not the Python/FastAPI/Alembic layout and not explicitly Postgres 18. |
| Decimal money | A migration explicitly converts listed monetary columns from cents/BIGINT to `NUMERIC(36,18)`, with a lossy downgrade warning. | The plan says every money/rate use decimal types and every projected input has dollars-in-today-or-future metadata; upstream source alone does not confirm those two plan invariants. |
| FIRE and planning | A frontend FIRE planner derives spending/contribution from cash flow, supports custom/market returns, withdrawal rate, Lean/Regular/Fat/Barista/Coast targets, a 50-year monthly simulation and charts. | Confirmed as a US/global, real-rate withdrawal planner. It has no Canadian tax, account-type, benefit, scenario, or Monte Carlo model. A five-FIRE implementation is overlap only in broad retirement intent. |
| Testing and CI | CI runs frontend/backend lint, unit/e2e tests, typecheck, Knip, Docker image build and smoke tests. The tree contains backend test and 62 frontend E2E files. | This confirms engineering maturity, not that tax, rental or estate reference cases exist. |

## Gaps against the project plan

### Confirmed absent or no evidence

The upstream README and source-tree search found no matching implementations or file names for RRSP, RRIF, TFSA, CPP, OAS, GIS, pension splitting, CCA, rental property, corporate planning, scenario, tax, or Monte Carlo. Confirmation caveat: a generic name may hide implementation, but no primary README, route, model, migration or docs section was found for these features.

Specific gaps:

- **Canadian tax/benefit engine:** no versioned federal/Alberta parameter schema or 2026/2027 parameter files, tax brackets/credits, CPP/CPP2/EI/OAS/GIS/CCB, RRSP/TFSA/FHSA room, or death/spousal tax logic.
- **Rental engine:** no rental ownership shares, mortgage-interest rules, CCA, recapture, ACB/capital-gain sale or death logic. Real-estate tracking is valuation-only.
- **Projection/scenarios:** no annual account-by-age projection, per-year override ledger, copy/lock/compare scenarios or lifetime-tax/benefit/fee/estate totals.
- **Risk and optimization:** no Monte Carlo or historical-success engine, strategy ranker, CPP/OAS timing optimizer, withdrawal-order optimizer or tax-bracket/RRSP-meltdown optimizer.
- **Corporation:** no HoldCo/OpCo, CDA/RDTOH/GRIP, salary/dividend or corporate insurance/share-sale planning.
- **Architecture:** no pure-Python engine, FastAPI BFF, Pydantic data model, Alembic, or taxdata package. A fork would need separate engine work or major cross-language integration.
- **Phase 0 artifacts:** no evidence of the local plan’s five hand-calculated Alberta reference households or an engine test runner loading expected line items.

### Partial overlap

- FIRE/retirement estimation exists, but it is a simple net-worth-withdrawal projection. It does not provide the local plan’s tax-aware annual engine.
- Real-estate and vehicles have purchase/valuation/debt capabilities, but not Canadian rental tax accounting.
- The account-sharing and RBAC implementation can inform household authorization, but it may need redesign or validation against the plan’s allow-list and every-data-route requirements.
- Imports, net worth and bank sync are strong seed functionality for later tracking phases.

## Fork viability

### Advantages

- Broad existing tracking implementation rather than a greenfield tracker.
- Mature self-hosted Docker experience with an explicit same-origin frontend/API proxy.
- Multiple established auth methods and household sharing.
- Decimal money migration and extensive migrations indicate active schema evolution.
- CI, unit/e2E, lint/typecheck and Docker smoke tests.
- AGPL-3.0 code is available for modification and redistribution.

### Costs and risks

- **Core feature mismatch:** the main local plan deliverable is a Canadian tax/projection engine, not a generic transaction tracker. There is no substantial upstream implementation to reuse for that deliverable.
- **Architecture replacement:** Node/Express/Sequelize/Redis is materially different from the target Python/FastAPI/Alembic engine and BFF. The fork can be split around the upstream tracking monorepo, but adding the required architecture creates integration and maintenance costs.
- **Canadian correctness:** real-estate and FIRE features are generic or US/global. None should be treated as Canadian tax logic without independent implementation and hand-checked tests.
- **Product scope:** MoneyMatter has cloud billing, AI/MCP, currencies, generic imports and many features outside the local plan. A fork inherits this breadth and future upstream-change cost.
- **Data model divergence:** MoneyMatter migrations and models are transaction/account-centric. Replacing or layering a household/scenario/rules engine would require careful boundaries.
- **License:** AGPL-3.0 requires source disclosure for modified network-served versions and licenses derivative work appropriately. Upstream also describes pre-AGPL commits and contribution/CLA terms; legal review is appropriate before distribution or operational use ([LICENSING.md](https://github.com/letehaha/moneymatter/blob/dev/LICENSING.md)).
- **Maintenance:** upstream dev commit reviewed is 2026-12-26. The recommendation is tied to that snapshot, not future upstream changes.

### Recommendation

**Adopt as a conditional reference or partial tracking fork, not the primary retirement-engine implementation.**

Proceed with a fork only if the project explicitly chooses a TypeScript-first implementation and accepts that the retirement engine, tax rules, Canadian account types and scenario model must be built separately. Before a fork decision, run a costed spike that evaluates:

1. whether upstream household sharing and route authorization satisfy every planned route requirement;
2. whether MoneyMatter’s decimal and import schemas map cleanly to the local house/account model;
3. license/CLA/commercial constraints under the AGPL and current CLA; and
4. the maintenance cost of rebasing the broad upstream product versus maintaining a scoped tracker fork.

If the local plan’s stack and correctness-first engine remain fixed, the better sequence is:

1. establish the pure Python engine and reference households;
2. keep tracking as a separate or later phase;
3. use MoneyMatter only as a feature/data-model reference unless a future compatibility spike proves it is cheaper than the existing tracker codebase.
