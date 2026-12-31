import { SIZES } from '../../../.github/skills/designs-and-stories/sign-in.mjs'
import { test, expect, navigate, openEditor } from './fixtures.js'

const viewports = { ...SIZES, tablet: { width: 768, height: 1024 } }

async function noPageOverflow(page) {
  const { width, viewport } = await page.evaluate(() => ({
    width: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }))
  expect(width).toBeLessThanOrEqual(viewport)
}

test('@release loaded screens reflow at supported sizes in both themes', async ({ trial, member, admin }) => {
  const guest = await trial.newPage()
  try {
    const screens = [
      [guest, null, () => guest.getByRole('button', { name: 'Sign in' })],
      [member, 'Household profile', () => member.getByRole('group', { name: 'Household record actions' })],
      [member, 'Pay', () => member.getByRole('heading', { name: 'Pay entries' })],
      [member, 'Spending', () => member.getByRole('heading', { name: 'Spending entries' })],
      [member, 'Account', () => member.locator('#current-password')],
      [admin, 'Administration', () => admin.getByRole('heading', { name: 'User accounts' })],
    ]
    for (const [page, label, ready] of screens) {
      if (label) await navigate(page, label)
      await expect(ready()).toBeVisible()
      await expect(page.locator('main')).not.toContainText('Loading…')
      for (const colorScheme of ['light', 'dark']) {
        await page.emulateMedia({ colorScheme })
        for (const viewport of [...Object.values(viewports), { width: 640, height: 400 }]) {
          await page.setViewportSize(viewport)
          await noPageOverflow(page)
        }
      }
    }
  } finally {
    await guest.context().close()
  }
})

test('@release spending validation is focused and visible at each size', async ({ member }) => {
  await navigate(member, 'Spending')
  const card = member.getByRole('group', { name: 'Housing', exact: true })
  for (const colorScheme of ['light', 'dark']) {
    await member.emulateMedia({ colorScheme })
    for (const viewport of Object.values(viewports)) {
      await member.setViewportSize(viewport)
      await openEditor(card, /^Enter Housing/, /^Change Housing/)
      const amount = card.locator('input[inputmode="decimal"]')
      await amount.fill('-5')
      await card.locator('button[type="submit"]').click()
      await expect(amount).toBeFocused()
      await expect.poll(() => card.evaluate((element) => {
        const invalid = element.querySelector('[aria-invalid="true"]')
        const reason = document.getElementById(invalid.getAttribute('aria-describedby'))
        const box = reason.getBoundingClientRect()
        return box.top >= 0 && box.bottom <= innerHeight
      }), { message: `Validation message is off-screen at ${viewport.width}×${viewport.height} in ${colorScheme}` }).toBe(true)
      await expect(amount).toBeInViewport({ ratio: 1 })
      await noPageOverflow(member)
      await card.getByRole('button', { name: /^Cancel editing Housing/ }).click()
    }
  }
})
