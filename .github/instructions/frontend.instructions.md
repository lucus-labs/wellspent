---
applyTo: "src/web/**"
---

# Frontend instructions

Before changing the web app, read [`src/web/DESIGN.md`](../../src/web/DESIGN.md). Also read
[`PRODUCT.md`](../../PRODUCT.md) and [`docs/design/ux-assessment.md`](../../docs/design/ux-assessment.md)
when the change affects product claims, workflow hierarchy, or interaction design.

## Preserve the product and stack

- Keep the Vue 3 + Vite, Tailwind CSS 4, and local shadcn-vue-style components built on Reka UI.
- Follow the existing Vue composition, component, and feature-boundary patterns. Keep business
  rules, projections, and money calculations out of the web app.
- Preserve existing API payloads, sign-in behavior, saved-data semantics, focus management,
  and error recovery unless the approved task explicitly changes them.
- Wellspent is Canada-led. Make jurisdictional scope explicit and verify that calculations and
  data support the region represented. Never present the product as financial advice or imply
  guarantees or precision beyond its calculations.
- Use synthetic personal and financial data only.

## Design and interaction

- Reuse components from `src/web/src/components/ui/` and feature-level patterns before adding
  a variant, abstraction, dependency, or custom control.
- Use named design tokens and established layout patterns from `DESIGN.md`; do not add
  arbitrary colors, spacing, radii, shadows, or competing visual language.
- Support the light and dark themes defined in `DESIGN.md`. Check contrast, component states,
  status colors, and chart distinctions in both modes.
- Keep the next task and its relevant context clear. Use concise hierarchy and progressive
  disclosure without hiding material limitations or safety information.
- Design every changed workflow for loading, empty, success, error, disabled, and validation
  states as applicable. Preserve entered values on recoverable errors.
- Make controls keyboard-operable with visible focus, meaningful labels, correct semantics,
  accessible names, and status/error announcements. Target WCAG 2.2 AA; do not claim
  conformance from automated tests alone.
- Check narrow screens and long content by default. Keep controls readable and usable without
  horizontal scrolling, including at 360 CSS pixels and 200% zoom.
- Respect reduced-motion preferences and avoid motion that is not needed to communicate a
  state change.
- For financial charts, budgeting, and simulations, follow the product standards in
  `src/web/DESIGN.md`. Clearly distinguish actual/saved values, budget targets, and projections;
  show periods, units, assumptions, and uncertainty where relevant. Charts need a text summary,
  a structured data alternative, keyboard access, and meaning that does not depend on color.
- Keep projections and money formulas in `src/engine/`, not the web app. Do not choose a chart
  library or invent financial calculations before an approved feature requires them.

## Validation

- Run focused tests for the changed behavior and the relevant web suite when practical:
  `npm --prefix src/web run test:run`.
- Run `npm --prefix src/web run build` for frontend changes.
- Use Node.js 26 as selected by `.nvmrc`.
- For visible changes, inspect desktop, tablet, and phone layouts and relevant interaction
  states. Report what was and was not checked; tests do not replace browser or assistive-
  technology review.
