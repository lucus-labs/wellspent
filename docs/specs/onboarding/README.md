# Onboarding

## Status

**Proposed feature area.** The application has sign-in and a household
authorization record, but no planning profile or financial onboarding. These
specifications do not authorize implementation or imply a retirement
projection exists.

## Outcome

A person can progressively provide and maintain the information needed to plan
for their household, understand what is missing and return when ready to add
more. The initial product scope is one household in Alberta, in English, with
support for an individual or couple.

## Feature map

| Feature | Purpose | Status |
| --- | --- | --- |
| [Household profile](household-profile.md) | Save and revisit the people included in the plan and their basic retirement timing. | First proposed feature |
| [Financial onboarding](financial-onboarding.md) | Gather financial inputs as the relevant planning features become available. | Future direction; scope and sequence not approved |

Other features can be added here as the product grows. Profile details are
defined in the household profile specification; financial requirements belong
in their own feature specifications rather than being duplicated here.

## Experience principles

- Start with a useful, small amount of information and explain why it is
  requested. Do not require a complete financial inventory up front.
- Let authorized household members save progress, return to it and revise it.
  Explain that the profile is shared.
- Distinguish missing, unknown, not applicable and zero when financial
  features need those meanings. Do not silently turn an unknown into an
  estimate.
- Show which information is incomplete without presenting profile completion
  as a complete retirement plan or a reliable projection.
- Collect a field when a shipped feature uses it, not merely because a future
  feature might need it. Keep household facts separate from scenario
  assumptions.
- Protect sensitive data: do not ask for a Social Insurance Number or bank
  account number. Describe who can access saved information and avoid putting
  private data in logs or URLs.
- Preserve access to account and administration screens. Sign-in remains
  administrator-configured and is not public registration.

## Boundaries and dependencies

The initial household profile does not include financial amounts, projections,
tax calculations, dependants, invitations, imports or backup. Later onboarding
must not promise a projection until the necessary engine, sourced Canadian
rules and reference cases exist. Encrypted backup and restore remains
[separately specified](../../encrypted-backup-restore.md).

Implementation goals and slices need their own issues. Changes to guarded
database, migration or API registration files require an owner-approved Tier 2
plan under the [factory guide](../../../factory/README.md).

## Research

Reviewed on 2026-12-28; these sources inform the experience, not Canadian tax
rules or claims about a hands-on product test.

- [ProjectionLab: Getting Started](https://projectionlab.com/help/how-to-get-started)
  uses a guided household and financial walkthrough, accepts rough information
  and allows later editing. It also offers example and blank starts; neither is
  committed for Wellspent's first feature.
- [Adviice: Creating Your First Plan](https://help.adviice.ca/article/486-advisor-guide-creating-your-first-plan)
  separates discovery, foundation and planning, and makes later questions
  relevant to the profile.
- [Boldin: What information do I need to get started?](https://help.boldin.com/en/articles/18451222-what-information-do-i-need-to-get-started)
  provides a preparation checklist but says its initial onboarding cannot save
  midway. Wellspent's proposed profile instead supports resuming.
- [Canadian Retirement Income Calculator](https://www.canada.ca/en/services/benefits/publicpensions/cpp/retirement-income-calculator.html)
  identifies statements and residency history that can inform later benefit
  inputs, and describes its results as estimates.
- [ProjectionLab: Plan in Canada](https://projectionlab.com/help/plan-in-canada)
  illustrates per-person benefits, account ownership and couple-specific
  settings. Product defaults are not authoritative Canadian rules.
- Existing [MoneyMatter research](../../research/moneymatter-research.md)
  identifies tracking as a later reference, not a substitute for a Canadian
  retirement engine.
