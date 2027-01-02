import { test, expect } from './fixtures.js'

async function tabTo(page, locator) {
  for (let count = 0; count < 100; count += 1) {
    if (await locator.count() && await locator.first().evaluate((element) => element === document.activeElement)) return
    await page.keyboard.press('Tab')
  }
  throw new Error(`Could not reach ${locator} by keyboard`)
}

async function activate(page, locator) {
  await tabTo(page, locator)
  await page.keyboard.press('Enter')
}

async function navigate(page, label) {
  await activate(page, page.getByRole('navigation', { name: 'Main' }).getByText(label, { exact: true }))
}

test('@release @accessibility profile journey uses the keyboard', async ({ member }) => {
  await navigate(member, 'Household profile')
  await activate(member, member.locator('[data-profile-actions] button').first())
  const name = member.locator('#first-adult-name')
  await tabTo(member, name)
  await member.keyboard.press('ControlOrMeta+A')
  await member.keyboard.type('Keyboard Example')
  await activate(member, member.locator('form').filter({ has: name }).locator('button[type="submit"]'))
  await expect(member.getByText('Keyboard Example', { exact: true }).first()).toBeVisible()

})
