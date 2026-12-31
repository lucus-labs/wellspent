# UX direction and quality targets

This document defines the experience Wellspent should deliver. It is a product and design
target, not a feature inventory or a snapshot of a particular release. Feature scope and
acceptance criteria belong in the approved feature, design, and story issues.

## Product and people

Wellspent is a Canada-led, self-hosted household money tool for managing day-to-day budgets,
understanding financial patterns, and planning for retirement. Design for Canadian households
with varied financial confidence, shared responsibilities, and different planning horizons.
Avoid assumptions about household structure or province and territory.

## Experience outcomes

- **Manage everyday money:** make periods, income, spending, categories, and user-defined budget
  targets straightforward to review and update.
- **Understand financial patterns:** use charts that answer specific questions, help compare
  values and relationships, and provide an equally accessible way to inspect the data.
- **Explore long-term possibilities:** let people compare retirement scenarios by changing
  explicit assumptions and understanding how those assumptions affect modelled outcomes.
- **Move between horizons:** connect day-to-day records, budget progress, and long-term planning
  without obscuring which values are actuals, targets, estimates, or projections.
- **Act with confidence:** make scope, units, timing, feedback, and recovery clear without
  presenting Wellspent as a financial adviser.

## Information and interaction principles

1. **Orient people before asking for action.** Name the task, household scope, period, and
   relevant jurisdiction where they shape an answer.
2. **Make comparisons self-explanatory.** Keep measure, currency, time basis, and comparison
   method close to the values or visualization.
3. **Use progressive disclosure.** Keep the main decision visible; reveal technical
   assumptions, details, and explanations when they are useful.
4. **Prefer clear labels to decoration.** Use hierarchy, grouping, and concise language to help
   people recognize what they can do and what a result means.
5. **Give feedback and recovery.** Design loading, empty, success, error, disabled, validation,
   and confirmation states for each relevant task. Preserve user input after recoverable
   failures.
6. **Keep the user in control.** Make assumptions and consequential actions reviewable; do not
   silently alter a target, scenario, or saved value.
7. **Use respectful, non-judgmental language.** Budget progress is information, not a moral
   score. Avoid shame, pressure, or celebratory framing that misrepresents a financial result.

## Financial-view standards

### Budgeting

- Make household scope and budget period explicit.
- Distinguish actual activity, user-defined targets, and estimates in both language and visual
  treatment.
- Keep category, currency, totals, timing, and any exclusions understandable.
- Make data entry efficient while providing validation, save feedback, and recoverability.
- Explain what a status or total means; never rely on warning or success color alone.

### Charts

- Choose chart form for the data and question: bars for comparisons; pie or donut only for a
  small, meaningful part-to-whole view; Sankey only for actual, labeled flows between explicit
  stages.
- Label measure, units or currency, period, household scope, and comparison basis. Use
  appropriate scales and disclose any non-zero magnitude baseline.
- Provide a concise text summary and structured data alternative, such as a table.
- Make interactive details keyboard-accessible and announced; do not depend on hover or color
  alone to communicate values or state.
- Preserve time order and distinguish currencies, nominal versus inflation-adjusted values,
  actuals, targets, and projections.
- Design loading, partial-data, empty, and error states. Missing data is not zero, and examples
  must not be mistaken for real household information.

### Retirement planning and simulation

- Separate user-provided assumptions from calculated outcomes.
- Identify scenario, time horizon, as-of date, currency, and nominal or inflation-adjusted
  basis when relevant.
- Explain material assumptions in plain language and make scenario differences easy to compare.
- Show uncertainty only when the underlying calculation supports it; avoid false precision.
- Describe results as modelled estimates, never guaranteed outcomes, personalized
  recommendations, or financial advice.

## Canada-led design

Lead with Canadian context and make relevant federal, provincial, and territorial differences
explicit. Currency, terminology, tax treatment, and other jurisdiction-dependent calculations
must follow verified product rules and data. Put scope beside the task or result it qualifies,
and never imply broader support than the implemented and verified capability provides.

