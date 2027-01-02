---
name: approvals-and-waiting
description: How to check that a feature's approval still stands before acting on it, and how to read the list of approved work that's waiting. Use before designing or filing stories, and on the Project's scheduled check.
---

# Approvals and waiting

Only the owner approves, and only a feature. A plan or design needs no approval. Formats and
commands are in [designs-and-stories](../designs-and-stories/SKILL.md).

## Check an approval

Do this before you act on one. A label alone isn't enough, because a later edit cancels it.
Preview `sync`, and act on the approval only if it says `#12: approval stands`, with your
feature's number. If the preview stops with an error or says the factory is paused, wait.

If it says the approval doesn't stand, it gives the reason. GitHub can be briefly out of
date, so wait a minute and preview again. If the reason is still there:

- **The feature is closed:** approving can't help. If the owner decided against it, close
  its design too. If not, ask them what they want.
- **Never approved:** ask the owner to approve it.
- **Edited, renamed or reopened since, or labelled by someone else:** ask the owner to take
  the approval label off, then add it back.
- **Text the gate can't read:** [change it](../designs-and-stories/SKILL.md#change-a-feature-design-or-story)
  first.
- **The design isn't linked to its feature:** run `file design` again with the same draft
  and `--apply`, then `sync --apply`.

If the preview doesn't list your issue, approving it can't help. It's closed, someone else
filed it, or its title doesn't start with `[Feature]`. If someone else filed it, ask the
owner to file their own.

`file story` also checks the approval, and refuses a story if it doesn't stand.

## List approved work that's waiting

`waiting` prints one or more of these. [The flow guide](../../guide/flow.md#start-approved-work) says
who acts on it.

| It prints | What it means |
| --- | --- |
| `Nothing is waiting.` | It found nothing to start or look at. |
| `The factory is paused, so start nothing.` | It checked nothing else. |
| `Stopped: #12: …` | The owner stopped it, or something above it. Start nothing under it. |
| `Start: #12, plan it in one comment on the feature, then file its stories.` | The approval stands, and the feature has no stories or design yet. |
| `Start: #12, start #13, its first story.` | The feature's stories are filed and its first hasn't started. |
| `Start: #12, file its stories from the plan comment, then start the first.` | The feature has its plan comment but no stories yet. File them from the plan. |
| `Start: #13, file story 1 and story 2, then start story 1.` | The next stories the script will file. It can also list only one of these steps. |
| `Look: #13.` and a reason | Don't start anything new for it. |

There can be several lines. If the command fails, it prints only an error, so you don't know
what's waiting. Try again at the next check, and tell the owner if that fails too.

What to do about a `Look:` line depends on its reason:

- **The approval doesn't stand:** see above.
- **Every story is finished (or its older design is):** finish the feature, step 9 in the
  [flow guide](../../guide/flow.md). Never plan it again.
- **A design or story was closed without being finished:** ask the owner whether they want
  another. If not, close what's left.
- **Stories don't match the design, or the design doesn't match its feature:** [change
  whichever is wrong](../designs-and-stories/SKILL.md#change-a-feature-design-or-story).
- **There's more than one open design:** ask the owner which one to keep.
- **A story names the design but isn't linked to it:** filing stopped partway. Run `file story`
  again with that story's text and `--apply`. It adds whatever is missing, including the lock.
- **The first story is assigned but has no pull request:** this is normal while someone
  builds it. If a session in the app is working on it, do nothing. If one stopped, continue
  it. If there's none, start it again.
- **The first story can't start:** fix the reason it gives. For a missing lock or link, run
  `file story` again in the same way.

## Check that an item isn't stopped

Run `python3 $issues stopped <number>` (the story or issue you're working on, and its pull request if it has one) before
each step. It prints `#<number> is not stopped.`, or fails with `Stopped: …`. Then stop work
and post a [stop report](../../guide/stop-report.md). Don't try to get around a stop. Then follow the [wake after a
resume](../../guide/flow.md#pull-the-cord) steps to notice the owner's `/factory-resume`.
