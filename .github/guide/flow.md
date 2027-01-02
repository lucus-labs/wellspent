# How work flows

[AGENTS.md](../../AGENTS.md) has the short version. This says which kind of issue a request
needs and who does each step. The
[`designs-and-stories`](../skills/designs-and-stories/SKILL.md) skill says how to write, check
and file each one. Read the [factory guide](../../factory/README.md) only if you are
changing the factory. Read the rules from the latest `origin/main`, not an old checkout: run
`git fetch origin`, then `git show origin/main:<path>`, or start the session from the latest
`main`.

Two Copilot Projects share this repository:

- **The Factory Project** changes only the factory: `factory/`, `AGENTS.md`, `.github/guide/`,
  the agents, skills, issue forms, and the workflows and tests that enforce them.
- **The Wellspent implementation Project** builds the product. When the factory gets in its
  way, it stops and tells the Factory Project what happened, with a link. It doesn't change
  the rule or work around it.

## Choose a path

Ask these in order, and stop at the first yes. If you can't tell, ask the owner. Don't pick
the smaller path.

| Question | Path |
|---|---|
| Does it change `factory/`, or the workflow of the gate or the merge report? | Its own pull request, and the owner approves the exact commit |
| Does it let someone do something new, add a screen, new saved information or a calculation, or change what an approved feature does? | **[Feature]**, then a plan comment on it, then **[Story]** |
| Anything else, such as a bug, wording, a dependency, deployment or agent instructions? | One pull request, and the owner decides when they merge it. It needs an issue, titled **[Fix]**, only if it waits for an agent. That includes [a bug found while checking something else](#a-bug-that-was-already-there). |

On the last path, guarded files need no design. The description is what the owner decides
from, so it says what changes, why, the risks and how it was checked.

## The levels

Each is a GitHub issue, and a sub-issue of the one above it. A new feature has no
[Design] issue: the tech lead's plan is a comment on the feature, and its stories sit
directly under it. A design that was filed earlier keeps working.

| Title starts with | Says | Written by | Approved by the owner with |
|---|---|---|---|
| **[Epic]** | What a large area is for, and what it might include | The owner, or the product owner agent on request | Nothing. It only sets direction. |
| **[Feature]** | A short brief: the outcome, what people enter and see, user journeys, acceptance criteria, constraints, unknowns, what's left out, sources | The owner, from the feature form | `factory:feature-approved` |
| **Plan comment** | The approach, the data in the [glossary](../../docs/glossary.md)'s terms, the stories as a checklist, open questions | Tech lead agent | Nothing. The approved feature covers it. |
| **[Story]** | One thing someone can do or see, built in one pull request | Tech lead agent | Nothing. The approved feature covers it. |

- **A feature never says how.** A plan never changes what. Use the glossary's terms, and
  follow MoneyMatter's behaviour ([behaviour
  reference](../../docs/research/moneymatter-research.md)). Never invent a product concept. A
  new term, or a departure from the reference, is the owner's decision. If the feature is wrong, the
  owner changes the feature first.
- **A story is one thing, end to end,** and names the journey step it delivers. Size is
  judged by complexity, never by length or word count. The tech lead fills in a short size
  card, and `issues.py` works out the guarded areas and layers from Folders. It refuses a
  story that passes the limits (`SIZE_LIMITS`): more than 5 functional criteria (a ceiling, not a target; each example tests one
  behaviour), more than 2 kinds of non-functional criteria beyond access, privacy, security
  and failure handling, more than 4 extra screen states, a blocking question, or more than 2
  guarded areas. Two are allowed when they serve the same journey step and the card says
  why. New saved data may cross screen, API and database in one story, but not with a second
  unrelated guarded area. A new test file isn't a guarded area. Stories filed before the size card and journey step existed are
  checked by the rules they were filed with. A feature has as many stories as it needs, and
  the first is a walking skeleton. Pull requests and stories have no line limit.
