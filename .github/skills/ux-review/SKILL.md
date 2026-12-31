---
name: ux-review
description: Review a Wellspent interface for task clarity, information hierarchy, navigation, interaction feedback, and recoverability with evidence-based findings.
---

# UX review

## Purpose and triggers

Use when asked to assess, critique, or prioritize UX for a Wellspent web screen or workflow.

## Required context

Read `PRODUCT.md`, `src/web/DESIGN.md`, and the relevant sections of
`docs/design/ux-assessment.md`. Inspect the actual implementation, tests, and rendered
workflow when a safe running copy is available.

## Workflow

1. Identify the user, task, entry point, supported states, and evidence source.
2. Follow the workflow in order, checking navigation, hierarchy, labels, primary actions,
   feedback, error recovery, and responsive behavior.
3. Separate observed facts from hypotheses and untested assumptions.
4. Rank material findings by user impact and implementation risk; cite the relevant source
   or observed state.
5. Recommend the smallest change that resolves the demonstrated friction.
6. For financial views, check that actuals, targets, and projections are distinct; periods,
   units, assumptions, and uncertainty are visible; and charts have an accessible data
   alternative. Use product goals to guide the review, and ground claims in observed behavior
   or user evidence rather than assuming a planned capability is implemented.

## Constraints

- Do not invent personas, research results, product capabilities, or user problems.
- Do not treat screenshots from an old change as evidence of the current UI without checking
  the current source.
- Do not turn a UX review into an unsolicited redesign or change business behavior.

## Validation and expected output

Return prioritized findings with evidence, impact, and a concrete recommendation. State which
workflows, devices, and states were not inspected.
