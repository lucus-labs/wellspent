---
name: ui-components
description: Build or change a shared Wellspent Vue UI component while preserving component contracts, design tokens, and accessible behavior.
---

# Shared UI components

## Purpose and triggers

Use when adding or changing reusable primitives or patterns under
`src/web/src/components/ui/` or a shared shell component.

## Required context

Read `src/web/DESIGN.md` and `.github/instructions/frontend.instructions.md`. Inspect existing
components, their call sites, component tests, and current Reka UI or class-variant patterns.

## Workflow

1. Identify the repeated user need and verify that an existing component cannot serve it.
2. Define the smallest explicit props, events, slots, and semantic contract.
3. Reuse tokens, local utilities, and existing primitives; avoid one-off styling props that
   create an uncontrolled variant system.
4. Implement keyboard, focus, disabled, validation, and status behavior appropriate to the
   control.
5. Update call sites and add focused tests for introduced behavior.
6. For a financial chart component, follow the chart standards in `DESIGN.md`, including a
   structured data alternative, keyboard-accessible interaction, clear units/period, and
   non-color cues. Add a charting dependency only when approved work requires it and it passes
   the project's dependency review.

## Constraints

- Keep data flow explicit and preserve current component boundaries unless they obstruct the
  behavior.
- Do not add a dependency or custom control when an established primitive fits.
- Do not use color as the only state cue; preserve visible focus and accessible names.

## Validation and expected output

Run the component tests and relevant consumer tests, then the production build. Report the
component contract, affected consumers, and any behavior not exercised.
