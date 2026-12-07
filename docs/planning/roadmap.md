# Household Finance System Roadmap

The roadmap prioritizes an early Safe-to-spend result, then adds the data and planning capabilities that make it easier to maintain and extend toward retirement. A phase is complete when its outcome is usable and its acceptance checks pass; no calendar dates are assumed.

Start directly with Phase 1. Selecting or forking an existing financial system is not part of this roadmap; avoid that discovery effort and inherited technical debt.

## Phase 1 — First useful release: household snapshot

**Outcome:** the household can enter a small set of assumptions, see its planned monthly Safe-to-spend allowance, and keep that plan current without importing transactions.

The features below break that outcome into deliverable slices. Each includes a usable interaction and acceptance criteria, rather than prescribing a framework, database or internal architecture. Open product decisions are identified below, not silently treated as settled.

### Feature overview

| ID | Deliverable | Required foundation |
|---|---|---|
| P1-01 | Deploy and preserve the household application | None |
| P1-02 | Configure OIDC and sign in securely | P1-01 |
| P1-03 | Create and resume a household plan | P1-02 |
| P1-04 | Plan take-home income across pay frequencies | P1-03 |
| P1-05 | Reserve recurring household obligations | P1-03 |
| P1-06 | Set savings and investment allocations without double-counting | P1-04 |
| P1-07 | Reserve for irregular expenses | P1-03 |
| P1-08 | See an explainable Safe-to-spend snapshot | P1-04 through P1-07 |
| P1-09 | Review and update the plan with minimal effort | P1-08 |

These dependencies describe what a complete feature needs, not a requirement to finish every input screen before showing a snapshot. Develop the snapshot alongside the inputs so each slice makes the plan more useful. All nine features form the first release.

### P1-01 — Deploy and preserve the household application

**Value:** the household can run the application and trust that its plan will survive routine maintenance.

**Interaction:** start the web app and database in Docker on the home server, open the application, and use a documented backup/restore procedure.

**Acceptance criteria**

- A fresh installation is usable on the home network without a public internet endpoint for the application.
- Saved plan data survives application restarts and container recreation.
- A backup can be restored into a fresh installation with the same household plan and values.
- Startup, storage and restore failures are reported explicitly rather than appearing as a successful empty installation.

### P1-02 — Configure OIDC and sign in securely

**Value:** both Members can access one shared household plan using their existing identities.

**Interaction:** configure an OIDC provider and the household identities permitted to use the application; each Member signs in and can sign out.

**Acceptance criteria**

- Provider setup is configurable and not tied to Authentik or another vendor.
- The two authorized Members see the same saved plan and have equal editing access.
- Unauthenticated requests and identities outside the household cannot read or change household data. A successful provider login alone does not grant household membership.
- Missing or invalid provider configuration gives an actionable error, not an unauthenticated fallback. Sign-out ends access through the application session.

**Boundary:** no application-managed passwords, role hierarchy or read-only accounts.

### P1-03 — Create and resume a household plan

**Value:** a Member can get started without preparing a complete financial dataset.

**Interaction:** a short setup introduces take-home income, recurring obligations, savings/investments and irregular expenses. A Member can save progress, return later and complete or revise any section.

**Acceptance criteria**

- Setup requires no account balances, imported transactions or historical categorization.
- The plan uses CAD and clearly identifies itself as a typical-month plan.
- Each section distinguishes "not reviewed yet" from an explicit confirmation that there are no entries; missing information is not silently treated as zero.
- Incomplete setup remains usable as a draft, with the missing sections visible and any displayed allowance labeled incomplete.
- Another authorized Member can resume the same saved plan.

### P1-04 — Plan take-home income across pay frequencies

**Value:** income arriving on different schedules becomes one understandable monthly planning amount.

**Interaction:** add a named income source with its net amount per payment and frequency; edit or deactivate a source when circumstances change. Keep distinct sources separate rather than overwriting one employer with another.

**Acceptance criteria**

