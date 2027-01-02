# Feature map: spending first, retirement next

This is a checkable roadmap, not approval to build. `[x]` means the capability is
implemented in the app; `[ ]` means it is not complete. A checkbox does not replace the
owner-approved feature issue required by [the project workflow](../AGENTS.md#how-work-flows).
The [project plan](project-plan.md) gives the order.

## Day-to-day spending

### Accounts

| Done | Feature | Useful capability |
|---|---|---|
| [ ] | Create an account | Add a manually maintained account with its name, type, owner and balance. |
| [ ] | Maintain accounts | Correct account details or archive an account no longer in use. |
| [ ] | Group accounts by purpose | Organize accounts into everyday spending, savings, investments or debt. |
| [ ] | Review balances and net worth | See balances by group and household totals over time. |

### Transactions

| Done | Feature | Useful capability |
|---|---|---|
| [ ] | Import CSV transactions | Preview a CSV file, map its columns and import valid transactions. |
| [ ] | Import OFX/QFX transactions | Bring in supported transaction files without connecting a bank. |
| [ ] | Review imports and duplicates | Fix invalid rows and resolve possible duplicates before saving. |
| [ ] | Manage transactions | Search, filter, edit and categorize saved transactions. |
| [ ] | Handle splits, transfers and refunds | Split purchases across categories and keep transfers or refunds from distorting spending totals. |
| [ ] | Schedule transactions | Create, review and change future recurring transactions. |
| [ ] | Track recurring bills | Record bill amounts and due dates, and see what is coming up. |

### Planning

| Done | Feature | Useful capability |
|---|---|---|
| [ ] | Record monthly spending | Enter and revise monthly totals for the household's spending categories. |
| [ ] | Record expected pay | Enter pay schedules by adult and year, and see estimated pay dates and totals. |
| [ ] | Set a monthly budget | Choose a target amount for each spending category. |
| [ ] | Compare budget with actuals | See each category's budget, actual spending and remaining amount together. |
| [ ] | Set a savings goal | Name a goal, choose its target amount and optionally set a target date. |
| [ ] | Track goal progress | Record progress and see how much remains to reach each goal. |

## Retirement planning

### Core plan

| Done | Feature | Useful capability |
|---|---|---|
| [x] | Maintain household details | Record the basic profile for one or two adults. |
| [ ] | Set retirement assumptions | Choose province, retirement timing, inflation and investment assumptions. |
| [ ] | Plan income and spending by life stage | Describe work, retirement and later-life income and expenses. |
| [ ] | Record retirement accounts and debts | Track account types, balances, contribution room, loans and mortgages. |
| [ ] | Add pensions and public benefits | Include workplace pensions, CPP and OAS in the plan. |
| [ ] | Calculate Canadian tax and benefits | Estimate federal and Alberta tax and relevant benefits using year-specific rules. |
| [ ] | Model rental property | Include ownership, rent, expenses, mortgage interest, optional CCA and sale effects. |
| [ ] | Review the annual projection | See year-by-year income, spending, tax, benefits, balances and cash flow. |

### Later planning

| Done | Feature | Useful capability |
|---|---|---|
| [ ] | Compare retirement scenarios | Save alternatives and compare retirement dates, assumptions and outcomes. |
| [ ] | Model major life events | Consider a home move, a partner's death, survivor outcomes and estate tax treatment. |
| [ ] | Explore projection uncertainty | Compare historical or simulated outcomes after the basic projection is validated. |
| [ ] | Compare retirement strategies | Assess withdrawal order, CPP/OAS timing and other choices after the calculations are verified. |
| [ ] | Plan a corporation | Model corporate assets, salary/dividend choices and related tax balances; do this last. |

## Optional connections

| Done | Feature | Useful capability |
|---|---|---|
| [ ] | Connect a financial institution | Sync accounts or transactions only if manual accounts and file imports are not enough. |

## Product and repository boundaries

- Account groups describe purpose; they do not replace account ownership or household
  authorization.
- Manual accounts and CSV/OFX imports come before optional bank connections.
- Keep calculations out of the web app. Use `Decimal`, put shared projections and money
  formulas in `src/engine/`, and keep tax parameters in `src/taxdata/<year>/`.
- Each calculation needs an official source, a check date and an independently calculated
  reference pack. Ported RetireePlan calculations must follow the
  [research inventory](research/retireeplan-research.md) and its source/verification
  cautions.
- MoneyMatter informs spending-feature behavior and UX only; do not copy its code or adopt
  its server architecture. See [its research report](research/moneymatter-research.md).
- Sign-in remains off by default; new data routes remain private. Use only made-up people
  and amounts in repository examples.
