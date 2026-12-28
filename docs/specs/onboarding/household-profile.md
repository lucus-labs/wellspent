# Household profile

## Status

**Proposed; not implemented.** This is the first feature in the
[onboarding area](README.md). Its product direction does not replace an
owner-approved Tier 2 implementation plan.

## Problem and outcome

An authorized household member needs a place to establish who the retirement
plan concerns, save incomplete work and update those details later.

## Scope

The profile supports one or two adults in the existing household. Each has a
name and birth date and may have a retirement age. Alberta is the supported
launch jurisdiction; no province selector is proposed in this feature.

This feature does not collect financial amounts, add dependants, create or
invite login accounts, calculate benefits or produce a projection. A person in
the plan is not automatically an application user. Access management remains
separate.

## Workflow

1. After sign-in and any required password change, the user can open the
   household profile without losing access to account or administration
   screens. Explain the Alberta limitation and that authorized household
   members share and can edit the profile.
2. The user enters an adult's name and birth date. They can save an incomplete
   draft and resume it after refresh, sign-out or a later sign-in. Another
   authorized household member can resume the same saved draft.
3. The user may add a second adult and provide their details separately. A
   second adult may be removed only after confirmation and only when no
   associated financial records exist. Never silently delete related financial
   records.
4. The user may enter, change or clear an optional retirement age for each
   adult. It is a planning target, not a benefit eligibility age or a forecast.
5. The same saved profile remains available for editing after onboarding.
   Clearly show save success, incomplete required information and errors.

If a save is stale because another member changed the profile, reject it
without overwriting the newer version. Explain the conflict, preserve the
editor's unsaved input and offer a reload with a warning before replacing it.
Do not silently treat an unsuccessful save as successful.

## Information and validation

| Information | Requirement |
| --- | --- |
| Name | Required for each included adult before the profile is complete; reject empty or whitespace-only names. |
| Birth date | Required for each included adult before the profile is complete; reject invalid or future dates. |
| Retirement age | Optional and separately editable for each adult; unknown can remain blank. The supported range remains an open decision. |
| Household association | Associate the profile with the existing authorized household; do not treat a client-supplied household identifier as authority. |

A draft may omit required information. A profile is complete only when each
included adult has a valid name and birth date. Retirement age is not required.
Completion refers only to the profile, not to financial readiness.

## Privacy and access

- Any active, authorized household account may read and edit the shared
  profile. Recheck the session and household authorization for each request;
  protect changes using the existing CSRF mechanism.
- Save progress on the server, not in browser storage or URLs. Avoid names,
  birth dates and financial information in application logs and error details.
  Show accessible, understandable errors without exposing sensitive data.
- Existing database persistence and operator-managed backups may contain
  profile data. Do not represent encrypted backup as implemented; it is
  [separately specified](../../encrypted-backup-restore.md).
- Use invented data in tests and examples; do not commit real household data.

## Acceptance criteria

1. An authorized member can save a draft for one adult, sign out, sign in and
   resume it with saved details intact.
2. A second authorized member sees and can update the same profile. An
   unauthenticated, inactive or unauthorized account cannot read or change it.
3. Required missing or invalid fields are identified; the profile is complete
   only when all included adults have valid names and birth dates. A missing
   optional retirement age does not block completion.
4. The user can add a second adult, edit their details independently and
   remove them only after confirmation. Removal is blocked when dependent
   financial records exist, without deleting those records.
5. The user can set and clear each adult's retirement age without changing the
   other adult's value.
6. Concurrent edits, including simultaneous first saves, do not silently
   overwrite one another. A stale save is rejected and unsaved input is not
   discarded without warning.
7. Save failures, session expiry and invalid input are visible and recoverable;
   controls and errors are keyboard accessible and have clear labels.
8. The screen says that completing the profile is not a retirement projection
   or a completed financial plan.

## Dependencies and verification

The existing household and authentication boundary must remain intact.
Persisted profile data requires database access through the public module
boundary and migrations that preserve existing data. The implementation plan
must cover migration sample rows, household authorization, CSRF, conflict
handling and same-origin browser behavior. An owner reviews the affected
navigation, required fields and removal confirmation.

Financial records do not yet exist. Before a future feature introduces a
relationship to a planning person, it must enforce the removal restriction
transactionally; deleting a profile person must not cascade into financial
records.

## Open decisions

- What retirement-age range should the product accept? Do not infer this from
  CPP or OAS eligibility ages.
- What are the exact labels and screen layout? They must satisfy the workflow
  and accessibility requirements above.
