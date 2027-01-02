---
name: Wellspent
description: A Canada-led household planning interface grounded in clear records and explicit limits.
colors:
  brand-ink: "#12323d"
  brand-paper: "#f4f6f1"
  brand-green: "#245d58"
  brand-gold: "#d4ad4a"
  brand-muted: "#bdd2ca"
  background: "#f1f5f1"
  foreground: "#17323a"
  card: "oklch(1 0 0)"
  card-foreground: "#17323a"
  primary: "#12323d"
  primary-foreground: "#f4f6f1"
  secondary: "#e5efe9"
  secondary-foreground: "#17323a"
  muted: "#edf2ee"
  muted-foreground: "#52666d"
  accent: "#e5efe9"
  accent-foreground: "#17323a"
  border: "#d7e1dc"
  input: "#718a80"
  ring: "#245d58"
  destructive: "#b42318"
  success: "#245d47"
  warning: "#725400"
  info: "#245d58"
typography:
  display:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "3rem"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 600
    lineHeight: "2.5rem"
    letterSpacing: "-0.025em"
  title:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: "1.75rem"
  body:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: "1.25rem"
rounded:
  sm: "3.6px"
  md: "4.8px"
  lg: "6px"
  xl: "8.4px"
  2xl: "10.8px"
  3xl: "13.2px"
  4xl: "15.6px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-outline:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-destructive:
    textColor: "{colors.destructive}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "40px"
  button-link:
    textColor: "{colors.primary}"
    rounded: "{rounded.md}"
    padding: "0 8px"
    height: "32px"
  input:
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
    padding: "4px 10px"
    height: "32px"
  record-panel:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "0px"
    padding: "20px"
  status-badge:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    rounded: "{rounded.4xl}"
    padding: "2px 8px"
    height: "20px"
  navigation-current:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "0px"
    padding: "0 4px"
    height: "58px"
---

# Design System: Wellspent

## Overview
**Creative North Star: "Household Record"**

Design a calm, capable household finance experience that makes everyday money choices and
long-term planning easier to understand. Use the record metaphor to make information, ownership,
period, and scope legible—not to add ceremony or imply authority. The interface should feel
practical, respectful, and reassuring without looking like a trading terminal, generic analytics
dashboard, or literal archive.

**Key Characteristics:**
- Canadian households and their varied planning contexts are the product's center.
- Records, budgets, visualizations, and scenarios share clear labels, scope, and task actions.
- Deep blue-green, mineral neutrals, thin borders, and small gold cues carry the hierarchy.
- No faux stamps, file-folder motifs, seals, or decorative data glyphs.

**The Actual-Target-Projection Rule.** Keep observed activity, user-defined targets, estimates,
and modelled projections distinct in labels and visual encoding. Do not make a completed entry
look like a forecast, recommendation, or guaranteed plan.

**The Scope-Stays-Beside-the-Record Rule.** Keep household, jurisdiction, period, and other
material scope beside the data or task they qualify, then preserve that relationship on narrow
screens.

## Colors and themes

Support both light and dark themes as first-class presentations of the same visual identity.
Use semantic tokens for foregrounds, surfaces, borders, controls, focus, and status so components
remain legible and coherent in either theme. Respect the operating-system preference by default;
if a user theme preference is offered, let it take precedence and keep the choice predictable.
Theme changes must not alter content, hierarchy, or meaning.

The light palette pairs blue-green ink and muted mineral surfaces. Gold is a small navigational
cue, while status colors remain semantic and text-labeled.

