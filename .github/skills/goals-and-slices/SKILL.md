---
name: goals-and-slices
description: Size a request for Wellspent, then turn it into one small issue, or one small goal built in two to four slices. Use when planning a feature, splitting up larger work, drafting or filing a goal or its slices, or deciding what to build next.
---

# Goals and slices

Read [AGENTS.md](../../../AGENTS.md) and the [factory guide](../../../factory/README.md)
first. If they disagree with this, they win.

- A **goal** is one thing someone will newly be able to do. The owner approves it.
- A **slice** is one issue and one pull request that gets part of the way there. It
  crosses the database, API and screen as needed, so there's something to try after it.

## 1. Size the request

| Size | Test | What to do |
| --- | --- | --- |
| Issue | One pull request can do all of it | Draft one issue. Use **Feature or task**, or **Tier 2 plan** if it needs guarded files. Give the owner the draft, with any questions in your reply, and stop here. The script files only goals and their slices. |
| Goal | One outcome, two to four slices, and every table, column and field is used by one of them | Draft one goal |
| Too big | Anything else, or you can't tell | Say why, list smaller goals in order, and draft only the first |

When it's too big, write each goal as a sentence starting "You can". Put first the
smallest one that's useful even if the others never happen. It should need the least new
data and the fewest assumptions. Later goals stay one line each, because what you learn
from the first will change them.

Drafting a goal means the goal and its `## Slices` list. Write the slice issues after the
owner approves it.

Words like "manage", "safe", "complete" or "everyone" usually hide several goals. Ask
what the person would do first, on one screen.

## 2. Trace it before showing anyone

List the slices you expect, then follow each one through the real code. Open the files;
don't guess from folder names. For each slice, find:

- **Screen:** where it appears, and which file adds it to the navigation.
- **API:** the route, who may call it, and what lists the allowed routes.
- **Calculation:** formulas belong in the engine, and rates in the tax data.
- **Saved data:** what creates it, what connects to it, and what that code shares with
  features. If nothing shares it yet, that change is part of the slice.
- **Copies:** everywhere a saved amount could also end up, such as logs, error messages,
  backups, exports and test data.
- **Packaging and CI:** whether a new file is copied into the image, which build and
  install commands need to know about it, such as the `Makefile`, and which checks or
  tests list files by name.

Check every path against the tiers in [`policy.json`](../../../factory/policy.json). Tier 3
paths can't be in a goal. They need their own pull request first.

## 3. Draft the goal

Use these headings, under 200 words in total:

- **Outcome:** one sentence starting "You can".
- **Done when:** things the owner can check by using it.
- **Folders:** only the guarded paths from your trace, one per line. If there are none,
  list the open folders. You can list a guarded folder that doesn't exist yet. In your
  reply, say it's new and name the file or rule that shows it's needed, such as
  `factory/policy.json`.
- **Not included:** what someone might expect but won't get.
- **Ask me about:** decisions only the owner can make, each with what you'd choose. Write
  "Nothing" if there are none.

Under `## Slices`, list the slices and their paths. The script checks this part but
doesn't file it, so add it to the goal as a comment afterwards.

- Each slice has one result, finishing "After this merges, you can...". It holds only what
  that result uses, along with its own tests, and nothing that could ship separately.
- Split a slice when it has a second result, not because it's long.
- Don't split by layer. "Add the table" and "add the API" aren't slices.
- If a slice really can't be useful alone, start it "This only prepares for slice 2:" and
  name what it makes possible. A goal can have one of those at most.

## 4. Go through the checklist

The script can't judge these. Answer each one in your reply:

- [ ] Is the outcome one thing, with no "and" joining a second one?
- [ ] If the work stopped after this goal, would it still be worth having?
- [ ] After each slice, what can someone open and try? Is that one result, with nothing
      in the slice that could ship separately?
- [ ] For each new table, column, field and setting: which slice reads it? Remove the
      ones without an answer.
