---
name: try-a-story
description: How to try a finished Wellspent story or change in a running copy of the app, in a browser at three screen sizes. Use when QA or the owner checks a finished change.
---

# Try a finished story

Tests don't show whether someone can use it. Try the story's examples in the running app,
then its serious risks. Skip any step below that the change can't affect. For anything
visible, use three sizes: desktop (1280×800), phone (390×844) and small phone (360×640). At
each one, check that messages appear on the screen without scrolling.

The scripts live in [`designs-and-stories`](../designs-and-stories/).

1. From a checkout of the commit you're trying, start a copy of the app with a name of its
   own. It gets made-up secrets, a certificate, and ports and a network range that nothing
   else uses:

   ```sh
   node .github/skills/designs-and-stories/trial.mjs start story-79
   ```

   To see whether an update keeps existing data, first start it from a checkout of
   `origin/main` and add some. Then run the same command from the story's checkout. That
   replaces the containers, so save their logs first.
2. Sign in with [`sign-in.mjs`](../designs-and-stories/sign-in.mjs), which works only with
   a copy started that way. Save your steps in a folder outside the repository:

   ```js
   import { openTrial, SIZES } from '/path/to/checkout/.github/skills/designs-and-stories/sign-in.mjs'

   const trial = await openTrial('story-79')
   try {
     const page = await trial.signIn('sam')
     for (const [name, size] of Object.entries(SIZES)) {
       await page.setViewportSize(size)
       await page.goto('/')
       // Wait for what you came to see, or the picture shows the page still loading.
       await page.getByRole('navigation', { name: 'Main' }).waitFor()
       await page.screenshot({ path: `${name}.png` })
     }
   } finally {
     await trial.close()
   }
   ```

   Then run them from that folder. The first command is needed only once:

   ```sh
   npx -y playwright@1.62.1 install chromium
   npx -y -p playwright@1.62.1 node steps.mjs
   ```

   `signIn` creates each made-up person the first time. `signIn('admin')` is the
   administrator, and everyone else is a member. To try a first sign-in, use a new name with
   `addPerson`, then `newPage` and `fillSignIn(page, name, { first: true })`. The script
   exports `FIRST_PASSWORD` and `PASSWORD` for the form that changes it. The app allows 30
   sign-ins in 15 minutes, and a new person takes up to three, so reuse a page where you can.

   The household profile opens by itself only at a person's first sign-in. After that, open
   it from the menu:
   `page.getByRole('navigation', { name: 'Main' }).getByText('Household profile').click()`.
3. Do what the outcome says. Reload and sign in again to check that it was saved.
4. Try each example, including any bad input or keyboard use it covers. If the change
   involves saved personal data, sign in as a second person, who shouldn't see the first
   one's.

   A trial holds one household, and everyone you create joins it, so they share its data. To
   try a second household, call `signIn('lee')` once, then move Lee into it:

   ```sh
   docker compose -p wellspent-try-story-79 exec -T db psql -U wellspent <<'SQL'
   ALTER TABLE household DROP CONSTRAINT IF EXISTS ck_household_singleton,
     DROP CONSTRAINT IF EXISTS uq_household_singleton;
   WITH added AS (
     INSERT INTO household (id, name) VALUES (gen_random_uuid(), 'Second') RETURNING id
   )
   UPDATE app_user SET household_id = added.id FROM added WHERE username = 'try-lee';
   SQL
   ```

   After that, sign Lee in with `newPage` and `fillSignIn(page, 'lee')`, because `signIn`
   fails.
5. Search the logs for any made-up names and amounts you entered, with
   `docker compose -p wellspent-try-story-79 logs`. They shouldn't be there.
6. Remove the copy and its data, with the same script: `trial.mjs remove story-79`. It takes
   only what `start` made.

Report each example by number with what you did and saw. If you couldn't start the app or
try something, say so. That isn't a pass.
