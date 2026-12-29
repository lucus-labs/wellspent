## What and why

<!-- What changes, and what problem does it solve? -->

## Design and story

<!--
Skip this if AGENTS.md says the change needs neither. For a story, write these below this
comment, each on its own line:
- Design: and the approved design's number.
- Closes and the story's number. Close nothing else.
For an approved design with no feature, write its Design: line. You can close only that
design.
The gate rejects a pull request that closes a story, design, feature or epic without a
Design: line.
-->

## Risks

<!--
For guarded files with no design: what could go wrong, who would it affect, and how would
you undo it? The owner decides from this. Otherwise, write "None" or "See the design".
-->

## Checks CI can't do

<!--
For guarded files with no design, answer each one that applies. Otherwise, write "None" or
"See the design".
- Sign-in: which case changes, which test covers it, and what the security reviewer agent said. Leave out anything about a weakness that's already on main.
- Migrations: the sample rows added to the migration test.
- Calculations and tax data: the official source, the date it was checked, and the hand-calculated case it matches.
- New packages: why each one is needed, and its license.
- Removed packages: what used each one, and how you know nothing still needs it.
- Code copied from elsewhere: its source, version and license, and its entry in THIRD_PARTY_NOTICES.md.
- Checks and scripts: what each changed check did before, and what it does now.
-->

## What you can try

<!-- After this merges, what can someone do that they couldn't before, and how do they try it? If nothing, say why. If a bug that was already there stops part of it working, say which part, then write Known bug: and the number of its [Fix]. If it's a weakness that someone could use, write nothing about it here, and report it privately as SECURITY.md says. -->

## UX review

Tick everything this changes. Anything except the last option means a person checks the screens before merging.

- [ ] Wording about money
- [ ] Navigation
- [ ] New required fields
- [ ] Actions that delete or can't be undone
- [ ] None of these

## Checks

<!-- What did you run, and what happened? Say what you couldn't check. -->
