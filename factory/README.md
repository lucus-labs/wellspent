# Factory guide

The factory decides how much approval a pull request needs. It looks at which files
changed and what merging would close, so the same rules apply to people and agents. The
owner merges every pull request.

[`policy.json`](policy.json) holds the exact rules. If this guide and the policy
disagree, the policy wins.

## Tiers

A pull request takes the highest tier of any file it touches. When a file moves, both
its old and new locations count.

| Tier | What it covers | What it needs |
|---|---|---|
| 0, open | `docs/`, README files, and new test files outside `factory/` | CI passes |
| 1, standard | Feature folders, shared web components and styles, `tests/` | CI passes |
| 2, guarded | Everything else | CI passes, and the owner decides by merging, unless it builds a story of an approved feature. Then the feature's approval covers it. |
| 3, owner | `factory/`, and `factory-gate.yml` and `factory-merge.yml` in `.github/workflows/` | CI passes, its own pull request, and the owner's approval of the exact commit |

The Tier 1 folders are `src/api/app/features/`, `src/web/src/features/`,
`src/web/src/components/` and `src/web/src/styles/`.

- New folders are Tier 2 until someone adds them to the policy.
- Dependency files, Dockerfiles, agent instructions and `tests/reference/` are Tier 2
  wherever they are. So are README files in `.github/`, `.agents/` and
  `tests/reference/`.
- Secrets, `.env` files and household data are always rejected. That includes
  spreadsheets, CSV files, bank exports and PDFs. The root `.env.example` is fine.
- Pull requests from forks, or into any branch other than `main`, are rejected.

