import { randomUUID } from 'node:crypto'
import { FIRST_PASSWORD, PASSWORD } from '../../../.github/skills/designs-and-stories/sign-in.mjs'
import { test, expect, navigate, openEditor } from './fixtures.js'

test('@release profile validation, recovery and removal', async ({ member }) => {
  await navigate(member, 'Household profile')
  await member.locator('[data-profile-actions] button').first().click()
  const form = member.locator('form').filter({ has: member.locator('#first-adult-name') })
  await form.locator('#first-adult-name').fill('Alex Example')
  await form.locator('#first-adult-day').fill('4')
  await form.locator('#first-adult-month').selectOption('')
  await form.locator('#first-adult-year').fill('')
  await form.locator('button[type="submit"]').click()
  await expect(form.locator('[aria-invalid="true"]').first()).toBeVisible()

  await form.locator('#first-adult-month').selectOption('06')
  await form.locator('#first-adult-year').fill('1985')
  const fail = (route) => route.request().method() === 'PUT'
    ? route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })
    : route.continue()
  await member.route('**/api/household-profile', fail)
  await form.locator('button[type="submit"]').click()
  await expect(form.getByRole('alert')).toBeVisible()
  await expect(form.locator('#first-adult-name')).toHaveValue('Alex Example')
  await expect(form.locator('#first-adult-day')).toHaveValue('4')
  await expect(form.locator('#first-adult-month')).toHaveValue('06')
  await expect(form.locator('#first-adult-year')).toHaveValue('1985')
  await member.unroute('**/api/household-profile', fail)
  await form.locator('button[type="submit"]').click()
  await expect(member.getByText('Alex Example', { exact: true }).first()).toBeVisible()
  await member.reload()
  await navigate(member, 'Household profile')
  await expect(member.getByText('Alex Example', { exact: true }).first()).toBeVisible()

  await member.getByRole('button', { name: 'Add another adult' }).click()
  const second = member.locator('form').filter({ has: member.locator('#second-adult-name') })
  await second.locator('#second-adult-name').fill('Taylor Example')
  await second.locator('button[type="submit"]').click()
  await expect(member.getByText('Taylor Example', { exact: true }).first()).toBeVisible()
  await member.getByRole('button', { name: /Remove the other adult, Taylor Example/ }).click()
  await member.getByRole('button', { name: /Cancel, keep the other adult, Taylor Example/ }).click()
  await expect(member.getByText('Taylor Example', { exact: true }).first()).toBeVisible()
  await member.getByRole('button', { name: /Remove the other adult, Taylor Example/ }).click()
  await member.getByRole('button', { name: /Yes, remove the other adult, Taylor Example/ }).click()
  await member.reload()
  await navigate(member, 'Household profile')
  await expect(member.getByRole('button', { name: 'Add another adult' })).toBeVisible()
})

test('@release pay validation, recovery and deletion', async ({ member }) => {
  await navigate(member, 'Pay')
  const card = member.locator('#pay-owner')
  await openEditor(card, /Enter .*pay/, /^Change /)
  await card.getByRole('radio', { name: /salary option/ }).check()
  const salary = card.locator('#pay-owner-salary')
  await salary.fill('-1')
  await card.locator('button[type="submit"]').click()
  await expect(card.locator('[aria-invalid="true"]').first()).toBeVisible()
  await salary.fill('72000')
  await card.locator('#pay-owner-schedule').selectOption('monthly')
  await card.locator('#pay-owner-month-day-0').fill('15')
  const fail = (route) => route.request().method() === 'PUT'
    ? route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })
    : route.continue()
  await member.route('**/api/pay/**/owner', fail)
  await card.locator('button[type="submit"]').click()
  await expect(card.getByRole('alert')).toBeVisible()
  await expect(salary).toHaveValue('72000')
  await expect(card.locator('#pay-owner-schedule')).toHaveValue('monthly')
  await expect(card.locator('#pay-owner-month-day-0')).toHaveValue('15')
  await member.unroute('**/api/pay/**/owner', fail)
  await card.locator('button[type="submit"]').click()
  await expect(card.getByText('$72,000.00', { exact: true }).first()).toBeVisible()
  await member.reload()
  await navigate(member, 'Pay')
  await expect(card.getByText('$72,000.00', { exact: true }).first()).toBeVisible()
  await card.getByRole('button', { name: /^Delete / }).click()
  await card.getByRole('button', { name: /^Cancel, keep / }).click()
  await expect(card.getByText('$72,000.00', { exact: true }).first()).toBeVisible()
  await card.getByRole('button', { name: /^Delete / }).click()
  await card.getByRole('button', { name: /^Yes, delete / }).click()
  await member.reload()
  await navigate(member, 'Pay')
  await expect(card.getByText('Not entered', { exact: true })).toBeVisible()
})

