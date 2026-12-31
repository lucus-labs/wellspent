---
name: frontend-standards
description: How agents change, check and review Wellspent screens: what to read, which standards apply, and how to use the vendored Impeccable skill and reference sources safely. Use before building or reviewing anything under src/web/.
---

# Frontend standards

The rules for the web app live in [`src/web/DESIGN.md`](../../../src/web/DESIGN.md),
[`PRODUCT.md`](../../../PRODUCT.md) and the
[frontend instructions](../../instructions/frontend.instructions.md). This skill says how to
apply them. It adds no product rules of its own.

## Order of authority

1. The approved story or fix, and its examples.
2. `PRODUCT.md` and `src/web/DESIGN.md`: goals, tokens, themes, financial-display standards.
3. Existing components in `src/web/src/components/ui/` and feature patterns.
4. The project skills: [designing pages](../designing-pages/SKILL.md),
   [UI components](../ui-components/SKILL.md), [UX review](../ux-review/SKILL.md),
   [accessibility review](../accessibility-review/SKILL.md) and
   [UI refactoring](../ui-refactoring/SKILL.md).
5. Impeccable and the references below, as advice. When they disagree with 1 to 3, those win.

## Implementer

- Read the guidance above before editing, then build only what the story names.
- Check each changed screen in light and dark, at desktop, tablet and 360 px phone widths,
  with keyboard only, and in its loading, empty, error, disabled and success states.
- Run `npm --prefix src/web run test:run` and `npm --prefix src/web run build`. Say what you
  checked in a browser and what you could not.

## Reviewers and QA

- Judge the rendered result and the code against `DESIGN.md`, not taste. Cite the rule or the
  observed state. Separate what you saw from what you assume.
- Accessibility: automated checks and tests never prove WCAG 2.2 AA. Name the manual checks
  that remain for a person, such as a screen reader pass.
- Financial views: actual, target and projected values are distinguishable without color;
  periods, units, assumptions and limits show; charts have a text summary and a data table.
- Use synthetic data in every screenshot and report.

## Impeccable

The [vendored skill](../../../.agents/skills/impeccable/SKILL.md) gives design critique,
audit and polish playbooks. Its provenance and limits are in
[`PROVENANCE.md`](../../../.agents/skills/impeccable/PROVENANCE.md).

- Wellspent is an **Operate** surface: it is for completing tasks. Favor scanability,
  consistency and restraint over the skill's bolder modes (`bolder`, `overdrive`, `delight`).
  Refine the incumbent look; do not redesign unless an approved story says so.
- Useful commands for a finished change: `critique`, `audit`, `polish`, `harden`, `adapt`,
  `clarify`. Read the playbook in `reference/` for the command, and read
  `reference/craft-floor.md` before any UI edit.
- Do not run `scripts/impeccable`, its `live` or `shot` verbs, or its hooks in factory
  agents or CI. Read the reference files directly and say that you did. The launcher can
  download a native binary and write to `~/.impeccable/`; a person may run it locally.
- It must not overwrite `PRODUCT.md`, `src/web/DESIGN.md` or `.impeccable/` unless the story
  asks. Never commit its output, captures or binaries.
- When the skill refers to a plugin agent that is not installed, use its inline fallback in
  `reference/degraded/`.

## Reference sources, not vendored

Read these as references. Do not copy them into the repository or install them as skills.

- [WCAG 2.2 Quick Reference](https://www.w3.org/WAI/WCAG22/quickref/): the accessibility
  target.
- [Vercel Web Interface Guidelines](https://vercel.com/design/guidelines): a checklist for
  forms, focus and async feedback. Skip React-specific advice.
- [GitHub custom instructions](https://docs.github.com/copilot/customizing-copilot/adding-custom-instructions-for-github-copilot)
  and [agent skills](https://docs.github.com/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills):
  the formats used here.

The Anthropic frontend-design skill is not vendored: Impeccable covers the same ground with
more review playbooks, and the project skills cover accessibility.

## Adding a third-party skill

Add one only for a gap no project skill or vendored skill covers. Read every script and hook
it carries. Vendor it under `.agents/skills/<name>/` unmodified, with its license, a
`THIRD_PARTY_NOTICES.md` entry and the commit. Leave out hooks and binaries. It is a Tier 2
change.