If Tier 0 or 1 work turns out to need a Tier 2 file and has no design, carry on and
explain why in the pull request. It becomes Tier 2, so the owner decides by merging it. If
it has a design, see [Work with a design](#work-with-a-design). If it turns out to be a
feature, stop, because that needs an approved feature first. Don't copy guarded code into an
open folder or work around the boundary.

## How work is organized

Each type of issue is a sub-issue of the one above it.

| Issue | What it is | The owner approves it with |
|---|---|---|
| `[Epic]` | A large outcome | Nothing |
| `[Feature]` | Something a person can do, and why | `factory:feature-approved` |
| `[Design]` | How to build it, and which folders it changes | Nothing. The approved feature covers it. |
| `[Story]` | One part of a design, built in one pull request | Nothing. The approved feature covers it. |

Guarded work that isn't a feature, such as a security fix, needs none of these.

When a pull request names a design, the gate goes by the design's text and the feature's approval, not
titles or other labels. When it doesn't, titles, approval labels and sub-issue links show
whether it would close planned work.

## Get a Tier 2 change approved

### Work that isn't a feature

Open the pull request without a `Design:` line. The gate passes, lists what to check for
the areas it changes, and says that no approved feature covers it. The owner decides by merging
it.

The gate fails if merging would close an epic, feature, design or story, because that
work needs an approved feature and its design. It counts an issue as a story if its title starts with
`[Story]` or it's a sub-issue of a design. This applies to Tier 0 and 1 too. Closing any
other issue is fine.

A Tier 2 pull request also fails if its description seems to name a design in a way the
gate can't read, like `Design: 13` without the `#`.


### Work with a design

1. Open an issue for the design from the owner's account, including these two headings:

   ```markdown
   ### Feature

   #12

   ### Folders

   src/api/app/modules/auth
   ```

   Under **Feature**, put only the feature's number. Under
   **Folders**, use a simple list with one path on each line. Use backticks around
   a path with double underscores, like `src/api/app/__init__.py`, or GitHub shows it in
   bold.
2. Make the design a sub-issue of its feature. The owner's approval of the feature
   (`factory:feature-approved`) is the authority for the design and its stories. The design
   needs no approval of its own, and the gate refuses one with no feature.
3. Put `Design: #13` on its own line in the pull request description, using the
   design's number.

The pull request can change only guarded files inside the **Folders** of the story it
closes, as they were when the owner locked it. The gate refuses a story that the owner
didn't lock, that was unlocked, or was edited after its last lock, because then nobody has seen
those Folders. The design's **Folders** can be edited at any time, so they don't say what
a story may change. They only help the reader: the report shows them next to the story's.
If the pull request needs another guarded file, move that file out, or have the owner
file a story that lists it. Sign-in, existing saved data, deployment and the factory's
own rules stay with the owner through the tiers and `merge.wait`, however a story's
Folders read.

Any number of approved features and designs can be open at once. Close each when its work
is finished, because a feature's approval counts until then. A design must be open, filed
from the owner's account, and a sub-issue of an approved feature.

If another open design lists the same path, or
one inside the other, the gate's report names that design and the shared paths. The note
never blocks the merge. Check that the two designs' changes work together. It compares only
the designs' **Folders**, so it misses Tier 0 or 1 files they don't list.

Editing, renaming, closing or reopening an approved feature cancels its approval. Ticking
a checkbox in it counts as an edit, but comments don't. To approve it again, the owner
removes the label and adds it back. Editing a design doesn't cancel anything.

The gate shows when the feature was approved and last edited.

### What the pull request closes

The pull request delivers one story. Put `Closes #14` on
its own line, using the story's number. The story must be:

- a sub-issue of the design, and filed from the owner's account
- open and locked
- ready to start, so every story it waits for is closed as completed

Nothing else may close when it merges, including the design, feature and epic. That
covers the branch name, the title, the description, every commit message, and issues
linked in the sidebar. An issue written with this repository's old name,
`lucusc/wellspent`, counts as one here, because GitHub still follows that name.

A Tier 0 or 1 pull request needs a design only if it closes planned work. If it has a
`Design:` line, the same rules apply.

## Get a Tier 3 change approved

1. Put only Tier 3 files in the pull request.
2. The gate fails and shows the line to post, which names the current commit:
   `/factory-approve <commit>`.
3. After reviewing that commit, the owner adds a new comment containing only that line.

A new commit needs a new comment. An edited comment doesn't count.

Agents must never add `factory:feature-approved` or
`factory:ready`, or post `/factory-approve`, even when they are signed in as the owner.
One exception: the `designs-and-stories` skill's script may add `factory:ready` to a
story of an approved feature, as described in
[Choose work for an agent](#choose-work-for-an-agent).

## Merge with the queue

The owner chooses **Merge when ready** once every check has passed. GitHub's merge queue
then combines the pull request with the latest `main` and anything ahead of it in the
queue, runs the checks on the result, and merges it if they pass.

- **A branch doesn't need the latest `main` first,** unless there's a conflict or the gate
  asks for it. Updating one adds a commit, so a Tier 3 pull request would need a new approval
  comment.
- **Don't choose it before every check has passed.** That turns on GitHub's auto-merge,
  which also merges commits pushed later.
- **The gate checks again in the queue.** It reads the pull request and its approvals as
  they are then, and judges only that pull request's own changes.

If GitHub takes a pull request out of the queue, find out which check failed and fix it.
If **Factory result** is missing, look at the **Factory gate** run in the **Actions** tab.
Then the owner chooses **Merge when ready** again.

## See what could merge by itself

The factory merge report says which open pull requests could merge without the owner, and
why each of the others waits. In `report` mode, which is how it ships, it only reports:
it merges nothing and changes nothing on GitHub, so the owner still merges every pull
request. For each one it says "would merge" or "would wait", with the reasons.

The rules are in `merge` in the policy. If a setting is missing, unknown or written twice,
nothing can merge.

| Kind of pull request | What the report says |
|---|---|
| Tier 0 or 1, with no design | It could merge, if it meets everything below |
| Tier 3, approved with `/factory-approve` | It could merge once `tier_3` is on |
| A story of an approved feature that also has `factory:auto-merge` | It could merge. Both labels must be the owner's, and the feature can't have been edited since |
| Anything else | The owner merges it |

Every pull request needs all of these:

- The gate passes it now, when its rules run again.
- It isn't a draft. Its branch can be behind `main`, because the queue tests them together.
- The newest CI run for its newest commit passed, with every CI job in `required_checks`.
- No other pull request from this repository has used its branch or has the same commit,
  and its base has always been `main`.

A Tier 3 pull request also can't close any issue when it merges.

Feature API files (`src/api/app/features/**`) are on `merge.allowed`, so they can merge
under an approved feature. Sign-in, existing saved data, deployment and the factory itself
never can.

Everything waits while the line is paused (see [Pull the cord](#pull-the-cord)), and
until CI passes on the newest commit of `main`. It also waits if a revert is among the
newest commits on `main`, until the owner resumes on the pause issue.

### Read the report

In the repository's **Actions** tab, choose **Factory merge report**, then open the newest
run with a green check mark. The report is in its summary. If GitHub allows fewer than 500
more requests that hour, the summary says so instead, and a later run makes the report.

`factory-merge.yml` makes a new report, one at a time, about every open pull request:

- when CI or the gate finishes, including CI on `main`
- when `main` changes
- when the owner adds, edits or deletes a comment on a pull request with `/qa-passed`,
  `/qa-failed` or `/factory-approve`
- when `factory:paused` or `factory:stop` is added to an issue or removed
- when the owner adds, edits or deletes a `/factory-stop` or `/factory-resume` comment
- about once an hour
- when someone chooses **Run workflow** on `main`

Other comments and labels also start a run, but it's skipped. A cancelled run was replaced
by a newer one. A failed one couldn't make the report, and its summary or log says why.

GitHub turns the workflow off if nothing happens in the repository for 60 days. To turn it
back on, open it in the **Actions** tab and choose **Enable workflow**.

The workflow can only read, has no key, and takes the rules from `main`.

To run the report yourself, set `GITHUB_REPOSITORY` and `GITHUB_TOKEN`, then run
`python -m factory.merge`. The token only needs to read.

### What waits for the owner

For Tier 0 and 1, and for stories, any of these makes it wait:

- Anything in one of the policy's `areas`, and any guarded file.
- Files that `wait` lists, such as the navigation and each feature's `index.js`, and new
  feature folders.
- Deleted or moved files, links, and files that can be run.
- API features, and anything else that `allowed` and `styling_only` don't list.
- Shared components, unless only their plain `class` attributes changed.
- An existing test file, unless it only gained imports and new tests at its end that
  don't skip, mock or share setup. A new test file can use the setup it needs.
- A style whose imports or special rules changed, or any change to a file whose styles use
  images or escapes.
- Changed or moved lines in web code that use an amount or one of the policy's `words`
  about money or deleting, that add `required`, or that use a test file. When two lines
  swap places, both count as moved. In a stylesheet, only quoted text counts.
- New or changed web code that inserts HTML, uses `fetch` or the shared request helpers,
  imports from `src/web/src/modules/`, uses another site's address, or reads what the
  browser saves.
- **One exception, for a story under a feature with both owner labels:** inside the
  feature folders the story listed when it was locked (`src/api/app/features/<f>/` and
  `src/web/src/features/<f>/`), the money and deleting words and the existing-test-file
  rule don't apply. Its tests can change anywhere, but still can't skip, mock or share
  setup. Reference examples and CI guard the calculations, not a reader. Shared files,
  other features and work outside a feature keep every rule here.
- Web code and tests over 2,000 lines or 100,000 characters.
- A Tier 0 or 1 pull request that mentions an open epic, feature, design or story, or
  changes files that an open design covers.
- Any answer to the UX review except "None of these".

### The QA report

Tier 0 and 1 pull requests and stories also need a comment from the owner's account about
the newest commit. The newest one counts, and an edited one doesn't. Put each result on
one line:

```markdown
/qa-passed <full commit>
Builds: nothing planned
Small screens: passed. The menu fits at 360 pixels wide.
Keyboard: passed. Every link can be reached with Tab.
Sign in: still for a person. Nobody has signed in with the owner's provider.
Reviewer: passed
Security reviewer: not needed. Only text changed.
Screenshots:
![The page after the change](https://github.com/user-attachments/assets/...)
```

- **Builds** is `nothing planned`, or `story #14` for a story.
- At least one other line says what was checked and what was seen. Each of those lines
  starts its result with `passed.` or, for something only a person can check,
  `still for a person.` and what is left. That is not a failure, and QA doesn't have to
  post again, but the merge report waits for the owner to check it. At least one line
  must still say `passed.`
- **Security reviewer** is `passed`, or `not needed.` with a reason.
- **Screenshots** comes last. It needs an image if a `.vue` or `.css` file changed. For
  other web code, it can say `nothing visible changed`.

If QA doesn't pass it, the comment starts with `/qa-failed <full commit>`. It waits until
a newer comment passes it.

## Where the result comes from

A pass says why it passed:

| Result | Meaning |
|---|---|
| No approval needed | Tier 0 or 1, with no design |
| A story of an approved feature | The owner approved the feature, and the story's design is under it |
| No approved feature, so the owner decides by merging | Nobody has approved this yet |
| The owner approved this commit | Tier 3 |

In the code, that's `Report.outcome`.

`main` should require **Factory result**. A dedicated GitHub App reports it, and no
workflow without the App's key can create or change it. In the ruleset, set the App as its
source. Two jobs do the checking, and both take the rules from `main`:

- **Factory gate** runs when a pull request changes, and reports on its newest commit.
- **Factory gate for the merge queue** runs when CI starts in the queue, and reports on the
  commit the queue made. First it confirms that this commit merges the newest commit of the
  pull request it's for. That works only while the queue's merge method is **Merge commit**.
  It also confirms that merging changes only the files that the gate checked, and in the
  same way: added, edited or removed. If `main` has moved a file that the pull request
  edits, for example, Git makes the edit in the new place, so the branch has to take in
  `main` first.

Only the queue's own job reports on a commit that the queue made.

While the queue is on, don't require either job. The first doesn't run in the queue, and
the second runs only there.

Every run starts a new **Factory result** as in progress, then finishes it. The newest
one replaces the ones before it. If a run crashes or is cancelled after that, its result
stays in progress and blocks the merge. If it stops sooner, for example because the App's
key is missing or was revoked, a pull request can still show an older result. That alone
can't merge it, because the queue's commit is new and has no result until the App reports
one. Even so, don't add a pull request to the queue while its newest gate run is missing,
cancelled or failed. To run the gate again, edit the pull request description. That doesn't
check the queue's commit again, so for that, take the pull request out of the queue and add
it again.

The gate's token for the App can only write checks, and only in this repository. The
App's ID is the variable `FACTORY_APP_ID` and its key is the secret
`FACTORY_APP_PRIVATE_KEY`. Both are in the `factory-gate` environment, which only `main`
can use. Keep it that way, and never put the key in a repository secret, because
workflows on any branch can read those.

To replace the key, create a new one in the App's settings, update the secret, check that
the gate can still report, then delete the old key.

The App's check isn't in `required_checks` in the policy, because that list covers only
jobs in this repository.

## Checks for guarded areas

The gate lists the ones that apply on each Tier 2 pull request. It can't tell whether
the owner did their part.

| Area | CI checks | The owner checks |
|---|---|---|
| Sign-in | Nothing specific to the change | The security reviewer agent reviewed the final version, and a test covers the case being changed |
| Migrations | A database holding sample data upgrades one step at a time with nothing lost, and every table and column has sample data | The sample data looks like real use |
| Engine, tax data, reference cases | Nothing about whether a figure is right | Each figure has an official source and the date it was checked, and the result matches a hand calculation |
| Dependencies | Packages that ship have no known vulnerabilities (high severity or above for web), and no pull request adds a vulnerable package | The design or pull request gives a reason and license for each new package |
| Third-party code | Nothing | Any code copied from elsewhere has had its license checked and is listed in `THIRD_PARTY_NOTICES.md` |
| `.github/`, `scripts/` | Every required check exists, runs its main commands and can fail | No check does less than it did before |
| Deployment, Dockerfiles | The stack starts, and network isolation passes | Nothing extra |

The gate can't recognize copied code. It shows the third-party check when a Tier 2 pull
request changes `THIRD_PARTY_NOTICES.md`, the copied skills or a package list. If any
other pull request copies code in, make the same check yourself.

CI also checks that features stay inside their boundary:

- Features import only what a module shares: the names in `__all__` in the API module's
  `__init__.py`, or the web module's `index.js`. A feature that needs something a module
  doesn't share yet also needs a small Tier 2 change.
- Modules never import features.
- API routes start with `/api/<feature>`, and can't use the sign-in or admin paths.
- Features can't add WebSocket routes or mount other apps, because the sign-in check
  covers only HTTP routes.

This catches mistakes. It won't stop code written to hide what it does.

## UX review

The design, story and fix forms, and the pull request template, ask whether a change
affects wording about money, navigation, new required fields, or actions that delete or
can't be undone. If it does, a person looks at the screens before merging. The gate
doesn't check this. The [merge report](#see-what-could-merge-by-itself) reads the answer.

## Choose work for an agent

`python -m factory.pick` prints the next issue an agent could take. It changes nothing
itself. A scheduled job in the owner's Copilot app runs it.

The job first runs the `designs-and-stories` script with `sync --remove-only --apply`.
That takes `factory:ready` off any story that hasn't started and no longer qualifies,
such as when its feature is no longer approved. If that fails, the job doesn't run the
picker.

An issue qualifies when:

- it was filed from the owner's account
- the owner added `factory:ready`, or the `designs-and-stories` script added it to a
  story of an approved feature
- it's locked, and nobody else has commented on it
- it isn't assigned
- its **Folders** are all Tier 0 or 1
- no open pull request covers the same feature or folder

It chooses nothing while the line is paused or a revert is among the newest commits on
`main`, and skips an issue that is stopped or under a stopped item. It also waits while
the limit on
open agent pull requests is reached. The limit is `picker.max_open_agent_prs` in the
policy.

The script adds `factory:ready` only through `sync --apply`, and only when:

- the story is a sub-issue of a design that has a feature, and the gate would accept the
  owner's approval of the feature
- the design and story both pass the script's `check`, and the design's criteria still
  match the feature's
- the story names that design, and has the title, outcome and criteria the design gives it
  (one part of a split story has its own title and outcome, and a share of the criteria)
- its **Folders** are all Tier 0 or 1, and inside the ones the design gives it
- its **Waits for** names exactly the stories the design says, including every part of a
  split one, and those have all the criteria the design gives them
- each story under **Waits for** is also linked on GitHub, and every issue linked that way
  is closed as completed
- it was filed from the owner's account, and is open and locked
- it hasn't started: nobody is assigned, and no open pull request says it closes it
- it doesn't have `factory:needs-owner`
- the factory isn't paused

To run the picker, set `GITHUB_REPOSITORY` and `GITHUB_TOKEN`. Run it from one place
at a time.

## Settings the factory depends on

These are repository settings that nothing here can check. If one changes, the factory
stops working.

- **Actions policy "Allow the factory gate to start".** It allows `pull_request_target`
  and `workflow_run` to start `factory-gate.yml`, and nothing else. Without it the gate
  never runs, so **Factory result** is never reported.
- **The merger App, the environment `factory-merge` and the label `factory:auto-merge`,**
  described in [Merge by itself](#merge-by-itself). They matter only once `mode` is
  `merge`.
- **Labels `factory:stop` and `factory:paused`, and issue #1** as the pause issue. A
  label that doesn't exist can't be added, so the cord doesn't work without them.
- The rules on `main` and the merge queue settings, described in the first item of
  [Known gaps](#known-gaps).

## Merge by itself

Only `mode` in `merge` of the policy turns this on. It ships as `"report"`. Turning it on
is its own Tier 3 pull request, after at least five pull requests have gone through the
report and the owner agrees it judged them right.

- **The label `factory:auto-merge`** goes on a feature, added only by the owner. A story
  can merge by itself only if its feature has both this label and
  `factory:feature-approved`, each added by the owner (GitHub can show the repository's
  organization as the one who did it, and that counts), and the feature hasn't been
  edited since. Remove the label to switch it off.
- **In `merge` mode,** the `queue` job of **Factory merge report** runs after the report.
  It reads the mode first, and is skipped in `report` mode, so the key is never used.
  Right before queueing it looks again at the stop state (the pull request, its story and
  feature, and #1), whether `main` is red or has a revert, and whether the head moved. It
  then calls GraphQL `enqueuePullRequest` with `expectedHeadOid` set to the commit it
  judged, so GitHub refuses if the branch moved. The queue then tests it with the latest
  `main`. It never calls `enablePullRequestAutoMerge` and never merges directly. A Tier 3
  pull request is never queued by it.
- **The merger App** is a second GitHub App, apart from the gate's. Permissions: Contents
  read and write, Pull requests read and write, Metadata read, Issues read. No webhook.
  Install it only on this repository. It asks for a token with only contents write, pull
  requests write and issues read.
- **The environment `factory-merge`** holds the variable `FACTORY_MERGE_APP_ID` and the
  secret `FACTORY_MERGE_APP_PRIVATE_KEY`. Its deployment branches are limited to `main`.
  Create it, with that rule, before turning `merge` on. A job that names an environment
  that doesn't exist makes one with no rules.

## Pull the cord

Only the owner can stop work. A label or comment from anyone else does nothing. Trusted
code checks this, not an agent's prompt.

| To stop | Do this on it |
|---|---|
| One feature, story or pull request, and everything under it | Add `factory:stop`, or comment `/factory-stop <why>` |
| The whole line | Add `factory:paused` to issue #1 (`cord.pause_issue`), or comment `/factory-stop all` on #1 |
| Restart either | Comment `/factory-resume` on the same item |

A command counts only on the first line of an owner's comment. A resume restarts an item
only if it is newer than the stop. Removing the label also restarts it.

### What a stop does

- The picker and the approved-work checks start nothing that is stopped or under a stopped
  item, and nothing at all while the line is paused.
- **Factory result** fails for a pull request that is stopped, or whose story, design or
  feature is stopped, or while the line is paused. So it can't merge or enter the queue. A
  stop or resume starts the recheck of every open pull request.
- The merge report checks again before it says anything could merge. Any later automatic
  merging must do the same, right before acting.
- Agents read the stop state before each step, stop work, and post a stop report.

### Stop report

Within about 10 minutes (`cord.report_minutes`) of a stop, the item gets a comment that
starts with `## Stop report`. The template is in `.github/guide/stop-report.md`. It says
what was asked, what the factory understood, what is built so far, why it stopped, and 2
or 3 ways to continue. Agents write it. Trusted code can't write comments, so the merge
report lists a stopped item that still has none.

### Automatic stops

Trusted code can't add a label or comment, so it records an automatic stop as a failing
**Factory result** on the pull request, with a problem that starts "Automatic stop". The
merge report shows it too. These stop by themselves, with the thresholds in `cord` in the
policy:

| Stop | Threshold |
|---|---|
| The same CI job fails | On the newest 3 commits of a pull request, which is 2 fix rounds (`fix_rounds`) |
| A change reaches a tier its feature doesn't allow | A pull request names a design but changes Tier 3 files |
| `main` goes red, or a revert lands | CI fails on `main`, or a commit that starts "Revert" is among the newest 10 (`revert_window`) |
| A reference example doesn't match | A CI job named in `reference_checks` fails. It is empty until CI has a job for the reference examples. |

A `/factory-resume` on the pull request starts the failure count again. A resume on #1
clears a revert stop.

Later, once there is data and a place to write: a spend limit, previews sent back twice,
and bugs that escape to `main`. They aren't built.

### Practice stop

After this merges, the owner runs one on purpose: comment `/factory-stop practice` on a
small open story or pull request, check that **Factory result** fails and a stop report
appears, then comment `/factory-resume` and check that it passes again. Do the same for
`/factory-stop all` on #1.

## Known gaps

- **The rules on `main` are repository settings.** Nothing here can tell if someone
  changes them. They should require a pull request, **Factory result**, every check in
  `required_checks`, and the merge queue. They shouldn't require branches to be up to date
  before merging. If you turn the queue off, require **Factory gate** and up-to-date
  branches in the same settings change. The queue needs:
  - **Merge commit** as its method.
  - **Only merge non-failing pull requests** turned on. Without it, a pull request that the
    gate refused could merge if the one behind it in the queue passed.
  - A build concurrency of 1, and 1 as the most and fewest pull requests to merge at once.
    With more, the gate could check a pull request before the ones ahead of it merge. Then
    two could close the same story, or one could merge under rules that the one ahead of it
    changes.
- **The queue checks each pull request once.** After that, taking an approval away, changing
  the title or description, or linking another issue doesn't stop the merge. To stop it, take
  the pull request out of the queue.
- **A changed feature can leave an old result showing.**
  `factory-recheck.yml` runs the gate again when an approved one is edited, closed or
  reopened, or an approval label is added or removed. Until that finishes, or if it
  fails, the old result still shows. It doesn't run when a design is unlinked from its
  feature, and GitHub can't run a check again after 30 days. In those cases, edit the pull
  request description to run the gate again.
- **Changing a story doesn't recheck its pull request.** Neither does linking an issue
  in the sidebar, or changing the title, parent or approval labels of an issue that a
  pull request without a `Design:` line closes. Before merging, check what the pull
  request closes. To run the gate again, edit the pull request description.
- **Anyone who can edit issues can change which stories a design has, and their order.**
  Those are links on GitHub, not part of the text the owner approved.
- **Anyone who can edit a design can change its Folders,** but that no longer widens
  what a story may change. The gate reads the story's own Folders, and only if the story
  was locked after its last edit. Only the owner's lock counts, but anyone who can edit
  issues can still edit a story and wait for the owner to lock it unread, so read the
  story's Folders in the gate's report.
- **The gate doesn't stop two designs for the same feature.** Stories wait only
  for the ones linked to them, so both designs could build the same thing. When a new
  design replaces another, close the old one.
- **The gate can't tell that a pull request is for a story** unless it closes the story or
  has a `Design:` line. A Tier 2 one still says that no approved feature covers it.
- **Changing the policy doesn't recheck open pull requests.** Edit their descriptions.
- **A pull request can change `ci.yml` for its own run.** That makes it Tier 2, so read
  those changes closely.
- **Local agents use the owner's account.** GitHub can't tell their approvals from the
  owner's.
- **Copilot cloud agent pull requests wait for the owner.** On #25, GitHub held both CI
  and **Factory gate** for the owner's approval each time the agent pushed. A gate run
  started by editing the title wasn't held, and neither were the runs started when the
  owner updated the branch. Wait for the agent to finish, then approve any run still held
  for the newest commit. A held run for an older commit fails with "The pull request has a
  newer commit than the one being checked", as run 52191909717 did. That doesn't affect
  the newest commit.

## Improvement log

When the same mistake happens twice, add a rule that prevents it: a test or check if
possible, otherwise a line in `AGENTS.md`. Record it here.

| Date | What went wrong twice | Rule added |
|---|---|---|
| | | |