## Visual and accessibility targets

- Use the **Household Record** visual direction in `src/web/DESIGN.md`: calm, legible, practical,
  and distinct from trading terminals or generic analytics dashboards.
- Support light and dark themes as first-class modes. Preserve the same hierarchy, status
  meaning, and brand character in both; verify contrast and chart distinction in each.
- Design responsive flows for narrow screens, long content, keyboard operation, touch, and
  200% zoom/reflow.
- Target WCAG 2.2 AA. Include semantic structure, accessible names and descriptions, visible
  focus, sufficient contrast, status announcements, and reduced-motion behavior.
- Offer equivalent non-visual access to chart conclusions and underlying data.
- Treat automated checks as supporting evidence, not proof of usability or conformance.

## Priorities for approved work

1. Establish reusable financial language and patterns for scope, period, currency, actuals,
   targets, and projections.
2. Design day-to-day budgeting around common review, planning, and correction tasks.
3. Add chart patterns that make comparisons and money flows clear, accessible, and honest.
4. Design retirement scenarios around editable assumptions, comparable outcomes, and
   transparent limitations.
5. Validate complete journeys with representative users and assistive technologies; use
   findings to refine navigation, labels, information density, and recovery paths.

These are ordering principles, not authorization to bypass the approved feature, design, and
story process.

## Research references

| Resource | Relevance | Stack fit and maintenance | Accessibility, license, and security considerations |
|---|---|---|---|
| [WCAG 2.2 Quick Reference](https://www.w3.org/WAI/WCAG22/quickref/) | Authoritative accessibility target for structure, focus, contrast, reflow, and errors. | Technology-neutral; no dependency or copied component to maintain. | Use the W3C criteria with manual assistive-technology checks; it is a standards reference, not a software dependency. |
| [Vercel Web Interface Guidelines](https://vercel.com/design/guidelines) | Practical checklist for forms, focus, keyboard use, responsive layouts, and async feedback. | Apply framework-neutral practices; skip React-specific prescriptions. It is not a component library. | Review as guidance only; no dependency is required. Pair it with WCAG, not as a substitute. |
| [Anthropic Frontend Design skill](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/frontend-design/skills/frontend-design/SKILL.md) | Grounds visual decisions in the brief and encourages rendered-result review. | Framework-agnostic; use selectively and adapt to the approved Wellspent direction. | The reviewed skill is Apache-2.0. Review upstream scripts before adapting them; the skill does not replace accessibility or product evidence. |
| [GitHub custom instructions](https://docs.github.com/copilot/customizing-copilot/adding-custom-instructions-for-github-copilot) and [GitHub agent skills](https://docs.github.com/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills) | Supports persistent project guidance and task-specific skills. | Use formats supported by the actual development environment; keep a small, non-duplicated set. | Prefer official documentation and project-owned files; inspect executable content and licensing before adding community material. |

Decision: WCAG, Vercel and GitHub guidance stay references. The Anthropic skill is not
vendored. [Impeccable](https://github.com/pbakaus/impeccable) (Apache-2.0) is vendored under
`.agents/skills/impeccable/` without its hooks, agents or optional font catalog, because it
adds review playbooks no repository skill covers. See the `frontend-standards` skill.

## Implementation and quality gates

- Preserve the Vue, Tailwind, and local component architecture unless approved work demonstrates
  a compelling need to change it.
- Put projections and money formulas in `src/engine/`; use `Decimal` for money and provide the
  required source-backed reference pack for each calculation.
- Evaluate accessibility, responsive behavior, licensing, security, and bundle cost before
  adopting a visualization dependency.
- Validate the intended workflow, not only component appearance: include relevant success,
  failure, empty, and recovery states at desktop and mobile sizes.
- Report the evidence gathered and the checks still outstanding. Do not claim usability or
  WCAG conformance without appropriate review.
