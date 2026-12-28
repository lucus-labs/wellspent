# Feature breakdown: self-hosted Canadian retirement planner

Dec 26, 2026 · @Lucus Crawford

Build for one household in Alberta, in English, using Adviice as the model for planning logic and Empower for tracking. Rental property support is in the first release and the corporation module comes last.

**This is a list of ideas, not approved requirements.** Epics replace it as they're filed: once an area has an epic, go by the epic and its features instead. [How work flows](../AGENTS.md#how-work-flows) says how an idea becomes work. The database grows one story at a time.

## Adviice features

Adviice is a Canadian, client-driven planning platform built as three phases: Discovery, Foundation and Planning ([advisor guide](https://help.adviice.ca/article/486-advisor-guide-creating-your-first-plan)). A later Progress phase adds tracking and implementation ([update log](https://help.adviice.ca/article/256-platform-update-log)).

| Module | Features | Build phase |
| --- | --- | --- |
| Profile | Household, couples, dependants, account types; only relevant fields show | 1 |
| Goals and risk | Open-ended goals prompts, risk tolerance and investor knowledge questionnaire | 3 |
| Income | Employment, bonus, self-employment, rental; snapshots by age range; simple or detailed mode | 1 |
| Expenses | Spending snapshots (current, go-go, slow-go, no-go), infrequent expense calculators | 1 |
| Cash flow | Sankey diagram with warnings for missing income, deductions or expenses | 2 |
| Assets | RRSP/RRIF, spousal RRSP, TFSA, FHSA, non-registered with ACB, LIRA/LIF, RESP, DCPP, group RRSP, DPSP, ESPP, real assets, contribution room | 1 |
| Debts | Loans, cards, mortgage with renewal rate, debt linked to an asset and paid off on sale | 1 |
| Pensions and benefits | Multiple DB pensions (bridge, indexing, survivor %, pension adjustment), CPP history, OAS residency | 1 to 2 |
| Debt payoff | Extra monthly and lump sum payments, interest rate threshold | 2 |
| Home | Purchase (down payment, closing costs), sale and downsize | 2 |
| RESP planner | CESG maximize and catch-up, per-child withdrawals | 3 |
| Emergency fund | Target in months of expenses from a short questionnaire | 3 |
| Insurance | Policy register; life, critical illness and disability needs analysis | 3 |
| Investment assumptions | Asset allocation, MER, FP Canada return assumptions, return type (interest, dividends, gains) | 1 |
| Projections | Year-by-year tax, benefits, contributions, withdrawals; per-cell overrides; today’s or future dollars | 1 |
| Outputs | Spending, income, net worth charts; lifetime tax, estate, CPP, OAS, GIS, fees; % funded; success rate on historical periods | 1 to 2 |
| Scenarios | Copy, lock, compare side by side | 2 |
| Strategy optimizer | See list below | 4 |
| Rental properties | Up to 5, with cap rate, cash flow and cash-on-cash return | 1 |
| Corporation | Up to 3 HoldCo/OpCo pairs, salary vs dividend, CDA, RDTOH, GRIP, corporate insurance | 6 |
| Tracking | Plan vs actual for balances, income and spending | 3 |
| Extras | Reports, action items with reminders, document upload | 3 |

**Strategy optimizer**

- Accumulation and withdrawal order across RRSP, TFSA and non-registered
- RRSP meltdown to bracket, OAS clawback, age amount or unused tax credit targets
- CPP and OAS start age, RRIF/LIF conversion timing
- TFSA maximization, GIS maximization, spousal RRSP, income splitting
- Higher or lower retirement spending, asset allocation, cash wedge
- Survivor scenario (life expectancy in 5-year steps)

Skip for a personal build: white-labelling, client payments, planner portal and advisor marketplace ([advisor page](https://adviice.ca/for-advisors/)). Phase numbers are my proposal and match the plan below.

## Empower features

Empower Personal Dashboard is strongest where Adviice is manual: linked accounts, daily tracking and portfolio analysis ([Rob Berger review, December 2026](https://robberger.com/empower-review/)). It is a US product, so its tax and account logic will not carry over. This section relies on a third-party review and [Empower’s tools page](https://www.empower.com/tools), not a hands-on test.

| Module | Features | Build phase |
| --- | --- | --- |
| Account aggregation | Bank, card, investment, loan and mortgage sync; manual accounts; home value from Zillow | 1 manual and CSV, 3 sync |
| Dashboard | Net worth, budget, cash flow, investments, retirement and emergency savings progress | 2 |
| Net worth | Assets minus liabilities, history over time | 2 |
| Cash flow | Transaction-level income and expenses, account filter, investment income view | 3 |
| Budgeting | One monthly spending target, auto-categorization, custom categories, tags | 3 |
| Bills | Due dates from linked cards and loans | 3 |
| Holdings | Ticker, shares, price, day change, value, performance; manual crypto | 3 |
| Allocation | Stocks, bonds, cash (including cash inside funds), domestic vs international, alternatives, drill-down | 3 |
| Investment checkup | Actual vs target allocation by age and risk, amounts to increase or decrease | 4 |
| Fee analyzer | Weighted expense ratio and projected fee drag | 3 |
| Retirement planner | Monte Carlo, success score, income events, spending goals, assumptions, scenario comparison, taxable/deferred/tax-free view | 2 to 4 |
| Savings planner | Annual savings goal vs actual, synced with retirement planner | 3 |
| Emergency fund | 3 to 6 months of budgeted expenses against bank balances | 3 |
| Debt paydown | Balance, APR, year-to-date change; cards appear only if carrying interest | 3 |
| Education goal | College savings goal (map to RESP) | 3 |
| Security | MFA, login alerts, device list | 1 |

Skip: paid wealth management. A Smart Withdrawal tool is reported as [paid-client only](https://www.mybanktracker.com/blog/investing/personal-capital-review-310564); Adviice’s withdrawal strategies cover that need.

## Canadian rules engine

The rules engine is the core of the project: keep every rate and limit in versioned data files by tax year and province, never in code. Seed values ([2027 indexation summary](https://thinkaccounting.ca/blog/personal-tax-indexation-canada/)):

| Parameter | 2026 | 2027 |
| --- | --- | --- |
| TFSA annual limit | $7,000 | $7,500 |
| RRSP dollar limit | $33,810 | $35,390 |
| CPP YMPE | $74,600 | $76,700 |
| CPP2 ceiling (YAMPE) | $85,000 | $87,400 |
| CPP employee rate | 5.95% | 5.75% |
| OAS recovery threshold (income year) | $95,323 | $97,801 |

Verify each against CRA before loading it. The engine needs:

- Federal and provincial brackets and credits, dividend gross-up, capital gains inclusion, pension splitting
- CPP/CPP2 and EI; CPP start age 60 to 70 and survivor benefit; OAS deferral, age 75 increase and clawback; GIS
- CCB and other income-tested federal and provincial benefits
- RRSP, TFSA, FHSA and RESP room rules; RRIF and LIF minimums and maximums; spousal attribution
- Estate tax at death and spousal rollover

**Alberta 2027** ([bracket summary](https://fedratecalc.com/ca/income-tax-brackets-2027/)): basic personal amount $23,225.

| Taxable income | Rate |
| --- | --- |
| Up to $62,424 | 8% |
| $62,424 to $157,344 | 10% |
| $157,344 to $188,813 | 12% |
| $188,813 to $251,750 | 13% |
| $251,750 to $377,625 | 14% |
| Over $377,625 | 15% |

**Rental property rules (phase 1):** net rental income by ownership share, deductible mortgage interest, optional CCA with recapture, ACB, and capital gain on sale or at death.

For return assumptions, Adviice uses FP Canada figures. Its [2026 update](https://help.adviice.ca/article/256-platform-update-log) lists 6.56% equity and 3.20% fixed income, before fees.

**Bank sync.** Regulated open banking is [not yet live](https://fourcents.ca/blog/open-banking-canada) as of December 2026. Plan on CSV/OFX import and manual entry, with aggregator connectors as optional plug-ins.

## Phased project plan

Build the projection engine and prove it before any UI polish or bank sync.

| Phase | Scope | Done when |
| --- | --- | --- |
| 0. Design | Tax parameter schema, reference test cases, repo and Compose skeleton | 5 Alberta sample households with hand-checked results |
| 1. Engine MVP | Household profile, income, expenses, assets, debts, CPP/OAS, federal and Alberta tax, rental property and sale, annual projection | Tax, balances and rental cash flow match the test cases |
| 2. Planning UI | Scenarios, compare, charts, Sankey, Monte Carlo and historical success rate | Two retirement ages compare side by side |
| 3. Tracking | CSV/OFX import, holdings, net worth, budget, fees, debt payoff, RESP | A month of real data reconciles |
| 4. Optimizer | Meltdown, withdrawal order, CPP/OAS timing, GIS, allocation checkup | Ranks strategies by after-tax estate |
| 5. Optional | Bank connectors | Only if you need them |
| 6. Last | Corporation module | Salary vs dividend scenarios match test cases |

**Stack**

- **Front end:** Vue 3 with Vite, English only.
- **BFF and API:** FastAPI acts as the BFF for Vue in a separate API container. The web container serves Vue and forwards same-origin API requests; a compatible external reverse proxy can route both without a separate browser-facing API origin.
- **Sign-in and sessions:** FastAPI handles OIDC. The browser receives only an opaque `HttpOnly`, `Secure`, `SameSite` session cookie; session state and provider tokens remain server-side. Configure idle and absolute expiry, invalidate server-side state on logout, protect state-changing requests against CSRF, and authorize the household on every data route.
- **Projection engine:** A separate pure Python package.
- **Data:** Postgres, with tax parameters as versioned files loaded by year and province.
- **Deploy:** Docker Compose behind your reverse proxy.
- **Identity provider:** OIDC against authentik or any other provider, so the app stores no passwords.

**Confirmed scope**

- Your household only
- Alberta at launch
- Rental property early, corporation very last
- English