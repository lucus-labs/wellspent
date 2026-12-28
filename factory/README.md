# Factory guide

The factory decides how much approval a pull request needs. It looks only at which
files changed, so the same rules apply to people and agents. The owner merges every
pull request.

[`policy.json`](policy.json) holds the exact rules. If this guide and the policy
disagree, the policy wins.

## Tiers

A pull request takes the highest tier of any file it touches. When a file moves, both
its old and new locations count.

| Tier | What it covers | What it needs |
|---|---|---|
| 0, open | `docs/`, and new test files outside `factory/` | CI passes |
| 1, standard | Feature folders, shared web components and styles, `tests/` | CI passes |
| 2, guarded | Everything else | CI passes, and an approved plan |
| 3, owner | `factory/` and `.github/workflows/factory-gate.yml` | CI passes, its own pull request, and the owner's approval of the exact commit |

The Tier 1 folders are `src/api/app/features/`, `src/web/src/features/`,
`src/web/src/components/` and `src/web/src/styles/`.

- New folders are Tier 2 until someone adds them to the policy.
- Dependency files, Dockerfiles, agent instructions and `tests/reference/` are Tier 2
  wherever they are.
- Secrets, `.env` files and household data are always rejected. That includes
  spreadsheets, CSV files, bank exports and PDFs. The root `.env.example` is fine.
- Pull requests from forks, or into any branch other than `main`, are rejected.

If Tier 0 or 1 work turns out to need a Tier 2 file, stop and ask. Don't work around
the boundary.

## Get a Tier 2 change approved

1. Open an issue with the **Tier 2 plan** form.
2. The owner reads it and adds the `factory:plan-approved` label.
3. Put `Plan: #12` on its own line in the pull request description, using the plan's
   number. Don't write "Closes #12" unless this is the plan's last pull request.

One plan can cover several pull requests. Only one approved plan can be open at a time,
so close it when the work is finished. A reopened plan needs approving again.

Editing the plan's title or text cancels the approval, and so does ticking a checkbox
in it. To approve it again, the owner removes the label and adds it back. Comments
don't affect approval.

## Get a Tier 3 change approved

1. Put only Tier 3 files in the pull request.
2. The gate fails and shows the line to post, which names the current commit:
   `/factory-approve <commit>`.
3. After reviewing that commit, the owner adds a new comment containing only that line.

A new commit needs a new comment. An edited comment doesn't count.

Agents must never add `factory:plan-approved` or `factory:ready`, or post
`/factory-approve`, even when they are signed in as the owner. One exception: the
[`goals-and-slices`](../.github/skills/goals-and-slices/SKILL.md) skill's script may add
`factory:ready` to a slice of an approved goal, as described in
[Choose work for an agent](#choose-work-for-an-agent).

## Update the branch before merging

A pull request can merge only when its branch contains the latest `main`. After each
merge, every other open pull request needs **Update branch** and a new set of checks.
Updating adds a commit, so a Tier 3 pull request also needs a new approval comment.

## Where the result comes from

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
| Dependencies | Packages that ship have no known vulnerabilities (high severity or above for web), and no pull request adds a vulnerable package | The plan gives a reason and license for each new package |
| Third-party code | Nothing | Any code copied from elsewhere has had its license checked and is listed in `THIRD_PARTY_NOTICES.md` |
| `.github/`, `scripts/` | Every required check exists, runs its main commands and can fail | No check does less than it did before |
| Deployment, Dockerfiles | The stack starts, and network isolation passes | Nothing extra |

The gate can't recognize copied code. It shows the third-party check when a Tier 2 pull
request changes `THIRD_PARTY_NOTICES.md`, the copied skills or a package list. If any
other pull request copies code in, make the same check yourself.

CI also checks that features stay inside their boundary:

- Features import only what a module shares: the names in `__all__` in the API module's
  `__init__.py`, or the web module's `index.js`. No API module shares anything yet, so
  the first feature that needs the database also needs a small Tier 2 change.
- Modules never import features.
- API routes start with `/api/<feature>`, and can't use the sign-in or admin paths.
- Features can't add WebSocket routes or mount other apps, because the sign-in check
  covers only HTTP routes.

This catches mistakes. It won't stop code written to hide what it does.

## UX review

The issue forms, and any pull request template, ask whether a change affects wording
about money, navigation, new required fields, or actions that delete or can't be undone.
If it does, a person looks at the screens before merging. The gate doesn't check this.

## Choose work for an agent

`python -m factory.pick` prints the next issue an agent could take. It changes nothing
itself. A scheduled job in the owner's Copilot app runs it.

The job first runs `goals.py sync --remove-only --apply`, from the `goals-and-slices`
skill. That takes `factory:ready` off any slice that hasn't started and no longer
qualifies, such as when its goal is no longer approved. If that fails, the job doesn't
run the picker.

An issue qualifies when:

- it was filed from the owner's account
- the owner added `factory:ready`, or the `goals-and-slices` script added it to a slice
  of an approved goal
- it's locked, and nobody else has commented on it
- it isn't assigned
- its **Folders** are all Tier 0 or 1
- no open pull request covers the same feature or folder

It chooses nothing while any issue has the `factory:paused` label, or while the limit on
open agent pull requests is reached. The limit is `picker.max_open_agent_prs` in the
policy.

The script adds `factory:ready` only through `goals.py sync --apply`, and only when:

- the owner's approval of the slice's goal still stands
- the slice's **Folders** are all Tier 0 or 1
- every slice it waits for is finished
- it's open and locked, and hasn't started
- it has no open question for the owner
- the factory isn't paused

To run the picker, set `GITHUB_REPOSITORY` and `GITHUB_TOKEN`. Run it from one place
at a time.

## Known gaps

- **The rules on `main` are repository settings.** Nothing here can tell if someone
  changes them. They should require a pull request, **Factory result**, every check in
  `required_checks`, and branches to be up to date before merging.
- **A plan change takes a moment to reach a pull request.** `factory-recheck.yml` runs
  the gate again when a plan or a Tier 3 approval changes. Until that finishes, the old
  result is still showing. GitHub can't run a check again after 30 days; edit the pull
  request description to start a new one.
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
