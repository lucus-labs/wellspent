---
name: designing-pages
description: Design or redesign a Wellspent web page or workflow using its product truth, design system, existing Vue patterns, and accessible interaction states.
---

# Designing pages

## Purpose and triggers

Use when creating or substantially redesigning a page, workflow, or feature screen in
`src/web/`.

## Required context

Read `src/web/DESIGN.md`, `PRODUCT.md`, and the relevant part of
`docs/design/ux-assessment.md`. Inspect the current feature, its API contract, shared shell,
related components, and tests before editing.

## Workflow

1. State the user's goal, task, and intended outcome. Identify capability, scope, or calculation
   boundaries that must be visible; never design copy that implies unsupported behavior.
2. Map the page hierarchy, primary action, supporting explanation, navigation context, and
   loading/empty/success/error/disabled/validation states that apply.
3. Compose with established layout and shared UI components. Preserve business logic, API
   contracts, data handling, and keyboard/focus behavior.
4. Implement responsive layouts and visible interaction feedback as part of the same change.
5. Review the rendered result at desktop, tablet, and phone sizes; run focused tests and the
   web build.
6. For budgeting, chart, or simulation work, follow the financial-view standards in `DESIGN.md`;
   identify periods, units, actual/target/projected values, assumptions,
   and accessible data alternatives without inventing unsupported product behavior.

## Constraints

- Use the design tokens and component conventions in `DESIGN.md`; do not add a competing
  design system or unsupported product claim.
- Keep money formulas and projections out of the frontend. Use synthetic data only.
- Product vision is not a feature specification or implementation claim; follow the approved
  brief and scope before building.
- Target WCAG 2.2 AA without claiming full conformance from automated checks.

## Validation and expected output

Check primary and recovery paths, keyboard focus, contrast, long content, and responsive
reflow. Deliver the page implementation, focused regression coverage, and a concise account
of validation and known gaps.