- [ ] Does each guarded path come from a file you opened, and is any missing? Opened means
      you read it, not only found it in a search.
- [ ] Could an amount be wrong or misleading? Say what the screen will tell people.
- [ ] Is every guess labelled as one, or asked under **Ask me about**?

## Worked example

Request: "Make Wellspent safe for everyone in the house to use."

**Too big.** It could mean passwords, shared computers, or who sees what. Smaller goals:

1. You can sign out a device you no longer use.
2. You can see when someone signs in to your account from somewhere new.
3. You can choose what others in the house can see.

The first is useful alone. The trace found that sign-ins are already saved with their
start and last-used times, so nothing new is stored. The sign-in module owns that table
and the list of allowed routes, so both slices need it. The screen is an open feature.

```markdown
# Sign out a device you no longer use
### Outcome
You can sign out a device you no longer use.
### Done when
- You can see each place you're signed in and when it was last used.
- After you sign one out, that device has to sign in again.
- You can't see or end anyone else's sign-ins.
### Folders
src/api/app/modules/auth
### Not included
Naming devices, showing where they are, or alerts about new sign-ins.
### Ask me about
Should signing out the device you're using be on this list too? I'd leave it out, because
the header already has Sign out.
## Slices
1. After this merges, you can see where you're signed in and when each was last used.
   - src/api/app/modules/auth
   - src/web/src/features/sign_ins
   - src/web/src/features/index.js
2. After this merges, you can sign one of them out.
   - src/api/app/modules/auth
   - src/web/src/features/sign_ins
```

Once the owner approves it, the first slice becomes this issue:

```markdown
# See where you're signed in
### User need
Someone who used a shared computer can't tell if they're still signed in there. After this
merges, you can see where you're signed in and when each was last used.
### Acceptance criteria
- The page lists your current sign-ins, newest first, and marks the one you're using.
- Expired sign-ins and other people's never appear.
### Folders
src/api/app/modules/auth
src/web/src/features/sign_ins
src/web/src/features/index.js
### UX review
Navigation
### Context
Part of #12. Signing a device out is the next slice.
```

## 5. Check, file and sync

Keep drafts outside the repository. Run these from the repository root, on the latest
`main`. If you can't run commands, give the owner the draft instead.

```sh
export GITHUB_REPOSITORY=lucusc/wellspent GITHUB_TOKEN="$(gh auth token)"
goals=.github/skills/goals-and-slices/goals.py
python3 $goals check goal goal.md
python3 $goals file goal goal.md
python3 $goals check slice slice.md
python3 $goals file slice slice.md --goal 12 --after 13
python3 $goals sync
```

`file` and `sync` only preview until you add `--apply`. In a preview, `#0` is the new
issue. If filing stops partway, fix what it says and run the same command again.

1. **Show the owner the goal and wait.** If it lists guarded paths, file it, and the owner
   approves it by adding `factory:plan-approved`. Only one approved plan can be open at a
   time. If its folders are all open, file it after they say yes, with their exact words in
   `--yes`.
2. **File one or two slices**, starting with the first. The script refuses a third
   unfinished one. Use `--after` for the slices it waits for, or `--after 0` for none. Add
   `--ask` if it has a question for the owner, who takes `factory:needs-owner` off once
   it's answered.
3. **Run `sync`** after a slice merges, a question is answered or a goal changes. Use
   `--remove-only` to only take `factory:ready` off.
4. **Start guarded slices yourself**, once the slices they wait for are finished. The
   script labels them `factory:guarded`, and the picker leaves them alone. The pull request
   says `Plan: #12` and `Closes #13`.

Never edit, rename or close an approved goal, because that cancels the approval. Put
changes in a comment and ask. The owner closes the goal after its last slice.

**`factory:ready` is off for now.** The script won't add it until `factory/README.md` allows
this skill to. Don't add it any other way. Never add `factory:plan-approved`.
