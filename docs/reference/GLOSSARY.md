# Household Finances

A single household's financial system: it turns exported bank and card statements into an understanding of where money goes, then grows into budgeting, savings and retirement planning.

## Language

**Household**:
The one financial unit this system serves: Lucus, Tracey and their children, sharing a single view of everything.
_Avoid_: Family, tenant, user

**Member**:
An adult of the **Household** who signs in; every Member has the same full access, and their identity is recorded only to show who made a change.
_Avoid_: User, admin, owner

**Cardholder**:
The person named on a card **Account**; used only to attribute **Transactions** for analysis, never to hide anything from the other adult.
_Avoid_: Owner, user

**Account**:
A place the **Household** holds money or debt, whose activity arrives as an **Import** or whose balance is recorded at a point in time.
_Avoid_: Bank, card (as generic terms)

**Transaction**:
A single dated movement of money on an **Account**, as listed in an exported statement.
_Avoid_: Entry, line item, payment

**Money-movement type**:
The single primary classification of a **Transaction** as Income, Spending, or Transfer. A **Transfer** can also be marked as a savings contribution without becoming Spending.
_Avoid_: Transaction class

**Provisional income**:
An incoming amount treated as **Household** income only because the other side of a possible internal **Transfer** is not yet visible; it is unverified until the source **Account** is imported.
_Avoid_: Verified income

**Income source**:
The person, employer, or other origin responsible for a **Household** income **Transaction**; distinct employers remain distinct sources when employment changes.
_Avoid_: Payee

**Categorization rule**:
A reusable description of which **Category** and money-movement class to assign when a **Transaction** matches a known merchant or pattern.
_Avoid_: AI categorization

**Import**:
One ingestion of an **Account**'s exported statement file; successive Imports may overlap in dates.
_Avoid_: Sync, upload

**Import deduplication**:
When an **Import** overlaps previously imported activity, identical statement rows are not counted again, while repeated identical rows within an export retain their observed count.
_Avoid_: Duplicate filtering

**Review queue**:
The short list of **Transactions** left after an **Import** that need a human decision, such as an unrecognised merchant or an unmatched transfer.
_Avoid_: Inbox, backlog

**Coverage**:
How completely the **Household**'s money movements can be traced through the **Accounts** that have been imported, shown so that gaps (for example a missing Amex export) are visible instead of silently skewing totals.
_Avoid_: Completeness, accuracy

## Budgeting

**Category**:
A spending label shared by the **Budget** and actual spending, such as Groceries or Costco. Each purchase has one category for its full amount; the starting categories come from the household workbook and can be edited.

**Spending tier**:
A group of **Categories** based on how readily the **Household** can change the spending: Solids are hard to change, Liquids can be adjusted, and Gases can be cut back if needed.

**Budget**:
The **Household**'s pay-yourself-first plan: income is allocated first to fixed obligations, then to savings targets, and whatever remains is **Safe-to-spend**.
_Avoid_: Envelope budget, zero-based budget

**Safe-to-spend**:
The **Household**'s planned monthly allowance from take-home income after reserving fixed costs, set-asides for irregular bills, savings and investments. It is not an account balance or the amount still unspent this month.
_Avoid_: Surplus, discretionary

**Baseline**:
The expected spending level for a category, calibrated from actual **Transactions** rather than assumed.
_Avoid_: Estimate, assumption
