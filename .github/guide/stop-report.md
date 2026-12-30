# Stop report

Post this as a comment on the stopped item, within about 10 minutes of the stop. Start it
with the heading below, exactly, because the merge report looks for it. Keep it to about 15
lines, in plain, short sentences.

```md
## Stop report

**What was asked:** the owner's words or the story's outcome, in one or two lines.
**What I understood:** what you were building, in your own words.
**Built so far:** branch, pull request, and what works. Say if nothing is built.
**Why it stopped:** who stopped it and why, or the automatic stop's reason.

**Ways to continue** (the owner picks one, then comments `/factory-resume`):
1. A short option, with what it costs.
2. Another option.
3. Optional: stop here and close it.
```

- Say what you know. If you don't know something, say so.
- After you post it, schedule the [resume check](flow.md#pull-the-cord). Under the report,
  one line says when you resumed.
- A pull request's stop report goes on the pull request. A story's or feature's goes on
  that issue.
