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

test('@release @accessibility profile, pay and spending journeys use the keyboard', async ({ member }) => {
  await navigate(member, 'Household profile')
  await activate(member, member.locator('[data-profile-actions] button').first())
  const name = member.locator('#first-adult-name')
  await tabTo(member, name)
  await member.keyboard.press('ControlOrMeta+A')
  await member.keyboard.type('Keyboard Example')
  await activate(member, member.locator('form').filter({ has: name }).locator('button[type="submit"]'))
  await expect(member.getByText('Keyboard Example', { exact: true }).first()).toBeVisible()

  await navigate(member, 'Pay')
  const pay = member.locator('#pay-owner')
  await activate(member, pay.getByRole('button', { name: /^(Enter .*pay|Change )/ }))
  const noSalary = pay.getByRole('radio', { name: /No salary this year option/ })
  if (!await noSalary.isChecked()) {
    await tabTo(member, pay.getByRole('radio', { name: /salary option/ }))
    await member.keyboard.press('ArrowDown')
  }
  await expect(noSalary).toBeChecked()
  await activate(member, pay.locator('button[type="submit"]'))
  await expect(pay.getByText('No salary this year', { exact: true }).first()).toBeVisible()

  await navigate(member, 'Spending')
  const housing = member.getByRole('group', { name: 'Housing', exact: true })
  await activate(member, housing.getByRole('button', { name: /^(Enter|Change) Housing/ }))
  const amount = housing.locator('input[inputmode="decimal"]')
  await tabTo(member, amount)
  await member.keyboard.press('ControlOrMeta+A')
  await member.keyboard.type('123.45')
  await activate(member, housing.locator('button[type="submit"]'))
  await expect(housing.getByText('$123.45', { exact: true })).toBeVisible()
  await activate(member, housing.getByRole('button', { name: /^Delete Housing/ }))
  await activate(member, housing.getByRole('button', { name: /^Cancel deleting Housing/ }))
  await expect(housing.getByText('$123.45', { exact: true })).toBeVisible()
})
