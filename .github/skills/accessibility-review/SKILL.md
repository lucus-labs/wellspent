---
name: accessibility-review
description: Review Wellspent Vue interfaces against WCAG 2.2 AA with practical checks for semantics, keyboard access, focus, contrast, reflow, and dynamic feedback.
---

# Accessibility review

## Purpose and triggers

Use when asked to check accessibility or when a UI change alters controls, focus, navigation,
responsive behavior, color, motion, validation, or live updates.

## Required context

Read `src/web/DESIGN.md` and `.github/instructions/frontend.instructions.md`. Inspect the
changed components, relevant tests, tokens, and rendered states.

## Workflow

1. Check landmarks, heading order, labels, names, roles, descriptions, and error/status
   relationships.
2. Complete the affected workflow using keyboard only. Check focus order, visibility,
   trapping, restoration, and disabled behavior.
3. Check text and control contrast in light and dark themes; do not infer ratios from token
   names.
4. Check 360 CSS-pixel reflow, 200% zoom, long content, and target usability.
5. Review reduced-motion behavior and dynamic announcements where relevant.
6. For charts, verify a text summary and structured data alternative, keyboard access to
   interactive details, discernible selection, and meaning that does not depend on color.
   Check that missing data is not presented as zero.
7. Add focused automated regression tests for code-verifiable findings and state what still
   needs manual or assistive-technology review.

## Constraints

- Use WCAG 2.2 AA as the target, not a blanket claim of conformance.
- Do not treat automated scans as proof of usability with assistive technology.
- Preserve the existing focus, loading, and recovery contracts unless the task changes them.

## Validation and expected output

Report findings by severity with criterion or user impact, source/observed evidence, and
specific remediation. Identify every check not performed.
