import AxeBuilder from '@axe-core/playwright'
import { SIZES } from '../../../.github/skills/designs-and-stories/sign-in.mjs'
import { test, expect, navigate } from './fixtures.js'

test('@accessibility loaded screens pass automated WCAG checks', async ({ trial, member, admin }) => {
  test.setTimeout(180_000)
  const guest = await trial.newPage()
  try {
    const screens = [
      [guest, 'Sign in', null, () => guest.getByRole('button', { name: 'Sign in' })],
      [member, 'Household profile', 'Household profile', () => member.getByRole('group', { name: 'Household record actions' })],
      [member, 'Pay', 'Pay', () => member.getByRole('heading', { name: 'Pay entries' })],
      [member, 'Spending', 'Spending', () => member.getByRole('heading', { name: 'Spending entries' })],
      [member, 'Account', 'Account', () => member.locator('#current-password')],
      [admin, 'Administration', 'Administration', () => admin.getByRole('heading', { name: 'User accounts' })],
    ]
    for (const [page, name, label, ready] of screens) {
      if (label) await navigate(page, label)
      await expect(ready()).toBeVisible()
      await expect(page.locator('main')).not.toContainText('Loading…')
      await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; }' })
      for (const [size, viewport] of Object.entries(SIZES)) {
        await page.setViewportSize(viewport)
        for (const colorScheme of ['light', 'dark']) {
          await test.step(`${name}, ${size}, ${colorScheme}`, async () => {
            await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
            const result = await new AxeBuilder({ page })
              .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
              .analyze()
            expect(result.violations).toEqual([])
          })
        }
      }
    }
  } finally {
    await guest.context().close()
  }
})

test.fixme('@accessibility mobile account actions stay visible on keyboard focus (#171)', async ({ member, admin }) => {
  await admin.setViewportSize({ width: 390, height: 844 })
  await navigate(admin, 'Administration')
  const row = admin.getByRole('row').filter({ hasText: 'try-e2e' })
  const edit = row.getByRole('button', { name: 'Edit matching email' })
  const reset = row.getByRole('button', { name: 'Reset password' })
  await edit.focus()
  await admin.keyboard.press('Tab')
  await expect(reset).toBeFocused()
  const visible = await reset.evaluate((button) => {
    const container = button.closest('[data-slot="table-container"]').getBoundingClientRect()
    const bounds = button.getBoundingClientRect()
    return bounds.left >= container.left && bounds.right <= container.right
  })
  expect(visible).toBe(true)
})
