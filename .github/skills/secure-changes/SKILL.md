---
name: secure-changes
description: Wellspent's security rules, and how to test them. Read it before designing, writing or reviewing a change to sign-in, existing saved data, input or database handling, dependencies, workflows, or a script that runs commands or deletes things.
---

# Secure changes

These rules come from mistakes our own security reviews found more than once. The design
uses them to name risks, the implementer to prevent them, and the security reviewer to
check for them.

Read **Every change** and the parts for what you're changing. Skip the rest.

If you need more on FastAPI or Vue, read only that file in
[`security-best-practices`](../../../.agents/skills/security-best-practices/references/).
This skill and AGENTS.md win if they disagree with it.

## Every change

- **List what's allowed, and refuse everything else.** Match the whole value, not part of
  it. Don't list the bad forms, because there's always another one.
  *Test:* something extra before, after and inside a good value.
- **Stop when an answer is missing, partial, repeated or the wrong type.** Don't treat it
  as empty or as a pass. *Test:* each of those.
- **Use the same thing you checked.** Read a value once, in one way. If it can change
  between the check and the use, stop that. In the database, lock the row or use a
  constraint, because a transaction alone doesn't. For anything else, check again just
  before. *Test:* change it in between.
- **Check a protection instead of assuming it.** A private address, a hidden button or a type
  hint doesn't stop anyone. *Test:* skip the screen and call the code directly.
- **Treat one mistake as a kind of mistake.** Search the whole change for others like it
  before you fix the first.
- **Say only what's true.** Find the code or test behind each safety claim in the docs and
  the pull request description.

## Sign-in and access

- **Keep new routes private.** An HTTP route needs a session unless `PUBLIC_ROUTES` in
  `src/api/app/modules/auth/access.py` lists it. Don't add to that list unless the design
  says so. Don't add a WebSocket, because that check covers only HTTP. *Test:* signed out,
  expired session, disabled account, sign-in turned off.
- **Refuse changes sent from another site.** The same file checks this on every private route
  that isn't a read, so don't save anything from a new `GET`. A public route has to check it
  itself, as sign-in does with `check_preauth`. *Test:* a missing token, a wrong
  token, and a right token from another site. Check that nothing was saved.
- **Take the account and household from the session,** never from the address or the request.
  *Test:* two households, each trying to reach the other's data.
- **Confirm access in the transaction that grants it,** and lock the row that proves it, as
  `confirm_password` does with `FOR SHARE`. *Test:* change the password or disable the
  account halfway through.
- **Ignore late answers in the web app.** One that arrives after the session changed must not
  sign out the next person, or show them anything. Clear the last person's information when
  a session ends. *Test:* answer an old request after someone else signs in.

## Changes to saved data

Development uses made-up data only, so saving personal data isn't a reason for extra
review, a split or a wait. But production will hold real people's data, so write code as if
the data is real: keep it out of logs, error messages, web addresses and the browser's
storage, and return only the fields the screen uses. Test these only where a criterion asks
for it, not as default QA steps. *Tests:* make a save fail, then search the error and the
logs for the value; check the exact fields returned.

- **Use `run_query`** from the database module. It hides the values when PostgreSQL refuses
  one. Each call is its own transaction, so do a check and the save that depends on it in
  one statement. If something else can change what you checked, that statement also needs a
  lock or a constraint.
- **Let the database settle ties.** Use a constraint, not a check followed by a save.
  *Test:* two saves at the same time.
- **Keep existing data.** A change to a saved column or table must not lose or reinterpret
  what is there. *Test:* migrate rows that already exist.
- **Add the feature to the lists that protect others like it.** If a list is in `factory/`,
  say so in your report, because it needs its own pull request.

## Input and database

- **Check type, length and range on the server,** even if the screen does too.
- **Send values to SQL as parameters.** Never build a statement from them.
- **Encode a value for where it goes:** a web address, command, file path, Markdown or HTML.
  File names, titles, branch names and numbers from outside count too. In Vue, don't use
  `v-html`. *Test:* quotes, spaces, `../`, a line break and a leading `-`.
- **Keep patterns fast.** Limit the length before matching, and avoid a repeat inside a
  repeat. *Test:* a very long line that almost matches.

## Dependencies

- **Check the exact name, who publishes it, and whether it runs a script when installed.**
- **Change the list and its lock file together,** with the documented command. Keep the
  hashes.
- **Check whether it ships or is only for development,** and say so.

## Workflows

- **Give each job the least permission it needs.** Say why for anything more than reading.
- **Never run a pull request's code where there's a secret or a token that can write.**
- **Pass outside text through `env`,** never straight into a `run` step.
- **Tie a result to the exact commit it's about.** *Test:* a newer commit, and a result from
  somewhere else.

## Scripts that run commands or delete things

- **Pass arguments as a list,** not as one line for a shell.
- **Delete or replace only what the script can prove it made,** such as by a marker it left.
  A matching name isn't proof. *Test:* make a look-alike and check that it's still there.
- **Resolve links and `..` before you compare paths.** *Test:* a link that points outside.
- **Stop at the first failure,** and leave what's already there unharmed. *Test:* fail partway,
  then run it again.
- **Never print a secret,** or the whole environment, which can hold some. Don't leave one
  where other accounts can read it. *Test:* set a made-up secret and search the output for it.

## Check your own change

Do this before you open the draft:

1. Read the whole diff beside each part above that applies.
2. For each rule, find the line that follows it, and the test if the rule names one.
3. Run those tests. Undo each new protection once, to see its test fail.
4. In your report, name the parts you used, and anything you couldn't check.

## After a security review finds something

If it's already on `main`, stop and tell only whoever started you. Don't push a test or a fix
for it until the owner says how, and don't describe it anywhere public. Otherwise:

1. Write a test that fails because of it.
2. Look for the same mistake in the rest of the change, and fix every one.
3. Say in your report whether a rule here covers it.

If none does, and it could happen again, the Project asks for one in a later factory change,
once the fix has merged. It isn't added in the same pull request. This repository is public,
so a rule says what to do, never where a weakness is.