- Support weekly, every-two-weeks, twice-monthly, monthly, quarterly and annual amounts with annualization factors of 52, 26, 24, 12, 4 and 1 respectively; derive the monthly equivalent from the annual amount.
- Retain the entered amount and frequency and show their monthly equivalent. The same normalization applies to recurring reservations in P1-05 and P1-06.
- Synthetic example: CAD 1,800 every two weeks contributes CAD 3,900 per average month; CAD 1,800 twice monthly contributes CAD 3,600.
- Inactive sources no longer contribute to the current plan; the application does not assume that successive employers both continue paying.
- Take-home means cash received after payroll deductions. No gross-to-net tax or CPP/EI calculation is required.
- Bonuses and stock-related income remain distinguishable from regular pay; the inclusion policy must be resolved at the decision point below.

**Boundary:** annualization estimates a typical month, not the cash arriving in a particular calendar month or before the next bill is due.

### P1-05 — Reserve recurring household obligations

**Value:** the household can see what must be provided for before treating money as available to spend.

**Interaction:** add or edit a named obligation, amount and frequency, such as a mortgage payment, utility estimate, insurance or childcare.

**Acceptance criteria**

- Show each obligation's monthly equivalent and the total reserved for recurring obligations.
- Allow an amount to be identified as an estimate, so a varying bill can be planned without a transaction ledger.
- Changing or stopping an obligation changes the reservation without re-entering the rest of the plan.
- Include the planned cash payment for a debt; do not require a principal/interest breakdown, loan balance or amortization model.
- Make the intended boundary between reserved essentials and spending covered by the allowance clear; resolve that boundary at the decision point below rather than inferring it from merchant categories.

### P1-06 — Set savings and investment allocations without double-counting

**Value:** future goals are provided for before calculating the allowance, while payroll savings already deducted are not charged twice.

**Interaction:** add a named saving or investment allocation with an amount and frequency, and identify whether it comes from take-home cash, was already deducted through payroll, or is an employer contribution.

**Acceptance criteria**

- Only allocations funded from take-home cash reduce the monthly allowance.
- Payroll-deducted contributions and employer contributions are distinguishable from cash-funded allocations. Neither is added to spendable income or subtracted again from net pay.
- Planned savings and investments remain visible even when their funding does not pass through the household's take-home cash.
- Example: adding an informational payroll contribution to a plan whose income is already net of that contribution leaves Safe-to-spend unchanged; adding a new CAD 100 monthly transfer from take-home cash reduces it by CAD 100.
- Require explicit amounts for the initial plan rather than inferring payroll contributions from percentages without the necessary pay basis.

**Boundary:** these are planning allocations, not instructions to move money. No contribution-room checking, investment valuation or tax optimization is required.

### P1-07 — Reserve for irregular expenses

**Value:** predictable annual or occasional costs do not masquerade as money available for everyday spending.

**Interaction:** name an expense and enter either its expected annual cost or a chosen monthly set-aside.

**Acceptance criteria**

- An annual cost is spread over 12 months and shown alongside its monthly reservation.
- Synthetic example: CAD 4,800 per year reserves CAD 400 per month.
- The same planned cost is reserved once, not again under recurring obligations or a savings allocation. Moving an entry between those groups does not retain both deductions.
- A Member can edit or remove a set-aside and see the updated allowance.
- Explain that the figure is a planned reservation, not evidence that a fund already holds that money or that a bill due soon is fully funded.

**Boundary:** no fund-balance tracking, due-date catch-up schedule or actual bank transfer is required.

### P1-08 — See an explainable Safe-to-spend snapshot

**Value:** answer "What can we comfortably plan to spend in a typical month?" at a glance.

**Interaction:** open a summary showing monthly take-home income, recurring obligations, cash-funded savings/investments, irregular-expense set-asides and the resulting allowance. Select a total to inspect its contributing entries.

**Acceptance criteria**

- The allowance is monthly take-home income less recurring obligations, cash-funded savings/investments and irregular-expense reservations. Displayed totals reconcile to the cent using a consistent rounding policy.
- Synthetic example: CAD 8,000 income, CAD 4,000 obligations, CAD 1,500 cash-funded savings/investments and CAD 500 irregular reservations leave CAD 2,000 Safe-to-spend.
- Zero is shown as fully allocated; a negative result is an explicit planning shortfall, never clamped to zero or presented as spendable money.
- Label the result "planned monthly allowance," not account balance, available cash today or remaining spending this month.
- Show plan freshness and any incomplete sections or estimates affecting the result.
- Provide a readable allocation breakdown or waterfall with consistent visual grouping and text labels. Meaning must not depend on color or animation.
- Editing an input immediately updates the preview and explains the changed result; distinguish an unsaved preview from the saved plan.