### Primary
- **Deep blue-green ink** (#12323d): primary actions, the dark-theme header, and the strongest brand emphasis.
- **Record green** (#245d58): interactive accent, focus ring, and contextual emphasis.
- **Restrained gold** (#d4ad4a): small active-navigation or scope marker; never the sole status signal.
- **Paper** (#f4f6f1): light-theme header background, dark-theme header foreground and primary foreground.
- **Pale ground** (#f1f5f1): light page background.

### Secondary
- **Mineral wash** (#e5efe9): secondary controls and quiet emphasis; accent uses the same value.
- **Soft mineral** (#bdd2ca): supporting brand tone.

### Neutral
- **Record text** (#17323a): primary reading text and card text.
- **Card white** (oklch(1 0 0)): card and popover surface in light mode.
- **Soft field** (#edf2ee): muted surface.
- **Muted text** (#52666d): descriptions and secondary data labels.
- **Fine rule** (#d7e1dc): borders and separators.
- **Field outline** (#718a80): input border.

### Semantic
- **Success** (#245d47): successful or complete state.
- **Warning** (#725400): incomplete or attention-needed state.
- **Destructive** (#b42318): destructive actions and errors.
- **Information** (#245d58): informational emphasis, sharing the green accent.
- **Focus** (#245d58): visible focus ring in light mode.

### Dark theme

Use a deep blue-green ground (#102329) with light reading text (#edf3ef); cards and popovers use
#17323a. Primary actions use #71cbb8 with #102521 foreground; secondary and muted surfaces use
#233d42; accent surfaces use #2a484c; muted text is #b7c9c4; borders are #345157; inputs use
#91aaa2; and the focus ring is #9fe0d0. Use #9fdbd8 for contextual brand-green emphasis where
it needs to read on dark surfaces. Semantic colors become destructive #ffb4a9, success #9bd7b0,
warning #f0d98a, and information #9fdbd8. Assign each token by role in both themes; do not
assume the light palette can be mechanically inverted.

Check text, controls, focus indicators, charts, status colors, disabled states, and overlays in
both themes. Maintain sufficient contrast and visible component boundaries without relying on
brightness alone. Financial chart series must remain distinguishable in either theme and remain
separate from semantic success, warning, and error colors.

**The Text-Names-Status Rule.** A badge or alert uses readable status wording; color reinforces the state but does not encode it alone.

## Typography
**Display / Body / Label-Mono Fonts:** Use `ui-sans-serif, system-ui, sans-serif` for headings,
body copy, labels, and controls. Keep the tone direct and human, with hierarchy supplied by size,
weight, and spacing rather than a decorative font. Use tabular numerals for financial values;
reserve monospace for compact technical identifiers when it materially improves scanning.

### Hierarchy
- **Display** (600, 3rem, 1 line-height, -0.025em tracking): large page title at wide sizes; it reduces to 2.25rem on small screens.
- **Headline** (600, 2.25rem, 2.5rem line-height, -0.025em tracking): compact page and welcome heading when not using the larger responsive size.
- **Title** (600, 1.25rem, 1.75rem line-height): feature and record section headings.
- **Body** (400, 1rem, 1.5 line-height): default reading text and entered values.
- **Label** (500, 0.875rem, 1.25rem line-height): form labels and secondary task labels.

Small utility text also appears at 0.75rem and 0.625rem, notably in metadata and compact uppercase scope labels. Keep critical instructions, errors, amounts, and status wording at comfortable reading sizes; tiny uppercase metadata is not a pattern to expand or use as the only label.

## Layout
Use a centered, fluid content column with full-width shell backgrounds and a maximum content
width near 1192px. Use 16px minimum side gutters, increasing to 32px on wider screens. Establish
clear page-title and section hierarchy; use generous page-start spacing, approximately 24px
between major sections, and 16px between related controls or panels.

Use the existing responsive tiers (`sm` 640px, `md` 768px, `lg` 1024px, and `xl` 1280px) unless
an approved design establishes a shared alternative. Let forms, records, charts, and navigation
reflow in reading order. Keep scope and its data together; use a labeled, locally scrollable
container for inherently wide data rather than causing page-wide horizontal overflow. Test
layouts at 360 CSS pixels and 200% zoom.

Use the 4px Tailwind spacing unit as the underlying rhythm. Common composed values include 8px control gaps, 12–16px local gaps, 20px panel padding, 24px section spacing, and 32px desktop gutters. Keep long text and user-entered values shrinkable and wrapping; use tabular numerals for money. Prefer the existing semantic `dl` record layout and table structure over a bespoke dashboard grid.

## Elevation & Depth
Build hierarchy with typography, spacing, surface contrast, and fine borders. Keep ordinary
panels flat; use elevation only when it clarifies a real layer such as a menu or dialog.

**Shadow Vocabulary:** none by default. If a floating layer needs elevation, use a soft,
restrained shadow that is consistent across the interface.

## Shapes
Use a 6px base radius with smaller and larger steps derived from it. Keep controls and ordinary
cards compact, inputs and alerts comfortably rounded, and status badges pill-shaped. Use
square-cornered panels only when they clearly express a distinct record or boundary. Keep
borders fine; avoid hard-offset shadows, ornamental clipping, and one universal card shape.

## Components
**Buttons.** Compact, text-first controls with an obvious primary action and low-drama
alternatives. Target a 40px default height with 16px horizontal padding and a 32px compact size.
Use established primary, outline, secondary, ghost, destructive, or link variants rather than
styling ad hoc. Provide a visible 3px focus ring. When actions are unavailable or pending,
communicate that state accessibly and prevent duplicate submissions without unexpectedly
removing keyboard focus.

**Navigation.** Use a clear application shell with stable global navigation and task-level
destinations grouped by user intent. Make the active destination visible with more than color
and expose it semantically (for example, `aria-current="page"`). Keep account and session actions
distinct from household planning destinations.

**Cards and record panels.** Use fine borders, clear headings, and grouped header/content/action
areas. Keep primary actions with the record or task they affect. Organize dense facts as labeled
records, not decorative tiles; keep their period, jurisdiction, and household scope visible.

**Inputs and field groups.** Put labels above controls and helper text beside the relevant field.
Use full-width controls within their field and native controls when they fit the task. Group
related fields with fieldsets and legends. Associate descriptions and errors with
`aria-describedby`; mark invalid controls with `aria-invalid`.

**Data views.** Use definition lists for compact label/value records and semantic tables for
relational data. Use tabular numerals for amounts. Give every financial view a clear period,
currency, household scope, and comparison basis. Distinguish observed values, targets, and
projections without requiring users to infer their meaning.

## Financial views: charts, budgets, and simulations

Apply these standards to the product's household budgeting, financial visualization, and
retirement-planning experiences. Use them as goals for every approved implementation; do not
invent data, calculations, or product promises to fill a visual.

**The Accessible-Chart-Equivalent Rule.** Every chart has a concise text summary and structured
data alternative; interactive details are keyboard-accessible and meaning never depends on color
or hover alone.

### Financial charts

- Choose a chart for the question and data shape: bars for comparisons, pie or donut only for a small, meaningful part-to-whole view whose categories share one total, and Sankey only when widths represent real, labeled flows between explicit stages. Prefer a sorted bar chart when many small slices would be hard to compare.
- Label the measure, units/currency, period, scope, and comparison basis. Make scale and baselines visible; magnitude bars start at zero unless a justified alternative is clearly disclosed. Never use 3D, perspective, decorative gradients, or cropped marks that distort comparison.
- Establish shared chart-series tokens when the first chart feature is built. Keep series colors distinct from semantic success, warning, and error colors; pair color with direct labels, shapes, patterns, or position so meaning never depends on color alone.
- Every chart has a concise text summary and a structured data alternative, such as a table. Interactive details must be reachable without hover or pointer-only gestures, and selected/highlighted states must be announced and visibly identifiable.
- Preserve the data's time order and units. Do not mix currencies, nominal and inflation-adjusted values, or actual and projected values without explicit labels and a clear comparison basis.
- At narrow widths, keep axes, labels, and legends readable. Reflow or simplify the view and keep a scoped data-table alternative; do not create page-wide horizontal overflow or hide values behind hover.
- Represent loading, no data, partial data, and errors explicitly. A missing value is not zero, and an empty chart must explain what data or action is needed rather than display invented sample values.
- Choose any charting technology through the approved implementation process, evaluating Vue
  compatibility, keyboard and screen-reader access, responsive behavior, licensing, security,
  and bundle cost.

### Day-to-day budgeting

- Make the period and household scope explicit. Distinguish actual spending from a budget target and from any estimate; keep category, currency, and total relationships understandable.
- If filters, exclusions, or timing change what a total means, keep that context adjacent to the number. Do not rely on warning colors or celebratory states to explain whether a budget is met or exceeded.
- Support quick, clear entry without sacrificing validation, save feedback, or recoverability. Preserve entered values after recoverable errors and state whether a value was saved, is still being edited, or is only a target.

### Retirement planning and simulation

- Separate user-provided assumptions from calculated outcomes. Label the scenario, time horizon, as-of date, currency, and whether values are nominal or inflation-adjusted whenever the model supports that distinction.
- Show uncertainty or ranges only when the underlying calculation supports them; do not invent confidence bands or false precision. Explain material assumptions in plain language and make scenario differences easy to compare.
- Present results as modelled estimates, never guaranteed outcomes, personalized recommendations, or financial advice. Put formulas and projections in `src/engine/`, use `Decimal` for money, and provide the required official-source reference pack for each calculation.

**Badges and alerts.** Badges are short text labels with a border or quiet fill; complete and needs-details states use success and warning treatment with their words intact. Alerts use bordered, rounded panels; destructive alerts carry the error wording and retry action when recovery is possible. Notices and saved outcomes use persistent status text announced with `role="status"`; errors use alert semantics or field-level error text as appropriate.

**Disclosures.** Guidance uses native `<details>` and `<summary>` with a quiet muted fill and thin border. Preserve native keyboard and disclosure behavior; keep the summary wording actionable and the expanded explanation close to the relevant task.

**Loading, empty, and unavailable states.** Use concise status text and a restrained progress
indicator when needed. Empty states explain what is absent and the next useful action. On failure,
explain what could not be completed and offer recovery when possible. Distinguish unavailable
calculations from zero values; never substitute invented data.

**Validation, confirmation, and success.** Keep validation beside its field, set invalid state
programmatically, explain the reason in text, and move focus only when the interaction permits it.
Announce save and delete outcomes through persistent status regions. Confirm consequential
actions with a clear statement of impact and named confirm/cancel actions. During network work,
prevent duplicate actions without losing the user's place or entered values.

**Iconography.** Use small Lucide Vue icons only when they improve recognition; pair icons with
text where meaning is not universally clear. Hide decorative icons from assistive technology,
and give icon-only controls an accessible name. Do not add emoji, Unicode glyphs, or decorative
data symbols.

**Responsive behavior.** Let panels and forms stack, controls wrap, and long labels break
naturally. Preserve content order and keep scope close to its data. Do not hide instructions or
status text to save space. For dense tables, retain semantic structure in a labeled local scroll
container rather than squeezing columns until text becomes unreadable. Charts must keep units,
axes, and labels legible on small screens; offer the structured data alternative when a chart
cannot reflow clearly.

**Accessibility target.** Target WCAG 2.2 AA. Build semantic structure, keyboard operation,
visible focus, accessible names and descriptions, text-based status, sufficient contrast,
reflow, and reduced-motion behavior into each journey. Validate rendered flows with keyboard
use, contrast checks, zoom, and assistive technology; source inspection and automated scans alone
do not establish conformance.

**Motion.** Keep feedback brief and purposeful. Do not use decorative animation to make a task
feel complete or a financial result feel more certain. Respect `prefers-reduced-motion` and
ensure no meaning depends on animation.

## Do's and Don'ts
### Do:
- **Do** keep Canada-led planning context and relevant jurisdictional scope explicit.
- **Do** use semantic color roles and keep status wording visible in both themes.
- **Do** keep saved facts, temporal period selectors, and task actions grouped as records.
- **Do** use existing UI primitives and utility spacing before creating a new visual variant.
- **Do** preserve keyboard focus, accessible names, error descriptions, and status announcements in state changes.
- **Do** distinguish actual, target, and projected values, and expose chart units, period, assumptions, and accessible data alternatives.
- **Do** use synthetic examples only in screenshots, tests, and documentation.

### Don't:
- **Don't** imply that a visualization is advice, a guarantee, or more precise than its calculation supports.
- **Don't** make chart interpretation depend on color, hover, unexplained scales, or hidden assumptions.
- **Don't** add unsupported claims about performance, privacy, security, or outcomes.
- **Don't** use gold, badges, icons, or color alone to convey an important state.
- **Don't** add shadows, faux archival props, decorative data glyphs, or system display fonts as house style.
- **Don't** make compact uppercase page metadata the sole explanation of a task or promote it into a reusable decorative kicker.
- **Don't** claim WCAG 2.2 AA conformance without appropriate validation.
