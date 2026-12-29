// Signs made-up people in to a trial that trial.mjs started. Section 6 of SKILL.md says how.
//
// It takes the trial's name, never an address or a password, so it can't be pointed at an
// installed copy or given a real person's password.
import { existsSync, realpathSync } from 'node:fs'
import { createRequire } from 'node:module'
import { delimiter, join } from 'node:path'
import { apiContainer, docker, trialAddress } from './trial.mjs'

export const SIZES = {
  desktop: { width: 1280, height: 800 },
  phone: { width: 390, height: 844 },
  'small-phone': { width: 360, height: 640 },
}

// Everyone in a trial shares these. They're made up, and only a trial ever has them.
export const FIRST_PASSWORD = 'made-up first words for a trial'
export const PASSWORD = 'made-up words that only a trial uses'
const ADMIN = 'try-admin'

function loadPlaywright() {
  const folders = (process.env.PATH ?? '').split(delimiter)
  const command = folders.map((folder) => join(folder, 'playwright')).find(existsSync)
  if (!command) {
    throw new Error('Run this with npx, as section 6 of SKILL.md shows, so it can find Playwright.')
  }
  return createRequire(realpathSync(command))('playwright')
}

function createAdmin(name) {
  const command = ['python', '-m', 'app.modules.auth.bootstrap', 'local']
  const input = `${ADMIN}\n${PASSWORD}\n${PASSWORD}\n`
  const container = apiContainer(name)
  try {
    docker(['exec', '-i', container, ...command], { input })
  } catch (error) {
    if (!String(error.stderr).includes('already been completed')) throw error
  }
}

export async function openTrial(name, browserName = 'chromium') {
  const address = trialAddress(name)
  const playwright = loadPlaywright()
  createAdmin(name)
  const browser = await playwright[browserName].launch()
  let admin

  async function newContext(size) {
    const options = { baseURL: address, ignoreHTTPSErrors: true, viewport: size }
    const context = await browser.newContext(options)
    await context.route(
      (url) => url.origin !== address,
      (route) => route.abort(),
    )
    return context
  }

  async function get(context, path) {
    return (await context.request.get(path)).json()
  }

  async function send(context, path, data, token) {
    const headers = { Origin: address, 'X-CSRF-Token': token }
    const response = await context.request.post(path, { data, headers, maxRedirects: 0 })
    if (response.status() === 429) {
      throw new Error('Too many sign-ins. Wait 15 minutes, or start a new trial.')
    }
    if (!response.ok()) throw new Error(`${path} answered ${response.status()}.`)
  }

  // Signs in without the screens, and returns what the next request needs.
  async function sendSignIn(username, password) {
    const context = await newContext()
    const { csrf_token: token } = await get(context, '/api/auth/csrf')
    await send(context, '/api/auth/login', { username, password }, token)
    const session = await get(context, '/api/auth/session')
    return { context, token: session.csrf_token }
  }

  // Creates someone who hasn't signed in yet, and says whether they're new.
  async function addPerson(person) {
    const username = `try-${person}`
    // The app lets an administrator add people only soon after signing in.
    if (!admin || Date.now() - admin.at > 4 * 60_000) {
      admin = { ...(await sendSignIn(ADMIN, PASSWORD)), at: Date.now() }
    }
    const people = await get(admin.context, '/api/admin/users')
    if (people.some((found) => found.username === username)) return false
    const details = { username, password: FIRST_PASSWORD }
    await send(admin.context, '/api/admin/users', details, admin.token)
    return true
  }

  async function newPage(size = SIZES.desktop) {
    const page = await (await newContext(size)).newPage()
    await page.goto('/')
    return page
  }

  async function fillSignIn(page, person, { first = false } = {}) {
    const password = first ? FIRST_PASSWORD : PASSWORD
    await page.getByLabel('Username', { exact: true }).fill(`try-${person}`)
    await page.getByLabel('Password', { exact: true }).fill(password)
    await page.getByLabel('Password', { exact: true }).press('Enter')
  }

  // Signs in through the form in a new window, creating the person the first time.
  async function signIn(person, size) {
    if (`try-${person}` !== ADMIN && (await addPerson(person))) {
      const { context, token } = await sendSignIn(`try-${person}`, FIRST_PASSWORD)
      const change = { current_password: FIRST_PASSWORD, new_password: PASSWORD }
      await send(context, '/api/auth/password', change, token)
      await context.close()
    }
    const page = await newPage(size)
    await fillSignIn(page, person)
    try {
      await page.getByRole('navigation', { name: 'Main' }).waitFor()
    } catch {
      throw new Error(
        `try-${person} couldn't sign in. If they haven't chosen a password yet, use another name.`,
      )
    }
    return page
  }

  return { address, addPerson, fillSignIn, newPage, signIn, close: () => browser.close() }
}
