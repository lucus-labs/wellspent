---
name: design-and-split
description: How the tech lead traces an approved feature through the code, writes a short design, splits it into small stories and checks each is ready to build. Use when designing a feature or filing its stories.
---

# Design and split

Formats and commands are in [designs-and-stories](../designs-and-stories/SKILL.md). The
approved feature (label added by the owner) is your authority. The design needs no approval.

## Trace it

Open the real files before you write anything; don't guess from folder names. For each
story you expect, find:

- **Screen:** where it appears, and which file adds it to the navigation.
- **API:** the route, who may call it, and what lists the allowed routes.
- **Calculation:** projections and money formulas go in `src/engine/`. A simple one that
  only this feature shows stays in the feature's API folder until a projection needs it. Never
  repeat one in the web app. Tax rates go in the tax data. Follow
  [reference-packs](../reference-packs/SKILL.md).
- **Saved data:** what creates it, what connects to it, and what that code shares with
  features. If nothing shares it yet, that change is part of the story.
- **Copies:** where a saved amount could also end up, such as logs, errors, backups, exports
  and test data.
- **Packaging and CI:** whether a new file is copied into the image, and which commands and
  checks list files by name.
- **Docs it makes out of date:** search `README.md`, `docs/` and `deploy/README.md`. Name
  each file in the story's Folders.

Check every path against the tiers in [`policy.json`](../../../factory/policy.json) only if
you aren't sure. A design can't list Tier 3 paths. List a new test file like any path.
Name the files you opened in your reply.

## Write the design

About 1,500 words at most, and decisions only: data, routes, screens, risks. Add only what a
story uses. Test cases, per-story folder lists and how each example is checked belong in the
stories. Never change what the feature says. If it is wrong, stop and tell the owner.

Have QA check the draft once. Fix the gaps it finds, and have it check only those fixes.

## Split it into stories

- A story is **one thing someone can do or see, end to end**.
- Give it at most about five acceptance examples (Given/When/Then).
- **Split whenever a story has a second screen state, route or rule.**
- A feature has as many stories as it needs. The first is a walking skeleton.
- Don't split by layer. "Add the table" and "add the API" aren't stories. If one really
  can't be useful alone, start it "This only prepares for story 2:" and say what it makes
  possible. A design can have one of those at most.
- Each story's **Folders** lists everything it changes, including docs. The design's own
  **Folders** lists only the guarded ones.

## Definition of ready

A story isn't filed until it has all of these. `check story` refuses it otherwise.

1. **Outcome:** "After this merges, you can ...".
2. **Examples:** one to five, Given/When/Then, with made-up people and amounts. Include the
   case where something goes wrong, and a privacy or keyboard example if it applies.
3. **Not included:** what a reader might expect and doesn't get.
4. **Sources and reference:** for a calculation, the official source, the tax year and the
   [reference pack](../reference-packs/SKILL.md). Otherwise `None:` and why.
5. **Check:** the command to run, and which test covers which example.
6. **When to stop:** the surprises that mean the implementer must ask, such as a folder,
   table, route or rule the story doesn't cover.

## Checklist

- [ ] After each story, what can someone open and try, and is it one thing?
- [ ] For each new table, column, route and setting: which story uses it?
- [ ] Does each guarded path come from a file you opened?
- [ ] Which parts of [Secure changes](../secure-changes/SKILL.md) apply, and does an example
      test each risk?
- [ ] Which docs does each story make out of date?
- [ ] If an example [needs a person](../../guide/flow.md#examples-and-people), does the design say
      which one and in which story?
