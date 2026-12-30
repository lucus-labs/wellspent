---
name: reference-packs
description: How to build a tax or money calculation from an official source, with a reference pack of worked examples as test fixtures. Use when a story or design includes a calculation or tax data.
---

# Reference packs

The owner doesn't give exact formulas. You research them. Every calculation gets a
**reference pack** before it is built, so the code is checked against someone else's answers.

## What a pack holds

One folder per calculation: `tests/reference/<calculation>/`. It holds:

- `SOURCE.md`:
  - the official source URL (the CRA, a provincial site, or the CRA's PDOC calculator),
  - the tax year, and the date you checked it,
  - what the calculation includes and leaves out,
  - how each example was produced (copied from the source, or run through PDOC).
- `examples.json`: 5 to 10 worked cases. Each has made-up inputs, the expected outputs and a
  note saying where it came from. Amounts are strings, never binary floats.

Tests in the engine read `examples.json` and compare. Tax rates and brackets go under
`src/taxdata/<year>/`, never in the pack.

## Who does what

- **Tech lead:** finds the source, writes `SOURCE.md` and the examples (or lists exactly
  which examples are missing), and names the pack in each story's **Sources and reference**.
  The pack's folder is guarded, so list it in the design's **Folders**.
- **Implementer:** builds the calculation to match every example, and adds nothing the
  source doesn't say.
- **QA:** checks the examples against the source, and that the screen shows the tax year
  and says it's an estimate.

## When to stop

Stop and ask the owner if:

- two official sources disagree,
- the source doesn't say whether something is included,
- an example from the source doesn't match your build and you can't see why.

Never guess, and never copy a formula from memory or from a non-official website.
