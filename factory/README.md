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
| 2, guarded | Everything else | CI passes, and the owner decides by merging, unless it builds a feature. Then it needs an approved design. |
| 3, owner | `factory/` and `.github/workflows/factory-gate.yml` | CI passes, its own pull request, and the owner's approval of the exact commit |

The Tier 1 folders are `src/api/app/features/`, `src/web/src/features/`,
`src/web/src/components/` and `src/web/src/styles/`.

- New folders are Tier 2 until someone adds them to the policy.
- Dependency files, Dockerfiles, agent instructions and `tests/reference/` are Tier 2
  wherever they are. So are README files in `.github/`, `.agents/` and
  `tests/reference/`.
- Secrets, `.env` files and household data are always rejected. That includes
  spreadsheets, CSV files, bank exports and PDFs. The root `.env.example` is fine.
- Pull requests from forks, or into any branch other than `main`, are rejected.

If Tier 0 or 1 work turns out to need a Tier 2 file, stop and ask. Don't work around
the boundary.

## How work is organized

Each type of issue is a sub-issue of the one above it.

| Issue | What it is | The owner approves it with |
|---|---|---|
| `[Epic]` | A large outcome | Nothing |
| `[Feature]` | Something a person can do, and why | `factory:feature-approved` |
| `[Design]` | How to build it, and which folders it changes | `factory:design-approved` |
| `[Story]` | One part of a design, built in one pull request | Nothing |

Guarded work that isn't a feature, such as a security fix, needs none of these.

When a pull request names a design, the gate goes by the text the owner approved, not
titles or other labels. When it doesn't, titles, approval labels and sub-issue links show
whether it would close planned work.

## Get a Tier 2 change approved

### Work that isn't a feature

Open the pull request without a `Design:` line. The gate passes, lists what to check for
the areas it changes, and says that no design was approved. The owner decides by merging
it.

The gate fails if merging would close an epic, feature, design or story, because that
work needs an approved design. It counts an issue as a story if its title starts with
`[Story]` or it's a sub-issue of a design. This applies to Tier 0 and 1 too. Closing any
other issue is fine.

A Tier 2 pull request also fails if its description seems to name a design in a way the
gate can't read, like `Design: 13` without the `#`.

The owner can still approve a design first, for example to agree on a risky change before
it's built. Then the steps below apply.

### Work with a design

1. Open an issue for the design from the owner's account, including these two headings:

   ```markdown
   ### Feature

   #12

   ### Folders

   src/api/app/modules/auth
   ```

   Under **Feature**, put only the feature's number, or `None:` and a reason. Under
   **Folders**, use a simple list with one path on each line. Use backticks around
   a path with double underscores, like `src/api/app/__init__.py`, or GitHub shows it in
   bold.
2. If it has a feature, make the design a sub-issue of it. The owner approves the
   feature first. It can be moments before the design.
3. The owner reads the design and adds `factory:design-approved`.
4. Put `Design: #13` on its own line in the pull request description, using the
   design's number.

The pull request can change only guarded files inside the design's **Folders**, plus any
Tier 0 or 1 files. If it needs another guarded file, move that file out, or have the
owner add it to the design and approve it again.

Any number of approved features and designs can be open at once. Close each when its work
is finished, because its approval counts until then.

If another open design with the `factory:design-approved` label lists the same path, or
one inside the other, the gate's report names that design and the shared paths. The note
never blocks the merge. Check that the two designs' changes work together. It compares only
the designs' **Folders**, so it misses Tier 0 or 1 files they don't list.

Editing, renaming, closing or reopening an approved feature or design cancels its
approval. Ticking a checkbox in it counts as an edit, but comments don't. To approve it
again, the owner removes the label and adds it back. After approving a feature again,
approve its design again too.

The gate shows when each issue was approved and last edited.

### What the pull request closes

For a design with a feature, the pull request delivers one story. Put `Closes #14` on
its own line, using the story's number. The story must be:

- a sub-issue of the design, and filed from the owner's account
- open and locked
- ready to start, so every story it waits for is closed as completed

Nothing else may close when it merges, including the design, feature and epic. That
covers the branch name, the title, the description, every commit message, and issues
linked in the sidebar.

For a design without a feature, the pull request may close the design and nothing else.

A Tier 0 or 1 pull request needs a design only if it closes planned work. If it has a
`Design:` line, the same rules apply.

## Get a Tier 3 change approved

1. Put only Tier 3 files in the pull request.
2. The gate fails and shows the line to post, which names the current commit:
   `/factory-approve <commit>`.
