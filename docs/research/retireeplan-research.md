# RetireePlan research inventory

Selective source review of [JoeRegnier/retiree-plan][repo] at commit
[`f94b6cdb5c3f5fb9fb58862303cb62b955f699ab`][commit] (MIT; see
upstream [license][license]). This is a source inventory, not an endorsement or an
approved feature list. Suggested calls are proposals; blank owner decisions remain
intentional where no decision has been made.
The source and its tests have **not been independently verified or run**. All tax years,
constants and calculations below are **unverified** against official sources. Check applicable
official material and make hand-checked reference packs before using any calculation or case.
If code or substantial portions are copied later, retain the MIT copyright and permission
notice and record attribution in Wellspent's third-party notices.

Paths in the tables link to the pinned source. “Tests” names relevant upstream tests, not
proof that they pass or cover correctness. “None identified” means none found in this
selective inspection, not proof that no test exists. TypeScript/JavaScript number arithmetic
is not Wellspent's required Python `Decimal` money implementation. Upstream's engine package
depends on its shared package and Zod; the API uses NestJS and Prisma. These are source
dependencies, not proposed Wellspent dependencies.

## Import and budget

| Candidate | Source files | Tests | Tax year / constants | Dependencies | Wellspent phase | Quality concerns | Suggested call | Owner decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OFX/QFX account snapshots | [import service][import], [OFX parser][ofx] | [import tests][import-test]: account parsing and error cases | Not tax-specific; no tax year | NestJS, Prisma, local account records | 1 | Matches an OFX account ID to an existing account and creates or updates its balance. This is **account-level snapshot matching**, not transaction-level duplicate detection; the inspected parser does not import transactions. Institution/ID matching needs validation. | Reference only | |
| Wealthsimple CSV snapshots | [import service][import] | [import tests][import-test]: CSV parsing, account type and missing balance | Not tax-specific; no tax year | NestJS, Prisma, account records | 1 | Provider-specific; requires explicit balance rows, not a general transaction import or duplicate detector. | Reference only | |
| Monarch expense estimates and manual accounts | [import service][import], [expense service][expenses], [account service][accounts], [schema][schema] | [import tests][import-test]: category aggregation; [CRUD tests][crud] | Not tax-specific; no tax year | NestJS, Prisma, household and expense/account records | 3 | CSV transactions become category-level monthly averages and annual expense estimates, not a transaction ledger or demonstrated monthly budget. Manual accounts and expense categories do not establish budget-versus-actual behavior. Duplicate transactions can skew estimates. | Rewrite | Reference only |

## Canadian rules

| Candidate | Source files | Tests | Tax year / constants | Dependencies | Wellspent phase | Quality concerns | Suggested call | Owner decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Federal and provincial income tax | [tax engine][tax], [shared constants][constants] | [tax tests][tax-test]: brackets, federal, Ontario and Alberta | 2024 federal brackets and $15,705 federal basic personal amount; Alberta brackets and $21,003 basic amount in tax file | Shared province type and federal constants | 4 | Brackets and basic credits are a simplified model; no official-source verification here, no version selection, and numbers/rounding differ from required Decimal treatment. Tests do not establish complete tax-return accuracy. | Rewrite | Port |
| CPP and OAS benefit estimates | [government benefits][benefits], [shared constants][constants] | [benefit tests][benefits-test]: start age, residency and clawback | 2024 CPP maximum $1,364.60/month, early 0.6% and deferred 0.7% per month; OAS $713.34/month, $90,997 recovery threshold, 15% recovery, 0.6% monthly deferral | Shared CPP/OAS constants | 4 | Simplified benefit fraction and residency assumptions; timing, eligibility, age adjustments and recovery must be checked against the applicable year. Tests use the same unverified assumptions. | Rewrite | Port |
| Registered account limits and withdrawals | [contribution room][contributions], [shared constants][constants], [cash flow][cashflow] | [cash-flow tests][cashflow-test]; no dedicated contribution-room test identified | RRSP 2024 18% and $31,560; TFSA $7,000 for 2024 and listed through 2026; RRIF age table; LIF age table labeled federal without a year | Shared constants; projection and contribution inputs | 4 | Hard-coded years and jurisdiction-specific LIF rules are not a versioned Alberta data source. Verify contribution room, conversion and minimum/maximums individually. | Reference only | Port |

## Cash flow and strategies