test('@release spending validation, recovery and deletion', async ({ member }) => {
  await navigate(member, 'Spending')
  const card = member.getByRole('group', { name: 'Housing', exact: true })
  await openEditor(card, /^Enter Housing/, /^Change Housing/)
  const amount = card.locator('input[inputmode="decimal"]')
  await amount.fill('-5')
  await card.locator('button[type="submit"]').click()
  await expect(card.locator('[aria-invalid="true"]')).toBeVisible()
  await amount.fill('123.45')
  const description = card.locator('input[id$="-description"]')
  await description.fill('Synthetic housing')
  const fail = (route) => route.request().method() === 'PUT'
    ? route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })
    : route.continue()
  await member.route('**/api/spending/**/totals/**', fail)
  await card.locator('button[type="submit"]').click()
  await expect(card.getByRole('alert')).toBeVisible()
  await expect(amount).toHaveValue('123.45')
  await expect(description).toHaveValue('Synthetic housing')
  await member.unroute('**/api/spending/**/totals/**', fail)
  await card.locator('button[type="submit"]').click()
  await expect(card.getByText('$123.45', { exact: true })).toBeVisible()
  await member.reload()
  await navigate(member, 'Spending')
  await expect(card.getByText('$123.45', { exact: true })).toBeVisible()
  await card.getByRole('button', { name: /^Delete Housing/ }).click()
  await card.getByRole('button', { name: /^Cancel deleting Housing/ }).click()
  await expect(card.getByText('$123.45', { exact: true })).toBeVisible()
  await card.getByRole('button', { name: /^Delete Housing/ }).click()
  await card.getByRole('button', { name: /^Confirm delete Housing/ }).click()
  await member.reload()
  await navigate(member, 'Spending')
  await expect(card.getByText('Nothing entered', { exact: true })).toBeVisible()
})

test('@release spending result for a completed month', async ({ member }) => {
  await navigate(member, 'Spending')
  const yearPicker = member.locator('#spending-year')
  const monthPicker = member.locator('#spending-month')
  await expect(yearPicker).toBeVisible()
  const currentYear = Number(await yearPicker.inputValue())
  const currentMonth = Number(await monthPicker.inputValue())
  const spendingYears = await yearPicker.locator('option').evaluateAll((options) => options.map((option) => Number(option.value)))

  await navigate(member, 'Pay')
  const payYear = member.locator('#pay-year')
  await expect(payYear).toBeVisible()
  const payYears = await payYear.locator('option').evaluateAll((options) => options.map((option) => Number(option.value)))
  const eligible = payYears.filter((year) => spendingYears.includes(year) && (year < currentYear || (year === currentYear && currentMonth > 1)))
  test.skip(eligible.length === 0, 'No completed month is offered by both Pay and Spending.')
  const year = Math.max(...eligible)
  const month = String(year === currentYear ? currentMonth - 1 : 12).padStart(2, '0')
  if (await payYear.inputValue() !== String(year)) {
    await Promise.all([
      member.waitForResponse((response) => response.url().endsWith(`/api/pay/${year}`)),
      payYear.selectOption(String(year)),
    ])
  }
  for (const selector of ['#pay-owner', '#pay-other_adult']) {
    const pay = member.locator(selector)
    if (await pay.count() === 0) continue
    await openEditor(pay, /Enter .*pay/, /^Change /)
    await pay.getByRole('radio', { name: /No salary this year option/ }).check()
    await pay.locator('button[type="submit"]').click()
    await expect(pay.getByText('No salary this year', { exact: true }).first()).toBeVisible()
  }

  await navigate(member, 'Spending')
  await expect(yearPicker).toBeVisible()
  if (await yearPicker.inputValue() !== String(year)) {
    await Promise.all([
      member.waitForResponse((response) => response.url().includes(`/api/spending/${year}-`)),
      yearPicker.selectOption(String(year)),
    ])
  }
  if (await monthPicker.inputValue() !== month) {
    await Promise.all([
      member.waitForResponse((response) => response.url().endsWith(`/api/spending/${year}-${month}`)),
      monthPicker.selectOption(month),
    ])
  }
  const result = member.locator('[data-left]')
  const housing = member.getByRole('group', { name: 'Housing', exact: true })
  if (await housing.getByRole('button', { name: /^Delete Housing/ }).count()) {
    await housing.getByRole('button', { name: /^Delete Housing/ }).click()
    await housing.getByRole('button', { name: /^Confirm delete Housing/ }).click()
    await expect(housing.getByText('Nothing entered', { exact: true })).toBeVisible()
  }
  await expect(result).toContainText('A category has nothing entered.')
  for (const name of ['Housing', 'Food', 'Transportation', 'Household costs', 'Clothing', 'Health', 'Personal care', 'Recreation', 'Other']) {
    const card = member.getByRole('group', { name, exact: true })
    await openEditor(card, new RegExp(`^Enter ${name}`), new RegExp(`^Change ${name}`))
    await card.locator('input[inputmode="decimal"]').fill(name === 'Housing' ? '123.45' : '0')
    await card.locator('button[type="submit"]').click()
    await expect(card.getByText(name === 'Housing' ? '$123.45' : '$0.00', { exact: true })).toBeVisible()
  }
  await expect(result).toHaveText('You spent $123.45 more than your pay before anything comes off')
})

