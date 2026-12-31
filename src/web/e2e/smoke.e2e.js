import { test, expect, navigate } from './fixtures.js'

test('@smoke sign-in, health and main navigation', async ({ member }) => {
  const errors = []
  member.on('pageerror', (error) => errors.push(error.message))
  const health = await member.request.get('/api/health')
  expect(health.status()).toBe(200)
  for (const [label, heading] of [
    ['Household profile', 'Household details'],
    ['Pay', 'Pay entries'],
    ['Spending', 'Spending entries'],
  ]) {
    await navigate(member, label)
    await expect(member.getByRole('heading', { name: heading })).toBeVisible()
  }
  await navigate(member, 'Account')
  await expect(member.locator('#current-password')).toBeVisible()
  expect(errors).toEqual([])
})
