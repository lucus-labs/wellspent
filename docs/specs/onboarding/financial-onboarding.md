# Financial onboarding

## Status

**Future direction; not implemented or scoped for a release.** This document
captures candidates for the [onboarding area](README.md), not approved fields,
calculations or implementation slices. The first proposed feature is the
[household profile](household-profile.md).

## Problem and intended outcome

A household will need a way to enter, review and update relevant financial
information without gathering every statement before it can start. Later
feature specifications must define each workflow, field, validation rule and
acceptance criterion before implementation.

## Candidate information

| Area | Information to investigate | Considerations |
| --- | --- | --- |
| Income | Employment, self-employment and other income; owner, amount, frequency and timing. | Clarify gross versus net, indexing and missing information. |
| Spending | Current and retirement spending, recurring categories and one-time expenses. | Avoid counting housing or debt payments twice; distinguish estimates from known values. |
| Savings and investments | Account type, owner, balance and as-of date; later contribution room and cost base. | Canadian registered and non-registered accounts have different rules. |
| Debts | Balance, rate, payment, renewal and any associated property. | Capture frequency and effective dates; unknown is not zero. |
| Property and rentals | Ownership, value, costs, rental income and expenses; eventual sale details. | Rental support is planned early, but tax treatment requires separately verified rules. |
| Pensions and benefits | Per-person workplace pension details, CPP/OAS estimates, start timing and Canadian residence history. | Use statements where available; do not infer a full benefit from age. |
| Goals and assumptions | Retirement goals, inflation, returns, fees and planning horizon. | Keep facts separate from scenario assumptions and label estimates and sources. |

## Design constraints

Ask only for data used by a shipped feature. Allow users to return to and
correct information, and distinguish unknown, not applicable and zero when
the owning feature defines those states. Financial values must use decimal
types. Explain units, frequency and as-of dates where relevant.

Entering data alone must not suggest that a projection or advice is available.
Tax and benefit calculations need official sources, versioned data and
hand-checked reference cases; the present engine does not yet provide those
projections.

## Decisions for future feature specs

- Which input area provides the next useful standalone outcome?
- Which fields are required for that outcome, and which can be deferred?
- How should each field record ownership, dates, source and uncertainty?
- What can be entered manually, imported or updated later?
- What output is justified by the available engine and verified rules?