**Boundary:** this is one editable household plan, not a scenario-comparison module or a daily cash-flow forecast.

### P1-09 — Review and update the plan with minimal effort

**Value:** the plan remains useful when income, bills or priorities change, including after a break from using the application.

**Interaction:** open the existing snapshot, review its sections, edit only what changed and confirm the review. No repeat onboarding or catch-up transaction entry is required.

**Acceptance criteria**

- Each section shows when its inputs were last changed or reviewed; confirming unchanged inputs does not pretend their values changed.
- A Member can change a bill or savings allocation from the snapshot, see the effect immediately and persist the change.
- Record who changed a value, when, and its previous/new value in a lightweight change history.
- Both Members see the saved updates; conflicting edits are surfaced rather than silently overwriting another Member's work.
- Save failures are visible and do not leave the interface claiming that an unsaved plan is current.
- Validate the agreed upkeep goal of about 15 minutes for a routine monthly review, excluding initial setup; measure it with a representative review rather than assuming it.

### How the brainstorming informs Phase 1

The [module brainstorming](../brainstorming/modules-brainstorming.md) is inspiration, not a competing specification. The current roadmap and [vision](../../vision.md) take precedence where they differ.

| Brainstorming idea | Phase 1 treatment |
|---|---|
| Pay-yourself-first waterfall | Adopt the allocation breakdown in P1-08; no execution of payments or transfers. |
| Annualized irregular-expense sinking funds | Adopt simple monthly reservations in P1-07, not funded-balance tracking. |
| Friendly entry, clear colors and interactive visuals | Apply to setup, editing and the snapshot; prioritize readability and immediate feedback. |
| Animated growing savings/debt balances | Do not imply balances or forecasts without data. Rich animation is optional polish, not a release requirement. |
| Gross pay, CPP/EI maximums and exact paycheque forecasting | Defer; Phase 1 uses entered take-home amounts and typical-month equivalents. |
| CAD/USD from day one | Superseded by CAD-only Phase 1. |
| Imports, quarterly net worth and spending drift | Remain in the later ledger, insights and net-worth work; not prerequisites for the snapshot. |
| Contribution room, Canadian tax and retirement drawdown | Remain later-phase planning capabilities. |
| Existing-system fork and scenario sandbox | Excluded by subsequent decisions. |

### Product decisions to close before implementing the affected features

- **Variable income (P1-04):** decide whether bonuses and stock proceeds may contribute to the ordinary monthly allowance. Recommended starting rule: exclude them by default; only include an explicitly chosen net-cash estimate, separately labeled, without counting amounts already present in entered pay. Unvested awards and employer contributions are not spendable cash. See [additional financial context](../reference/new-financial-info.md); no pay percentages or grant values should be hard-coded.
- **Allowance boundary (P1-05):** decide whether predictable variable essentials, such as groceries, are reserved before the allowance or paid from it. Recommended: allow explicit estimated reservations for essentials and explain what the remaining allowance still needs to cover. Do not equate workbook tiers automatically with the plan's allocation groups.

### Phase 1 release acceptance

- An authorized household can go from a fresh deployment to a saved monthly snapshot without any imported transactions or account balances.
- Mixed income/payment frequencies, payroll-funded savings, employer contributions and irregular expenses are handled without double-counting.
- The worked examples above reconcile, and incomplete, zero and negative plans remain understandable.
- A change can be reviewed, saved and seen by the other Member; the plan survives restart and backup restoration.
- The experience answers the household's monthly allowance question with minimal upkeep. It does not claim to measure current cash availability or retirement readiness.

## Phase 2 — CSV Ledger and monthly maintenance

Add a transaction layer that keeps the plan easier to update without making daily tracking mandatory.

**Capabilities**

- CSV imports with account-specific format profiles; defer OFX/QFX and bank connections.
- Accounts, statement transactions, date ranges and import history.
- Safe re-import of overlapping files: preserve identical-row multiplicity within an export without counting the same observed rows again on re-import.
- One primary money-movement type per transaction: Income, Spending or Transfer; an additional savings-contribution marker can apply to Transfers.
- Explicit merchant categorization rules and a concise review queue; corrections can become reusable rules.
- Clear import feedback, unresolved-item count and account-coverage indicator.
- Provisional income for incoming transfers when the source account is not imported; reclassify as a household Transfer when both sides can be identified.
- Record which Member made a meaningful correction.