test('@release spending unavailable states and retry', async ({ member }) => {
  await navigate(member, 'Spending')
  const result = member.locator('[data-left]')
  await expect(result).toBeVisible()
  const originalResult = await result.textContent()
  await navigate(member, 'Pay')
  const payFailure = async (route) => {
    const response = await route.fetch()
    const page = await response.json()
    await route.fulfill({ response, json: { ...page, pay_error: true, arrived_total: null, adults: null, left: null } })
  }
  await member.route('**/api/spending/open', payFailure)
  await navigate(member, 'Spending')
  await expect(result).toHaveText("Pay and spending can't be loaded.")
  await expect(member.getByText("Pay can't be loaded.", { exact: true })).toBeVisible()
  await member.unroute('**/api/spending/open', payFailure)

  await navigate(member, 'Pay')
  const spendingFailure = (route) => route.fulfill({ status: 503, contentType: 'application/json', body: '{}' })
  await member.route('**/api/spending/open', spendingFailure)
  await navigate(member, 'Spending')
  await expect(result).toHaveText("Pay and spending can't be loaded.")
  await expect(member.getByText("We couldn't load spending.", { exact: true })).toBeVisible()
  await member.unroute('**/api/spending/open', spendingFailure)
  await member.getByRole('button', { name: 'Try again' }).click()
  await expect(result).toHaveText(originalResult)
})

test('@release administrator reset and first sign-in', async ({ trial, admin }) => {
  const person = `e2e-${randomUUID().slice(0, 8)}`
  await navigate(admin, 'Administration')
  await admin.locator('#create-username').fill(`try-${person}`)
  await admin.locator('#create-password').fill(FIRST_PASSWORD)
  await admin.getByRole('button', { name: 'Create account' }).click()
  const row = admin.getByRole('row').filter({ hasText: `try-${person}` })
  await expect(row).toBeVisible()
  await admin.reload()
  await navigate(admin, 'Administration')
  await expect(row).toBeVisible()
  await row.getByRole('button', { name: 'Reset password' }).click()
  await admin.locator('#reset-password').fill(FIRST_PASSWORD)
  await admin.getByRole('button', { name: 'Set password', exact: true }).click()
  await expect(admin.getByText('Set a temporary password', { exact: true })).toBeHidden()

  const member = await trial.newPage()
  try {
    await trial.fillSignIn(member, person, { first: true })
    await expect(member.getByText('Choose a new password to continue.')).toBeVisible()
    await member.locator('#current-password').fill(FIRST_PASSWORD)
    await member.locator('#new-password').fill(PASSWORD)
    await member.locator('#confirm-password').fill(PASSWORD)
    await member.getByRole('button', { name: 'Update password' }).click()
    await expect(member.getByRole('button', { name: 'Sign in' })).toBeVisible()
    await trial.fillSignIn(member, person)
    await expect(member.getByRole('navigation', { name: 'Main' })).toBeVisible()
    await navigate(member, 'Account')
    await member.locator('#current-password').fill(PASSWORD)
    await member.locator('#new-password').fill('another made-up passphrase for review')
    await member.locator('#confirm-password').fill('a different made-up passphrase')
    await member.getByRole('button', { name: 'Update password' }).click()
    await expect(member.locator('main')).toContainText(/match|same/i)
    await expect(member.locator('#current-password')).toHaveValue(PASSWORD)
  } finally {
    await member.context().close()
  }
})
