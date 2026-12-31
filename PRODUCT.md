# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Product vision

Wellspent is a Canada-led, self-hosted household money tool that helps people manage the
financial choices of everyday life and plan confidently for retirement. It should connect
day-to-day budgeting, clear financial visualizations, and long-term planning in one coherent
experience.

The product should help a household understand what money is coming in and going out, compare
actual activity with its plans, and explore how different assumptions shape possible futures.
Present information clearly and respectfully; support informed decisions without prescribing
them.

## Intended users

Canadian households managing shared or individual financial responsibilities, with varied
levels of financial confidence and different planning horizons. Design for accessible,
plain-language use without assuming a particular household structure, financial literacy, or
province or territory.

## Product outcomes

- Make everyday household budgeting understandable and manageable, with clear periods,
  categories, actual spending, and user-defined targets.
- Help people see patterns and relationships in their finances through visualizations chosen
  for the question, including bar, pie/donut, and Sankey charts where the data supports them.
- Support retirement planning through transparent projections and scenario comparisons based
  on explicit assumptions and time horizons.
- Give people a coherent path from financial records to day-to-day planning and longer-term
  decisions, while keeping each view focused on its task.

## Canada-led planning context

Lead with Canadian households, language, currency, and financial context. Design data and
calculation boundaries to represent relevant federal, provincial, and territorial differences
explicitly. Make the jurisdiction and scope that apply to a view easy to understand; never
imply coverage or calculation support beyond what has been implemented and verified.

## Product boundaries and trust

- Wellspent is an organizational and planning tool, not tax, investment, or financial advice.
- Treat calculations as estimates based on stated inputs and assumptions, never as guaranteed
  outcomes or personalized recommendations.
- Keep actuals, targets, estimates, and projections distinct in language, data, and visual
  treatment.
- Explain relevant assumptions, periods, units, and uncertainty close to the values they
  qualify. Do not invent data or precision to complete a visualization.
- Protect financial and personal information. Use synthetic data in development, tests,
  screenshots, and project documentation; never add real financial details to public artifacts.
- Treat self-hosting as a deployment model, not as a blanket privacy or security guarantee.

## Design direction

- The product's visual direction is **Household Record**: legible, calm, practical, and
  grounded in clear records rather than a trading-terminal or generic analytics aesthetic.
- Use a restrained palette of deep blue-green, mineral neutrals, and small gold cues, with
  semantic colors reserved for meaningful statuses.
- Support light and dark themes as equal expressions of the same identity, with readable
  contrast and consistent meaning in both.
- Keep hierarchy, labels, and scope visible. Use visualizations to make relationships easier
  to understand, not as decoration.
- Use direct, respectful, non-judgmental language. Brand expression should never imply
  certainty or expertise the product does not provide.

## Product principles

- Optimize for clear understanding and useful decisions, not the volume of displayed data.
- Prefer recognition over recall, predictable navigation, and progressive disclosure.
- Distinguish observed activity, user goals, and modelled possibilities.
- Make feedback, recovery, and consequences clear before and after consequential actions.
- Design responsively and accessibly from the start; target WCAG 2.2 AA.
- Preserve user control over assumptions and comparisons; explain how a result was formed.
- Introduce new capabilities through the approved feature, design, and story process.

## Accessibility and inclusion

Target WCAG 2.2 AA across supported journeys. Include keyboard operation, visible focus,
screen-reader semantics and announcements, sufficient contrast, reflow, touch usability, and
reduced-motion behavior in design and validation. Automated checks are one source of evidence,
not proof of conformance.
