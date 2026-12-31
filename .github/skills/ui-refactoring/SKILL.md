---
name: ui-refactoring
description: Refactor inconsistent Wellspent interfaces toward shared components and design tokens without changing business behavior.
---

# UI refactoring

## Purpose and triggers

Use when asked to reduce visual inconsistency, consolidate repeated UI patterns, or migrate
screens to the established Wellspent design system.

## Required context

Read `src/web/DESIGN.md`, `.github/instructions/frontend.instructions.md`, and the affected
features' tests. Search for existing component and token usage before adding abstractions.

## Workflow

1. Inventory the repeated pattern, its variants, consumers, and behavior that must remain.
2. Compare it with the design system and existing component APIs; choose the smallest shared
   change that resolves the inconsistency.
3. Make the migration in bounded slices, preserving API calls, validation, saved-data
   semantics, focus, loading, and error recovery.
4. Add or update tests only for changed behavior and affected contracts.
5. Review all migrated consumers at narrow and wide layouts.

## Constraints

- Do not change business logic or product copy unrelated to the inconsistency.
- Avoid premature abstraction, dependency additions, and parallel styling systems.
- Keep component boundaries cohesive and avoid catch-all props/events.

## Validation and expected output

Run relevant tests and the web build. Deliver the refactor with a short list of consumers
changed and any remaining intentionally different patterns.
