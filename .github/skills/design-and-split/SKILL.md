---
name: design-and-split
description: How the tech lead traces an approved feature through the code, writes one plan comment, splits it into small stories and checks each is ready to build. Use when planning a feature or filing its stories.
---

# Design and split

Formats and commands are in [designs-and-stories](../designs-and-stories/SKILL.md). The
approved feature (label added by the owner) is your authority. A new feature has no [Design]
issue. You post one plan comment on it. Nothing needs approval.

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

## Write the plan

One comment on the feature, about 1,000 words. Decisions only, and judge its size by
complexity, never by length: the approach, the data in the [glossary](../../../docs/glossary.md)'s
terms, the stories as a checklist, and open questions. Use the glossary's terms and never invent a concept. Add only what a
story uses. Test cases, per-story folder lists and how each example is checked belong in the
stories. Never change what the feature says, and never edit its body. If it is wrong, stop and tell the owner.

Have QA check the draft once. Fix the gaps it finds, and have it check only those fixes.

## Split it into stories

- A story is **one thing someone can do or see, end to end**.
- It names the journey step it delivers (like `J1, step 2`), and the feature criteria
  (F1, N1) it covers.
- **Split when the size card passes a limit** (below). A second screen state, route or rule
  usually means a second story, but the card decides.
- A feature has as many stories as it needs. The first is a walking skeleton.
- **The first story that needs a piece to meet its examples owns it.** Never give a piece
  to a later story when an earlier one can't pass its examples without it. If story 5 needs
  the "nothing can be worked out" reasons, story 5 adds them, not story 6.
- Don't split by layer. "Add the table" and "add the API" aren't stories. If one really
  can't be useful alone, start it "This only prepares for story 2:" and say what it makes
  possible. A feature can have one of those at most.
- Each story's **Folders** lists everything it changes, including docs.

## The size card

Every story has a size card: a short list of the signals that change a decision, one
`- <signal>: <value>` line each. Use counts or short values. Never judge size by words or
lines. `issues.py` works out the guarded areas and layers from the story's Folders and
`factory/policy.json`, so don't write them. Fill in only what the script can't work out.

Required:

1. Functional criteria: the count of Examples.
2. Non-functional criteria: the count, by kind (access, privacy, security, speed, money
   accuracy, failure handling).
3. Data movements: entered, shown, read and saved, like `entered 2, shown 3, read 1, saved 1`.
4. Extra screen states: beyond the normal one (empty, error, loading, and so on).
5. Open questions: like `0 blocking, 1 other`.
6. Domain certainty: whether sources exist and agree, and the year and scope.

Optional, when they help someone decide: Business rules and branches; New and reused (table,
route, package, shared component, pattern); Shared code changed; Effects that can't be
undone; Dependencies; Kinds of test, including any check only a person can do; Calibration
(compare it with similar past stories: fix rounds, QA rounds, lead time).

`issues.py` makes you split a story that has more than 5 functional criteria, more than 2
kinds of non-functional criteria beyond the defaults, more than 4 extra screen states, a
blocking open question, or more than 2 guarded areas. Access, privacy, security and failure
handling are the default for any story that saves or shows data, so they don't
count. The five examples are a ceiling, not a target: write as few as cover the journey
step, and make each test one behaviour, never several checks bundled together. A
walking-skeleton story may save new data through the screen, the API and the database in
one story, with no layer limit. Two guarded areas may stay in one story only when they serve
the same journey step. Add `- Why guarded areas belong together: <reason>`. The reviewer
checks that reason. Guarded areas count by folder, and a calculation with its tax data
and reference pack, or a Dockerfile with `.dockerignore` and its image check, count as one
(`AREA_GROUPS` in `issues.py`). Privacy and the other default kinds are allowed, not required. New saved data with a second, unrelated guarded area is split. A new
test file in a guarded folder isn't an area (`issues.py` takes that from `new_test_files` in
`factory/policy.json`). Write Data movements loosely, such as `saved 1, shown 2`. A story may
wait for a story of another design by its issue number. The numbers are `SIZE_LIMITS` in `issues.py`, kept in one place so they can be tuned after the
pilot.

## Definition of ready

A story isn't filed until it has all of these. `check story` refuses it otherwise.

1. **Outcome:** "After this merges, you can ...".
2. **Journey step, Examples and Non-functional criteria:** the step it delivers; functional
   criteria as Given/When/Then with made-up people and amounts, including the case where
   something goes wrong; and non-functional ones (privacy, access) tagged by kind.
3. **Not included:** what a reader might expect and doesn't get.
4. **Sources and reference:** for a calculation, the official source, the tax year and the
   [reference pack](../reference-packs/SKILL.md). Otherwise `None:` and why.
5. **Check:** the command to run, and which test covers which example.
6. **When to stop:** the surprises that mean the implementer must ask, such as a folder,
   table, route or rule the story doesn't cover.
7. **Size card:** the required signals, within the limits above.

## Checklist

- [ ] After each story, what can someone open and try, and is it one thing?
- [ ] For each new table, column, route and setting: which story uses it?
- [ ] Does each guarded path come from a file you opened?
- [ ] Which parts of [Secure changes](../secure-changes/SKILL.md) apply, and does an example
      test each risk?
- [ ] Which docs does each story make out of date?
- [ ] If an example [needs a person](../../guide/flow.md#examples-and-people), does the plan say
      which one and in which story?