| Candidate | Source files | Tests | Tax year / constants | Dependencies | Wellspent phase | Quality concerns | Suggested call | Owner decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Annual household cash flow | [cash flow][cashflow], [projection service][projection-service] | [cash-flow tests][cashflow-test], [API projection tests][projection-test] | Uses 2024 tax, CPP/OAS, RRSP and TFSA constants, RRIF table; OAS threshold $90,997 is separately embedded | Shared types/constants, tax and benefits; API service for integration | 4 | Useful input/output and age-phase examples, but hard-coded year, assumptions about ACB and inflation, and floating-point money require independent reference cases. Preserve Wellspent income and spending phases. | Rewrite | Port |
| Withdrawal comparison and RRSP meltdown | [withdrawal optimizer][withdrawal], [meltdown][meltdown], [cash flow][cashflow] | [optimization tests][optimization-test] cover withdrawal comparisons; no dedicated meltdown test identified | Inherits 2024 tax/benefit rules; meltdown defaults: age 71, 6% return, $90,997 threshold | Cash-flow and tax engines, shared strategy types | 5 | Ranking is only as sound as its underlying tax/benefit model; meltdown is a threshold heuristic, not evidence of a globally optimal strategy. Validate objectives and after-tax outcomes. | Reference only | Port |
| Spousal RRSP and bucket strategies | [spousal RRSP][spousal], [bucket strategy][bucket] | [optimization tests][optimization-test]: attribution timing and bucket outcomes | Spousal calculations inherit 2024 tax; bucket defaults include two cash-reserve years, seven conservative years, 4%/7% returns and 2% inflation, not a tax year | Tax engine and shared types | 5 | Spousal attribution and bucket return/survivor assumptions need independent validation; examples are not official reference cases. | Reference only | Port |

## Property and simulation

| Candidate | Source files | Tests | Tax year / constants | Dependencies | Wellspent phase | Quality concerns | Suggested call | Owner decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rental income, property sale and downsizing | [real-estate engine][property], [real-estate API][property-api] | No dedicated property calculation test identified | No tax year selected; sale tax rate supplied by caller; comments describe 50% inclusion and principal-residence exemption | Property inputs; API uses Prisma | 4 | Gross rent minus expenses and simplified sale proceeds do not establish mortgage-interest, ownership share, CCA/recapture or full principal-residence treatment. Verify sale tax-rate semantics and post-sale behavior. | Rewrite | Port |
| Monte Carlo and historical bootstrap | [Monte Carlo][monte], [bootstrap][bootstrap] | [Monte Carlo tests][monte-test]: distribution and seeded repeatability; no dedicated bootstrap test identified | No independent tax year; inherits cash flow's 2024 rules. Shared default 1,000 trials | Cash flow, shared types/constants; seeded pseudo-random sampling | 5 | Sampling and percentiles are useful examples, not evidence of calibrated returns or accurate tax; results inherit projection limitations. | Reference only | Port |
| Historical backtesting | [backtesting][backtest], [projection service][projection-service] | [API projection tests][projection-test], [simulation E2E][simulation-test] | No tax year; default 60% equity, 7%/4% accumulation returns and missing-year fallbacks 5%/3% | Historical return rows and API data source | 5 | This is a simplified portfolio drawdown, not the full tax-aware cash-flow model; missing years use fallback returns and long horizons may be data-constrained. Verify dataset provenance before use. | Reference only | Port |

[repo]: https://github.com/JoeRegnier/retiree-plan
[commit]: https://github.com/JoeRegnier/retiree-plan/tree/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab
[license]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/LICENSE
[import]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/import/import.service.ts
[ofx]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/import/ofx-parser.ts
[import-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/import/import.spec.ts
[expenses]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/expenses/expenses.service.ts
[accounts]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/accounts/accounts.service.ts
[schema]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/prisma/schema.prisma
[crud]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/tests/crud.test.ts
[tax]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/tax/canadian-tax.ts
[constants]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/shared/src/constants/canada.ts
[tax-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/tests/canadian-tax.test.ts
[benefits]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/benefits/government.ts
[benefits-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/tests/government-benefits.test.ts
[contributions]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/contributions/contribution-room.ts
[cashflow]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/projection/cash-flow.ts
[cashflow-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/tests/cash-flow.test.ts
[projection-service]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/projections/projections.service.ts
[projection-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/tests/projections.test.ts
[withdrawal]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/optimization/withdrawal-optimizer.ts
[meltdown]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/optimization/rrsp-meltdown.ts
[optimization-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/tests/optimization.test.ts
[spousal]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/optimization/spousal-rrsp.ts
[bucket]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/optimization/bucket-strategy.ts
[property]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/real-estate/real-estate.ts
[property-api]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/apps/api/src/real-estate/real-estate.service.ts
[monte]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/simulation/monte-carlo.ts
[bootstrap]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/simulation/historical-bootstrap.ts
[monte-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/tests/monte-carlo.test.ts
[backtest]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/packages/finance-engine/src/simulation/backtesting.ts
[simulation-test]: https://github.com/JoeRegnier/retiree-plan/blob/f94b6cdb5c3f5fb9fb58862303cb62b955f699ab/e2e/tests/simulations.spec.ts
