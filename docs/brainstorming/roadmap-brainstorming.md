
2. Canadian-Specific Feature Blueprint for Your Build

If you want your personal project to stand out from generic US-centric apps, target these four tiers of Canadian financial logic:

Tier 1: Canadian Budgeting & Multi-Currency Cash Flow

• CAD / USD Dual-Currency Engine: Many Canadians hold US-listed ETFs or cross-border bank accounts. Support native multi-currency net worth tracking with historical/live Bank of Canada FX rates.
• Canadian Banking Data Ingestion: Build clean CSV/OFX parsers tailored to the export formats of the Big 5 banks (RBC, TD, BMO, Scotiabank, CIBC), Wealthsimple, and Questrade (or integrate via Flinks/Plaid).
• (nice to have) Pre-Authorized Debit & Bill Calendar: Track irregular Canadian billing cycles (bi-weekly mortgage payments, semi-annual property taxes, annual RRSP/TFSA lump-sum contributions).

Tier 2: Registered Account & Contribution Room Tracking

• Contribution Limit Ledgers: Track cumulative and annual limits for:
	• TFSA: Auto-calculate lifetime room based on birth year and historical annual limits, plus re-added room on January 1st following withdrawals.
	• RRSP: Track 18% of prior-year earned income up to the annual CRA maximum, minus Pension Adjustments (PA).
	• FHSA (First Home Savings Account): Track the $8,000 annual / $40,000 lifetime limits and the 1-year carry-forward rule.
	• RESP: Track contributions against the $2,500/year threshold to maximize the 20% CESG grant ($500/yr up to $7,200 lifetime).
• Account Conversion Rules: Automatically enforce mandatory conversion of RRSP to RRIF and LIRA to LIF at age 71, applying CRA age-based minimum withdrawal percentages (and provincial LIF maximums).

Tier 3: Government Benefits & Canadian Tax Engine

• CPP / QPP & OAS Modeling:
	• Calculate early reduction (-0.6% per month before 65, up to -36% at age 60) vs. deferral enhancement (+0.7% per month after 65, up to +42% at age 70) for CPP.
	• Calculate OAS deferral (+0.6% per month after 65, up to +36% at age 70) plus the 10% automatic OAS boost at age 75.
	• Model GIS (Guaranteed Income Supplement) eligibility for low-income retirees.
• Federal & Provincial Tax Brackets: Year-by-year tax calculations incorporating federal and provincial brackets (including surtaxes where applicable, like Ontario/PEI), Basic Personal Amount, and the Age Amount tax credit at 65+.
• Investment Tax Treatment: Distinct tax math for Canadian Eligible Dividends (gross-up and Dividend Tax Credit), Capital Gains (inclusion rates), and Foreign Income/Interest (100% taxed at marginal rates).
• OAS Recovery Tax (Clawback) Calculator: Automatically calculate the 15% clawback when net world income exceeds the annual CRA threshold.

Tier 4: Professional Decumulation & Estate Features

• Withdrawal Sequencing & RRSP Meltdown: Build rulesets to test drawing down RRSPs early (e.g., ages 60–70) to fill lower tax brackets before CPP, OAS, and mandatory RRIF minimums push income into clawback territory.
• Pension Income Splitting: For 2-person households, automatically model splitting up to 50% of eligible pension/RRIF income (at age 65+) to equalize marginal tax brackets and reduce OAS clawbacks.
• Final Tax Return & Estate Value: Model the deemed disposition of all registered accounts (RRSP/RRIF taxed as ordinary income in the year of death unless rolled over to a surviving spouse) and accrued capital gains on non-registered assets/cottages to show true After-Tax Estate Value.
If you'd like to dive into the implementation details, let me know:
• Your province of residence (for exact provincial tax brackets and LIRA/LIF rules)
• Your household setup (single vs. couple for pension splitting, or if you have a CCPC/corporation)
• Your preferred tech stack (e.g., Python/FastAPI, TypeScript/Next.js, local SQLite)
I can help you structure the database schema or write the CRA tax and RRIF withdrawal calculation logic.
