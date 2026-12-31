import { test as base, expect } from '@playwright/test'
import { openTrial } from '../../../.github/skills/designs-and-stories/sign-in.mjs'

export const test = base.extend({
  trial: [async ({}, use) => {
    const name = process.env.E2E_TRIAL
    if (!name) throw new Error('Set E2E_TRIAL to the name of a running isolated trial.')
    const trial = await openTrial(name)
    try {
      await use(trial)
    } finally {
      await trial.close()
    }
  }, { scope: 'worker' }],
  member: async ({ trial }, use) => {
    const page = await trial.signIn('e2e')
    try {
      await use(page)
    } finally {
      await page.context().close()
    }
  },
  admin: async ({ trial }, use) => {
    const page = await trial.signIn('admin')
    try {
      await use(page)
    } finally {
      await page.context().close()
    }
  },
})

export { expect }

export async function navigate(page, label) {
  await page.getByRole('navigation', { name: 'Main' }).getByText(label, { exact: true }).click()
}

export async function openEditor(container, enter, change) {
  await container.getByRole('button', { name: enter })
    .or(container.getByRole('button', { name: change }))
    .first().click()
}