3. After reviewing that commit, the owner adds a new comment containing only that line.

A new commit needs a new comment. An edited comment doesn't count.

Agents must never add `factory:feature-approved`, `factory:design-approved` or
`factory:ready`, or post `/factory-approve`, even when they are signed in as the owner.
One exception: the `designs-and-stories` skill's script may add `factory:ready` to a
story of an approved design, as described in
[Choose work for an agent](#choose-work-for-an-agent).

## Update the branch before merging

A pull request can merge only when its branch contains the latest `main`. After each
merge, every other open pull request needs **Update branch** and a new set of checks.
Updating adds a commit, so a Tier 3 pull request also needs a new approval comment.

## Where the result comes from

A pass says why it passed:

| Result | Meaning |
|---|---|
| No approval needed | Tier 0 or 1, with no design |
| A story of an approved design | The owner approved the design and its feature |
| An approved design without a feature | The owner approved the design |
| No approved design, so the owner decides by merging | Nobody has approved this yet |
| The owner approved this commit | Tier 3 |

In the code, that's `Report.outcome`.

Each run gives two results, and `main` should require both:

- **Factory result** is the one to trust. A dedicated GitHub App reports it, and no
  workflow without the App's key can create or change it. In the ruleset, set the App as
  its source.
- **Factory gate** is the job that does the checking. It's the backstop for when the App
  can't report, for example because its key is missing or was revoked: the job fails, and
  that blocks the merge. In the ruleset, set GitHub Actions as its source.

Every run starts a new **Factory result** as in progress, then finishes it. The newest
one replaces the ones before it. If a run crashes or is cancelled after that, its result
stays in progress and blocks the merge. If it stops sooner, only **Factory gate** blocks
the merge, so don't merge while the newest gate run is missing, cancelled or failed. To
run the gate again, edit the pull request description.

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
doesn't check this.

## Choose work for an agent

`python -m factory.pick` prints the next issue an agent could take. It changes nothing
itself. A scheduled job in the owner's Copilot app runs it.

The job first runs the `designs-and-stories` script with `sync --remove-only --apply`.
That takes `factory:ready` off any story that hasn't started and no longer qualifies,
such as when its design is no longer approved. If that fails, the job doesn't run the
picker.

An issue qualifies when:

- it was filed from the owner's account
- the owner added `factory:ready`, or the `designs-and-stories` script added it to a
  story of an approved design
- it's locked, and nobody else has commented on it
- it isn't assigned
- its **Folders** are all Tier 0 or 1
- no open pull request covers the same feature or folder

It chooses nothing while any issue has the `factory:paused` label, or while the limit on
open agent pull requests is reached. The limit is `picker.max_open_agent_prs` in the
policy.

The script adds `factory:ready` only through `sync --apply`, and only when:

- the story is a sub-issue of a design that has a feature, and the gate would accept the
  owner's approval of both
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

## Known gaps

- **The rules on `main` are repository settings.** Nothing here can tell if someone
  changes them. They should require a pull request, **Factory result**, every check in
  `required_checks`, and branches to be up to date before merging.
- **A changed design or feature can leave an old result showing.**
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
- **The gate doesn't limit a design without a feature to one pull request.**
- **The gate doesn't stop two approved designs for the same feature.** Stories wait only
  for the ones linked to them, so both designs could build the same thing. When a new
  design replaces another, close the old one.
- **The gate can't tell that a pull request is for a story** unless it closes the story or
  has a `Design:` line. A Tier 2 one still says that no design was approved.
- **Changing the policy doesn't recheck open pull requests.** Edit their descriptions.
- **A pull request can change `ci.yml` for its own run.** That makes it Tier 2, so read
  those changes closely.
- **Local agents use the owner's account.** GitHub can't tell their approvals from the
  owner's.
- **Copilot cloud agent pull requests wait for the owner.** On #25, GitHub held both CI
  and **Factory gate** for the owner's approval each time the agent pushed. A gate run
  started by editing the title wasn't held, and neither were the runs started when the
  owner updated the branch. Wait for the agent to finish, update the branch if it's
  behind, then approve any run still held for the newest commit. A held run for an
  older commit fails with "The pull request has a newer commit than the one being
  checked", as run 52191909717 did. That doesn't affect the newest commit.

## Improvement log

When the same mistake happens twice, add a rule that prevents it: a test or check if
possible, otherwise a line in `AGENTS.md`. Record it here.

| Date | What went wrong twice | Rule added |
|---|---|---|
| | | |