**Acceptance checks**

- Re-importing the same export does not increase totals.
- Card purchases count as Spending; their payments and own-account movements count as Transfers.
- Uncertain, provisional or uncovered activity is visibly distinguished from confirmed totals.
- Routine monthly maintenance is possible by importing files and resolving a short review queue, without daily entry.

## Phase 3 — Spending insights

Turn imported transactions into understandable month-to-month feedback.

**Capabilities**

- Start with the household workbook's categories and Solids, Liquids and Gases tiers; allow edits.
- Show monthly totals by category and tier, with Income, Spending, Transfers and savings contributions distinguishable.
- Compare one month with the previous month; identify which categories account for a change.
- Drill from a total or category change to the transactions behind it.
- Filter by account and cardholder where available.
- Show coverage and history boundaries so incomplete account history is not mistaken for complete household spending.
- Defer year-over-year comparisons until comparable multi-year data is available.

**Acceptance checks**

- The household can explain the largest month-to-month changes by category and inspect their underlying transactions.
- Transfers do not inflate spending totals; incomplete data is not presented as a complete picture.

## Phase 4 — Full cash-flow plan and calibration

Expand the initial snapshot into the complete pay-yourself-first Cash-flow plan, informed by actual spending.

**Capabilities**

- Maintain take-home income sources, fixed obligations, savings goals and Safe-to-spend.
- Refine the irregular-expense set-asides introduced in Phase 1 using actual spending.
- Compare plan assumptions with imported spending and savings activity by month.
- Use actuals to suggest baseline updates; the household decides whether to accept them.
- Distinguish cash-flow savings from payroll deductions and employer matches so they are not double-counted.
- Keep the model focused on allocations and a comfortable allowance, not mandatory category caps.

**Acceptance checks**

- The plan can be reviewed and adjusted without rebuilding it from transactions.
- Actual-vs-plan differences identify the relevant categories and data-coverage limitations.
- Irregular costs can be reserved gradually without distorting the planned monthly allowance.

## Phase 5 — Net worth, registered accounts and tax

Add a reliable household balance sheet and Canadian planning inputs.

**Capabilities**

- Periodic balance snapshots across assets and debts, including investment, property and mortgage balances.
- Net-worth history and clear separation of reported balances from estimates.
- Registered-account tracking for relevant household accounts (TFSA, RRSP, FHSA and RESP as applicable).
- Contribution-room and tax estimates for Canada and Alberta, with source, effective year and assumptions visible.
- Add USD only when the household needs to track USD-denominated accounts; until then the system is CAD-only.

**Acceptance checks**

- A Member can update a snapshot and see the change in assets, debts and net worth over time.
- Contribution-room or tax figures identify their tax year and assumptions and are presented as estimates to verify, not authoritative filing advice.

## Phase 6 — Retirement planning

Use the household's cash-flow, balance and tax context to estimate retirement readiness.

**Candidate capabilities**

- Retirement timing and spending assumptions.
- CPP and OAS start-age comparisons and other retirement income sources.
- Accumulation and drawdown estimates for registered and non-registered assets.
- After-tax household income and portfolio trajectory, with assumptions and uncertainty clearly shown.

Detailed calculations, source requirements and validation standards remain to be designed before implementation. The separate Scenario sandbox module is intentionally omitted from the roadmap.

## Cross-cutting requirements

- Run the web app and database in Docker on an always-on home server, reachable only on the home network.
- Persist household data durably across application and container restarts.
- Preserve household ownership of data and provide a backup/restore path.
- Use configurable OIDC sign-in and protect access to household data.
- Show data freshness, coverage and unresolved review work wherever they affect a result.
- Avoid silent assumptions in calculations; make inputs and exclusions inspectable.
- Maintain a lightweight audit trail for user changes.

## Decisions still to make

- The Phase 1 variable-income policy and allowance boundary identified in its product decision points.
- The first CSV formats and how generic import profiles should be configured.
- The coverage metric and how incomplete or provisional data affects each report.
- Validation sources, update policy and disclaimer requirements for future Canadian tax and retirement calculations.