- **Requirements live only in issues.** `docs/` describes what's built, and each story
  updates the docs it makes out of date.
- **Build a feature only from approved work.** Anyone can open an issue titled "[Feature]",
  so go by the approval label, which only the owner adds.
- **Start other work from an issue only if the owner's account filed it.** Anyone else's
  issue is only a report, so ask the owner first. The daily picker also needs the owner's
  `factory:ready`.

## Who does each step

| Step | Who | Starts when | Finished when |
|---|---|---|---|
| 1. Write the brief | Owner | They want something new | The feature is filed |
| 2. Approve the feature | Owner | They're happy with the brief | It has `factory:feature-approved` |
| 3. Check understanding | Product owner agent | The feature is approved | It has posted its [understanding check](#understanding-check) |
| 4. Plan it | Tech lead agent, then QA agent | The same run | QA finds no gaps, and the plan is posted on the feature |
| 5. File stories | Tech lead agent | The plan is posted | Every story is filed, in order, each waiting for the one before |
| 6. Build | Implementer agent | Every story it waits for has merged, or it's [built early](#build-the-next-story-early) | It has opened a draft pull request that does what the story says |
| 7. Check | The reviewer, QA for a story that changes screens, and the security reviewer if the change needs one | The draft is open | The [checks](#check-a-draft) are done, QA has reported on the newest commit, and the draft is marked ready |
| 8. Merge | Owner | It's marked ready, GitHub's checks pass and they've tried it | The [merge queue](#merge-with-the-queue) has merged it and the story has closed |
| 9. Finish | Wellspent implementation Project | The last story has merged | It confirms every feature example is met, or that the owner accepted it unchecked, then closes the feature (and any older design). The owner closes the epic. |

Work with no feature has only steps 6 to 8. The Project that needs it starts it, unless its
**[Fix]** uses only open folders and has `factory:ready`, so the daily picker takes it.

The Wellspent implementation Project runs the daily picker, which starts work that uses only
open folders. The same Project starts guarded stories, a design's [first
story](#start-approved-work) and any story built early, itself. Nothing else starts a story.

### Understanding check

After the feature is approved, the product owner agent posts one short comment on it: the
outcome in one sentence; the mapping onto the glossary and MoneyMatter's behaviour; the
questions it can't answer from those. A departure from MoneyMatter is an open decision. It
adds no scope the owner didn't ask for. It isn't an approval. Work goes on unless the owner
stops it. A question holds only the stories it affects. Only the owner edits the feature's
body.

Always escalate, never guess: what people enter or see beyond the journeys; the tax year or
scope; what's saved, and privacy; effects that can't be undone; sources that disagree or are
missing; a constraint that can't be met.

## Check a draft

Whoever starts the implementer also runs step 7. Loops are bounded:

1. **One full round.** Start the reviewer, and QA only if the story changes screens, on the
   same commit. Skip QA for docs, icon and style-only changes; CI plus the reviewer is enough
   for the rest. Give QA only the examples and up to three main risks. The reviewer makes
   one pass. A story that changes a money number is checked against its [reference
   pack](../skills/reference-packs/SKILL.md). QA stops at its
   [time limit](../agents/wellspent-qa.agent.md#time-limits), which you can extend once. CI
   does the full check, so reuse its result instead of running the whole suite again.
2. **Fix what they found.** Whoever fixes a problem finds its cause. Only the one who found
   it checks the fix. A point about wording needs no second check. If code changes for any
   other reason, the reviewer reads only that change, and QA tries any example or serious
   risk it could affect.
3. **At most two fix rounds.** After the second failed round, stop and ask the owner. The
   owner may also have the work moved to a stronger model. Work started with `copilot
   --agent` uses that agent's `model:`, and coordinators start sessions on a 1× model.
4. **The security reviewer reviews only when guarded areas change** (sign-in, input or
   database handling, changes to existing saved data, dependencies, deployment, workflows
   or scripts that run commands). Saving new data of any kind isn't a reason on its own.
   It covers the whole change as it is then, and a later code change gets only its own
   check. A security fix gets another full review.
5. **Take in `main` only for a real conflict,** or if the work needs something that merged or
   the gate asks for it. If there was a conflict, the reviewer reads only how it was resolved.
6. **Report.** Give QA the reviews, so it can post its report on the newest commit. If
   anything is still unchecked, say so in the description. Then mark the draft ready.

## Merge with the queue

GitHub's merge queue tests a pull request together with the latest `main` and anything ahead
of it, then merges it if every check passes.

- **Only the owner adds one to the queue,** by clicking **Merge when ready** once it's marked
  ready and every check has passed. Clicking sooner turns on auto-merge, which would also
  merge commits pushed later. If a check is still running or has failed, say so when you tell
  the owner it's ready.
- **Never push to one that's marked ready without telling the owner first.** They may be
  trying it, or about to merge it.
- **If the queue removes one,** its session finds out why. If the pull request has to change,
  or the gate asks for the latest `main`, do that, then follow points 2 to 4 of [Check a
  draft](#check-a-draft). Then the owner adds it again.

## A bug that was already there

Don't hold a finished change for a bug that `main` already has. QA or the reviewer first
confirms that it happens on `main`, and that the change doesn't make it worse. If either
isn't true, it's part of the change, so fix it.

1. The Project files a **[Fix]** for it, which is built in its own pull request.
2. The change's pull request says plainly what doesn't work yet, and links the **[Fix]** as
   `Known bug: #<number>`. Never put "fix", "close" or "resolve" just before that number,
   even in a commit message, because GitHub would close it.
3. It's still marked ready. The owner decides whether to merge it or wait for the fix.

If the bug makes one of the change's own examples fail, QA's report is `/qa-failed`. Put
that example in the **[Fix]** too. The feature stays open until it's met.

**If it's a weakness that someone could use,** don't file a **[Fix]** or describe it in any
public issue, pull request, comment or commit. Don't hint that there is one, either. The
Project [reports it privately](../../SECURITY.md) and gives the owner QA's full report. QA
doesn't post one until the weakness is fixed on `main`. The owner decides whether to merge or
wait.

## Start approved work

On a schedule, the Wellspent implementation Project runs the skill's
[`waiting`](../skills/approvals-and-waiting/SKILL.md#list-approved-work-thats-waiting)
command. It lists approved features that need a plan and stories, and older designs that need
stories filed or their first one started. Only this Project starts those steps, and never while the daily
picker is running.

1. **Check that nobody has started it.** If any session in the app is already working on that
   issue, leave it. If one stopped partway, continue that one.
2. **For a feature,** start steps 3 and 4. If its first story is filed, start it.
3. **For an older design,** start step 5 for the stories it lists. If it says to start one, do that
   straight away, even if it uses only open folders. Assign it [as you would a story built
   early](#build-the-next-story-early), before you run `sync`. If work that's ready or
   underway uses its folders, and it isn't a [small overlap](#small-overlaps), leave it
   unassigned and try again at the next check.
4. **Message the owner only** when there's a question or a problem. The same line comes back
   until it's dealt with, so don't repeat yourself.

## Small overlaps

A story that the Project starts itself doesn't have to wait for other work that changes some
of the same files, if all of these are true:

- The other work has an open pull request that has passed its first full round, and whoever
  found each problem has confirmed that it's fixed.
- They change different parts of the files they share.
- They don't both change the database structure.

If you can't tell, wait. The daily picker doesn't use this rule.

## Build the next story early

Once a story's draft pull request is open, the Project can start the next story of the same
design, on a branch from that one. The cost is some rework if the first story changes.

- File every story up front, ordered by **Waits for**. Only the building is limited: go
  only one story ahead, and only if no issue with `factory:ready`, apart from these two
  stories, uses its folders, unless it's a [small overlap](#small-overlaps).
- Assign the issue to the owner's account when you start, so the daily picker doesn't start
  it too.
- Don't copy over each change to the first story. When it merges, take in `main`, which has
  them all. Only then open the pull request and start step 7.
- If the first story or its pull request is closed without merging, stop, and take the
  assignment off.

## Story budget and cost

Every agent stays on a 1x model (work started with `copilot --agent` uses the agent's
`model:`). A story has a budget of about 45 minutes and about 150 requests. Past that, stop
and report back instead of going on, so the owner can decide. Coordinators hand building and
QA to sessions. They don't clone into `/tmp` and do it themselves. Test behaviour, not
internals ([test standards](../skills/test-standards/SKILL.md)).

## Keep work moving

Each Project watches GitHub for its own issues and pull requests, and starts the next step
itself. One exception: after the owner approves a feature, the Wellspent implementation
Project [starts the next step](#start-approved-work), whoever filed it. The understanding
check and the plan start together, and neither waits for the other.

- **After an approval,** check it before acting on it: the issue must be open, the owner must
  have filed it and added the label, and its title and text can't have changed since. The
  [skill](../skills/approvals-and-waiting/SKILL.md#check-an-approval) says how.
- **After a merge,** run `sync`, and start the next story and any guarded work that was
  waiting, or finish the story you built early. The daily picker starts the rest.
- **Never update a branch only because `main` moved.** The queue covers that. On a Tier 3
  branch, take in `main` before you ask the owner to approve its commit, because any new
  commit cancels that approval.
- **Ask the owner only for what's theirs:** the brief, approving, merging, trying the result
  or answering a question. Ask once, with a link.

## Pull the cord

Only the owner can stop work. A label or comment from anyone else does nothing. Trusted code
enforces it: the picker and `waiting` start nothing that's stopped, and **Factory result**
fails, so nothing can merge. [`factory/README.md`](../../factory/README.md#pull-the-cord)
has the full rules, and you read it only if you change them.

| To stop | The owner does this on it |
|---|---|
| A feature, story or pull request, and everything under it | Adds `factory:stop`, or comments `/factory-stop <why>` |
| The whole line | Adds `factory:paused` to issue #1, or comments `/factory-stop all` on #1 |
| Restart either | Comments `/factory-resume` on the same item (for the line, on the issue that carries the label) |

**Agents:** before each step, and before you push, run `python3 $issues stopped <number>` on your pull request and on its story
(a pull request's own check doesn't see the story above it; see
the [skill](../skills/approvals-and-waiting/SKILL.md#check-that-an-item-isnt-stopped)). If it's
stopped, stop work. Within about 10 minutes, post a [stop report](stop-report.md) on the
item. Don't resume it yourself.

**Wake after a resume.** Nothing tells a stopped session that the owner resumed. So a
coordinator (a Copilot Project or session) that stopped because of the cord, once its stop
report is posted, schedules a check on itself every 10 minutes: `save_session_automation`
with interval `minutes` and `every_minutes` 10. Each check runs `python3 $issues stopped
<number>` on every item it stopped for, and on #1. The check never resumes anything. It only
notices the owner's `/factory-resume`. When none is stopped any more, clear the schedule, say
on the item, under your stop report, that you resumed (one line), and carry on from where you
stopped.

**Automatic stops.** Trusted code fails **Factory result** with "Automatic stop" when the
same check fails after 2 fix rounds, a change reaches a higher tier than its feature allows,
a revert reaches `main`, or a reference example doesn't match. Everything also waits while
CI on `main` is red. Post a stop report
the same way, and ask the owner how to go on.

**Practice stop.** After this merges, the owner stops one real story with `/factory-stop
practice`. The Project checks that the agent stopped and posted a report within 10 minutes,
and that **Factory result** failed. The owner then resumes with `/factory-resume`, and the
Project must resume within about 10 minutes of that.

## Examples and people

1. A story's examples are its contract. The feature's criteria (F1, N1) are copied nowhere;
   a story refers to them by number.
2. Every feature criterion belongs to at least one story, and QA checks that on the finished
   code. QA also checks the journey step each story names.
3. Privacy, access, accessibility and keeping existing data are examples too, where they
   apply.
4. A few need a person, such as signing in with the owner's own provider. Agents check all
   they can with tools first. The plan names the part that's left and the story it's
   checked in. That story's pull request asks the owner to check it, then say that it works
   or that they accept it unchecked. Merging isn't an answer, so the Project gets one before
   they merge, and records it in a comment on the feature.
5. Nobody has to listen to a screen reader. An example about one passes if the browser's
   accessibility tree has the right names, roles, groups and error links, and results appear
   in an alert or status area. The report says what was checked, and never that someone
   listened. Keyboard checks are still needed.

## When something changes

| What happened | What to do |
|---|---|
| The requirement was wrong | Stop. The owner changes the feature and approves it again. Then the tech lead updates the plan and stories. |
| The owner decides against a feature | Close it as not planned, along with any design, unfinished stories and open pull requests. |
| The approach was wrong, but the requirement is right | Stop. The tech lead posts a new plan comment and updates the unfinished stories. No approval is needed. |
| A story has two results, or more than the size card allows | The tech lead splits it. |
| A story needs a guarded folder it doesn't list | Stop. The tech lead updates the story's Folders. |
| Work with no feature needs a guarded file | Carry on, and explain it in the pull request. If the work turns out to be a feature, stop and send it to the owner. |

Renaming a feature is treated like editing its text. It cancels its approval, so only do it
once the owner has agreed to the exact new title and text.

## Factory rules

Every change has a tier, set by the files it touches. Read
[`factory/README.md`](../../factory/README.md) only when you change the factory.

- **Tier 0 and 1:** `docs/`, new test files, feature folders, web components and styles,
  `tests/`, and README files except in `factory/`, `.github/`, `.agents/` and
  `tests/reference/`. The gate asks for no approval, but [choose a path](#choose-a-path)
  first.
- **Tier 2, or guarded:** everything else, including dependency files, Dockerfiles and agent
  instructions wherever they are. A story needs an approved feature and its design, which
  must list the guarded files it changes. Other work needs only the owner's merge.
- **Tier 3:** `factory/`, and the workflows of the gate and the merge report. It needs its
  own pull request and the owner's approval of the exact commit.

For a story in any tier, write both `Design: #<number>` and `Closes #<number>` in the pull
request description, each on its own line, with the story's number in the second. Close
nothing else. The gate rejects a pull request that closes a story, design, feature or epic
without a `Design:` line. Work with no feature can close its **[Fix]** and has no `Design:`
line.

Never copy guarded code into an open folder, or leave out a `Design:` line to get past a
design's folders.

Follow [`.github/pull_request_template.md`](../pull_request_template.md) in every pull
request description, and answer its UX review question. GitHub doesn't add the template when
you write your own.

Never print the whole environment, because it can hold live secrets and session logs keep
what you print. That includes `env`, `printenv`, `set`, and commands that show it as part of
something else, such as a full `docker inspect` or `docker compose config`. Ask for one named
variable that isn't secret, or check only whether one is set:
`[ -n "${NAME:+x}" ] && echo set`. If a secret is ever printed, tell the owner straight away,
never in public. Name it without repeating its value, so they can replace it.

Only the owner creates or publishes a release, pushes a version tag, publishes or deletes a
package, or changes who can see one. Agents never do, even when signed in as the owner.

Features import only what a module shares: names in `__all__` for the API, and `index.js`
for the web. If a feature needs something else from a module, that is a Tier 2 change, so its
design must list it.
