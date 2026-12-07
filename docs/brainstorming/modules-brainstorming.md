That completely changes the math—and makes building your own custom system much more worthwhile and realistic.
Since you prefer pay-yourself-first / cash-flow allocation (knowing fixed bills, savings targets, and "safe-to-spend" surplus) rather than zero-based transaction tracking, you eliminate 80% of the boring CRUD work (bank API syncing, receipt splitting, daily categorization).
Your ideal architecture is a Unified Canadian Cash-Flow & Decumulation Engine: a single local web app that models your household cash flow from today all the way through retirement, using quarterly balance/spending check-ins to keep it calibrated.

Instead of traditional budgeting features, focus your build on these four core modules:

# Must support from Day 1
- CAD/USD dual-currency support
- Friendly user interface for quick data entry and visualization

## Core Features
- Canadian bank and investment account import (CSV, OFX, QFX)
- CRA-compliant tax calculations (federal + provincial)
- Registered account contribution room tracking (TFSA, RRSP, FHSA)
- Retirement drawdown modeling (RRIF, OAS, CPP/QPP)
- Quarterly net worth and spending check-ins

## Module 1: Pay-Yourself-First Cash Flow Allocator (Replaces Your Cashflow Tab)

• Paycheque Waterfall Rules: Input gross/net income (handling CPP/EI max-out dates mid-year so you see the exact month your net pay bumps up) and automatically route money to:
	1. Fixed Obligations: Mortgage/rent, property tax, utilities, insurance, childcare.
	2. Automated Savings Targets: Bi-weekly/monthly transfers to TFSA, RRSP, FHSA, RESP, or non-registered accounts.
	3. Guilt-Free Surplus: Displays your exact remaining monthly/bi-weekly "safe-to-spend" cash without needing to track individual coffee or grocery receipts.
• Annualized Irregular Expense Sinking Funds: Track lumpy annual bills (e.g., $4,800 property tax, $2,400 car insurance, $5,000 vacation) as simple monthly set-asides so they don't distort your monthly surplus

## Module 2: Quarterly Drift & Net Worth Check-In (Replaces Your Net Worth Tab)

• Quarterly Snapshot Entry: A fast, 5-minute quarterly form where you update current balances across your accounts (Chequing, HISA, TFSA, RRSP, Non-Reg, Mortgage balance, Home value) in CAD or USD.
• Implied Spending & Drift Calculator: Instead of tracking every transaction, your app calculates actual quarterly spending automatically using the cash-flow identity:
\(\text{Actual\ Spending}=\text{Net\ Income}-\Delta \text{Cash/Savings}-\text{Contributions}\)
If your actual spending drifted above your baseline assumption, the app flags it and lets you update your retirement baseline with one click.
- Multi-institute import (csv, OFX, QFX) for Canadian banks and investment accounts. 
  - start with CIBC and Wealthsimple

## Module 3: Canadian Accumulation & Tax Engine (Tier 2 & 3)

• Contribution Room Guardrails: Tracks remaining TFSA, RRSP, and FHSA room so your automated paycheque waterfall alerts you before over-contributing.
• Provincial & Federal Tax Solver: Calculates exact net pay today and projected taxes in retirement (including provincial brackets, Basic Personal Amount, Age Amount at 65+, Dividend Tax Credits, and Capital Gains inclusion).
• CPP / OAS Timing Modeler: Interactive sliders to compare starting CPP at 60 vs. 65 vs. 70 and OAS at 65 vs. 70, showing break-even ages and lifetime after-tax income.

## Module 4: Retirement Drawdown & Scenario Sandbox (Tier 3 & 4)

• Tax-Bracket Filling & RRSP Meltdown: Automatically simulates drawing down RRSPs during low-tax early retirement years (e.g., ages 58–70) before mandatory RRIF minimums (at 71) and CPP/OAS trigger the 15% OAS Clawback.
• Couple Income Splitting (if applicable): Models splitting up to 50% of eligible RRIF/pension income at 65+ to equalize household marginal tax rates.
• Monte Carlo & Sequence-of-Returns Stress Test: Runs 1,000+ market return paths against your exact cash-flow ledger to show your Probability of Success and worst-case portfolio survival.

## 2. Recommended Tech Stack & Starting Point

Because you don't need mobile receipt scanning or live bank webhooks, keep the stack local-first, zero-cost, and fast to iterate on:
• Fastest Route (Fork & Strip): Fork jsas/retired (TypeScript/React). It already has the hard Canadian tax brackets, OAS clawback math, RRIF minimums, and Monte Carlo charts built in. You only need to add a Pre-Retirement Cash-Flow Waterfall view and a Quarterly Snapshot History table (stored in local JSON or SQLite).
• Cleanest Custom Build: Python (FastAPI or Streamlit) + SQLite + Plotly (or Next.js + SQLite). Python makes writing the iterative year-by-year tax solver and Monte Carlo matrix math dramatically cleaner than Excel formulas.
If you want to start designing the data model or tax engine, let me know:
• Your province (e.g., Alberta, Ontario, BC) so we can lock in the exact provincial tax brackets and surtax rules
• Your household structure (single vs. couple, and whether you have a Defined Benefit pension or CCPC)
• Your preferred stack (forking jsas/retired in TypeScript vs. building fresh in Python/TypeScript)
I can draft the JSON/SQLite schema for your quarterly snapshots and the core year-by-year Canadian tax loop.


# Design Language
- Use clear, consistent color coding for different account types and cash flow categories.
- Emphasize interactivity and animation to make financial changes feel tangible.
- Prioritize readability and simplicity over dense tables and complex charts.
- Maintain a cohesive visual language across all modules, from pre-retirement planning to retirement drawdown.

## Ideas for Charts and UI
- Savings and debts have a visual showing (or be able to play back/forecast) over time where a bucket or pile of money grows or shrinks according to your cash flows with clear indicators for contributions, withdrawals, and interest/accruals. Animated and fun. 
- Retirement projections show the impact of different CPP/OAS start ages, RRSP drawdowns, and market scenarios on your after-tax income and portfolio survival.
- Contribution room tracking for TFSA, RRSP, and FHSA is visualized with clear alerts when approaching limits.
- Quarterly snapshot history is displayed in an interactive table with drill-downs into cash flows, net worth, and tax calculations.