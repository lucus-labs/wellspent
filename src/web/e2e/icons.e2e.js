import { test, expect, navigate } from './fixtures.js'

// Icon-only controls may only carry these universal names.
const UNIVERSAL_ICON_NAMES = ['Close', 'Menu', 'Search']
const GLYPHS = /[\u2190-\u21ff\u2713\u2714\u2715\u2716\u2717\u2718]|\p{Extended_Pictographic}/u

// Reads the accessible name from the browser's accessibility tree.
async function accessibleName(control) {
  const snapshot = await control.ariaSnapshot()
  return snapshot.match(/^- [a-z]+ "((?:[^"\\]|\\.)*)"/)?.[1] ?? ''
}

async function checkIcons(page, screen, colorScheme) {
  const where = `${screen} in ${colorScheme}`

  const unnamedSvgs = await page.evaluate(() => [...document.querySelectorAll('svg')]
    .filter((svg) => svg.getAttribute('aria-hidden') !== 'true' && !svg.getAttribute('aria-label') && !svg.getAttribute('aria-labelledby') && !svg.querySelector('title'))
    .map((svg) => svg.getAttribute('class') ?? 'svg'))
  expect(unnamedSvgs, `svg elements that are neither hidden nor named: ${where}`).toEqual([])

  const controls = page.locator('button, a[href], [role="button"], [role="link"]')
  const iconOnly = []
  for (const control of await controls.all()) {
    const name = await accessibleName(control)
    expect(name, `a control without an accessible name: ${where}: ${await control.evaluate((e) => e.outerHTML.slice(0, 160))}`).not.toBe('')
    const hasSvg = (await control.locator('svg').count()) > 0
    const visibleText = (await control.evaluate((element) => {
      const clone = element.cloneNode(true)
      clone.querySelectorAll('svg, [aria-hidden="true"], .sr-only').forEach((node) => node.remove())
      return clone.textContent
    })).trim()
    if (hasSvg && !visibleText) iconOnly.push(name)
  }
  expect(iconOnly.filter((name) => !UNIVERSAL_ICON_NAMES.includes(name)), `icon-only controls not on the allow list: ${where}`).toEqual([])

  const text = await page.locator('body').innerText()
  expect(text.match(GLYPHS)?.[0] ?? null, `an emoji, arrow or tick character in visible text: ${where}`).toBeNull()
}

test('@release every screen follows the icon rules in light and dark', async ({ trial, member, admin }) => {
  test.setTimeout(120_000)
  const guest = await trial.newPage()
  try {
    const screens = [
      [guest, 'Sign in', null, () => guest.getByRole('button', { name: 'Sign in' })],
      [member, 'Household profile', 'Household profile', () => member.getByRole('group', { name: 'Household record actions' })],
      [member, 'Account', 'Account', () => member.locator('#current-password')],
      [admin, 'Administration', 'Administration', () => admin.getByRole('heading', { name: 'User accounts' })],
    ]
    for (const [page, screen, label, ready] of screens) {
      if (label) await navigate(page, label)
      await expect(ready()).toBeVisible()
      await expect(page.locator('main')).not.toContainText('Loading…')
      for (const colorScheme of ['light', 'dark']) {
        await page.emulateMedia({ colorScheme })
        await test.step(`${screen} in ${colorScheme}`, () => checkIcons(page, screen, colorScheme))
      }
    }
  } finally {
    await guest.context().close()
  }
})
