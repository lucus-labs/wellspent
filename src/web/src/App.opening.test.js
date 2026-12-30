import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App.vue'

// The profile opens by itself, and people sign in and out. A test for a criterion starts with its number.
const CLAIM = 'POST /api/household-profile/first-open'
const incomplete = { name: null, birth_date: null, age: null, second_adult: null }
const alex = { name: 'Alex Example', birth_date: '1985-06-04', age: 42, second_adult: null }
let answers
let requests
let wrapper

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

function later() {
  let resolve
  const promise = new Promise((done) => { resolve = done })
  return { promise, resolve }
}

beforeEach(() => {
  answers = {
    'GET /api/auth/config': () => json({ local: true, oidc: false }),
    'GET /api/auth/csrf': () => json({ csrf_token: 'login-token' }),
    'GET /api/auth/session': () => json({ detail: 'Not authenticated' }, 401),
    'POST /api/auth/login': () => json({}),
    'POST /api/auth/logout': () => json({}),
    'GET /api/admin/users': () => json([]),
    'GET /api/admin/link-requests': () => json([]),
    'GET /api/household-profile': () => json(incomplete),
    [CLAIM]: () => json({ open: true }),
  }
  requests = []
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    const name = `${options.method} ${new URL(url).pathname}`
    requests.push({ name, ...options })
    return answers[name]()
  }))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function haveSession(username = 'alex', user = {}) {
  answers['GET /api/auth/session'] = () =>
    json({ user: { id: username, username, is_admin: false, ...user }, csrf_token: `${username}-token` })
}

async function open() {
  wrapper = mount(App, { attachTo: document.body })
  await flushPromises()
}

async function signIn(username, user) {
  haveSession(username, user)
  await wrapper.get('#login-username').setValue(username)
  await wrapper.get('#login-password').setValue('a made-up passphrase')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

function claims() {
  return requests.filter(({ name }) => name === CLAIM)
}

function menu() {
  return wrapper.findAll('nav[aria-label="Main"] button')
}

function button(label) {
  return wrapper.findAll('button').find((item) => item.text() === label)
}

async function press(label) {
  await button(label).trigger('click')
  await flushPromises()
}

function expectProfile() {
  expect(wrapper.get('h2').text()).toBe('Household profile')
  expect(menu().length).toBeGreaterThan(1)
}

function expectAccount() {
  expect(wrapper.get('h2').text()).not.toBe('Household profile')
  expect(wrapper.text()).toContain('Change password')
  expect(wrapper.text()).not.toContain('Loading…')
  expect(menu().map((item) => item.text())).toEqual(['Account', 'Household profile', 'Pay', 'Spending'])
}

it.each(
  ['load', 'save', 'delete'].flatMap((operation) => [200, 500, 401].map((status) => [operation, status])),
)('Pay ignores a late %s response (%s) after another person signs in', async (operation, status) => {
  const payPage = (name, pay = null) => ({
    year: 2027,
    years: [2026, 2027],
    has_rules: true,
    adults: [{ role: 'owner', id: null, name, age_note: null, pay, estimate: null }],
  })
  const pending = later()
  haveSession()
  answers[CLAIM] = () => json({ open: false })
  answers['GET /api/pay'] = operation === 'load'
    ? () => pending.promise : () => json(payPage('Alex Example', { no_salary: true }))
  answers['PUT /api/pay/2027/owner'] = answers['DELETE /api/pay/2027/owner'] = () => pending.promise
  await open()
  await press('Pay')
  if (operation === 'save') {
    await press('Change')
    await wrapper.get('input[aria-label*="salary option"]').setValue()
    await wrapper.get('#pay-owner-salary').setValue('73500.08')
    await wrapper.get('#pay-owner-schedule').setValue('monthly')
    await wrapper.get('#pay-owner-month-day-0').setValue('15')
    await wrapper.get('form').trigger('submit')
  } else if (operation === 'delete') {
    await press('Delete')
    await press('Yes, delete')
  }
  expect(requests.at(-1).name).toBe({
    load: 'GET /api/pay',
    save: 'PUT /api/pay/2027/owner',
    delete: 'DELETE /api/pay/2027/owner',
  }[operation])
  await press('Sign out')
  await signIn('jordan')
  answers['GET /api/pay'] = () => json(payPage('Jordan Sample'))
  await press('Pay')

  const calls = requests.length
  const html = wrapper.html()
  pending.resolve(status === 200
    ? json(payPage('Alex Example', operation === 'delete' ? null : { no_salary: true })) : json({}, status))
  await flushPromises()
  expect(wrapper.get('h3').text()).toBe('Jordan Sample')
  expect(wrapper.html()).toBe(html)
  expect(wrapper.html()).not.toMatch(/Alex Example|73500\.08/)
  expect(requests).toHaveLength(calls)
})

it('F31: an expired Pay delete returns to sign-in without retaining the Pay screen', async () => {
  haveSession()
  answers[CLAIM] = () => json({ open: false })
  answers['GET /api/pay'] = () => json({
    year: 2027,
    years: [2026, 2027],
    has_rules: true,
    adults: [{ role: 'owner', id: null, name: 'Alex Example', age_note: null, pay: { no_salary: true }, estimate: null }],
  })
  answers['DELETE /api/pay/2027/owner'] = () => json({}, 401)
  await open()
  await press('Pay')
  await press('Delete')
  await press('Yes, delete')
  expect(requests.at(-1).name).toBe('DELETE /api/pay/2027/owner')
  expect(wrapper.find('#login-username').exists()).toBe(true)
  expect(wrapper.text()).not.toContain('Alex Example')
  expect(menu()).toEqual([])
})

function expectWaiting() {
  expect(wrapper.text()).toContain('Loading…')
  expect(wrapper.text()).not.toContain('Change password')
  expect(menu()).toEqual([])
}

it('F1: the profile opens after signing in with a password', async () => {
  await open()
  expect(claims()).toEqual([])
  await signIn('alex')
  expectProfile()
  expect(wrapper.text()).toContain('Signed in as alex.')
  expect(claims()).toHaveLength(1)
  expect(claims()[0].headers['X-CSRF-Token']).toBe('alex-token')
  expect(claims()[0].body).toBeUndefined()
})

it('second adult N6: a long username can break onto another line', async () => {
  await open()
  await signIn('alexander.montgomery@example.com')
  expect(wrapper.get('h1').text()).toContain('alexander.montgomery@example.com')
  expect(wrapper.get('h1').classes()).toContain('break-words')
  // Beside the menu, the heading's part of the page can't get narrower without this.
  expect(wrapper.get('h1').element.parentElement.classList.contains('min-w-0')).toBe(true)
  const notice = wrapper.findAll('[data-slot="alert-description"]').find((item) => item.text().startsWith('Signed in as'))
  expect(notice.classes()).toEqual(expect.arrayContaining(['min-w-0', 'break-words']))
})

it('F1: the profile opens on a page load with a session, as after an identity provider', async () => {
  haveSession()
  await open()
  expectProfile()
  expect(claims()).toHaveLength(1)
})

it('F1: nothing is claimed while a password must be changed', async () => {
  answers['POST /api/auth/password'] = () => json({})
  await open()
  await signIn('alex', { must_change_password: true })
  expect(wrapper.text()).toContain('Choose a new password to continue.')
  expect(wrapper.text()).not.toContain('Loading…')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('Your password was changed.')
  expect(claims()).toEqual([])

  await signIn('alex')
  expectProfile()
  expect(claims()).toHaveLength(1)
})

it.each([
  ['a member', false, 'Account', 'Change password'],
  ['an administrator', true, 'Administration', 'Create account'],
])('F2: %s can leave the incomplete profile that just opened', async (_, isAdmin, next, shown) => {
  await open()
  await signIn('alex', { is_admin: isAdmin })
  expect(wrapper.text()).toContain('This profile is incomplete.')
  await press(next)
  expect(wrapper.text()).toContain(shown)
  expect(wrapper.text()).not.toContain('This profile is incomplete.')
  expect(requests.some(({ method }) => method === 'PUT')).toBe(false)
})

it.each([
  ['the claim was already made', () => json({ open: false })],
  ['the answer is empty', () => json(null)],
  ['the claim fails', () => json({ detail: 'Internal Server Error' }, 500)],
  ['the claim takes too long', () => new Response('<html>', { status: 504 })],
  ['no answer comes back', () => Promise.reject(new TypeError('Failed to fetch'))],
])('F24: Account opens with no error message when %s', async (_, answer) => {
  answers[CLAIM] = answer
  await open()
  await signIn('alex')
  expectAccount()
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  expect(wrapper.text()).toContain('Signed in as alex.')
  expect(claims()).toHaveLength(1)
})

it('F24: there is no menu until the answer comes', async () => {
  const answer = later()
  answers[CLAIM] = () => answer.promise
  const seen = new Set()
  await open()
  const observer = new MutationObserver(() => {
    if (menu().length) seen.add('menu')
    if (wrapper.text().includes('Change password')) seen.add('Account')
    if (wrapper.text().includes('Loading…')) seen.add('Loading…')
  })
  observer.observe(document.body, { childList: true, subtree: true, characterData: true })
  await signIn('alex')
  expectWaiting()
  expect([...seen]).toEqual(['Loading…'])
  observer.disconnect()

  answer.resolve(json({ open: true }))
  await flushPromises()
  expectProfile()
})

it('F24: a claim that finds an expired session opens the sign-in page', async () => {
  answers[CLAIM] = () => json({ detail: 'Not authenticated' }, 401)
  await open()
  await signIn('alex')
  expect(wrapper.text()).toContain('Your session has expired. Sign in again to continue.')
  expect(wrapper.find('#login-username').exists()).toBe(true)
  expect(menu()).toEqual([])
})

it('F24: a profile that opens but cannot load says so, with Try again', async () => {
  answers['GET /api/household-profile'] = () => json({ detail: 'Internal Server Error' }, 500)
  haveSession()
  await open()
  expectProfile()
  expect(wrapper.text()).toContain("We couldn't load the saved profile.")
  answers['GET /api/household-profile'] = () => json(incomplete)
  await press('Try again')
  expect(wrapper.text()).toContain('This profile is incomplete.')
  expect(claims()).toHaveLength(1)
})

it.each([
  ['opens the profile', () => json({ open: true })],
  ['says the session expired', () => json({ detail: 'Not authenticated' }, 401)],
])('F24: a late answer that %s does nothing after signing out', async (_, lateAnswer) => {
  const [first, second] = [later(), later()]
  answers[CLAIM] = () => first.promise
  await open()
  await signIn('alex')
  await press('Sign out')
  expect(wrapper.text()).toContain('You are signed out.')

  answers[CLAIM] = () => second.promise
  await signIn('sam')
  first.resolve(lateAnswer())
  await flushPromises()
  expectWaiting()
  expect(wrapper.text()).toContain('Signed in as sam.')

  second.resolve(json({ open: false }))
  await flushPromises()
  expectAccount()
  expect(claims().map(({ headers }) => headers['X-CSRF-Token'])).toEqual(['alex-token', 'sam-token'])
})

it('F24: a late answer opens nothing on the sign-in page', async () => {
  const answer = later()
  answers[CLAIM] = () => answer.promise
  await open()
  await signIn('alex')
  await press('Sign out')
  answer.resolve(json({ open: true }))
  await flushPromises()
  expect(wrapper.find('#login-username').exists()).toBe(true)
  expect(wrapper.text()).toContain('You are signed out.')
  answers[CLAIM] = () => json({ open: false })
  await signIn('sam')
  expectAccount()
})

it('F24: a sign-out that fails does not claim again or stop waiting', async () => {
  const answer = later()
  answers[CLAIM] = () => answer.promise
  answers['POST /api/auth/logout'] = () => json({ detail: 'Internal Server Error' }, 500)
  await open()
  await signIn('alex')
  await press('Sign out')
  expect(wrapper.text()).toContain('The service could not complete that request.')
  expectWaiting()
  expect(claims()).toHaveLength(1)

  answer.resolve(json({ open: true }))
  await flushPromises()
  expectProfile()
  await press('Account')
  await press('Sign out')
  expect(wrapper.text()).toContain('Change password')
  expect(claims()).toHaveLength(1)
})

it('F25: the profile opens with the details the household already saved', async () => {
  answers['GET /api/household-profile'] = () => json(alex)
  await open()
  await signIn('sam')
  expectProfile()
  expect(wrapper.text()).toContain('Alex Example')
  expect(wrapper.text()).toContain('June 4, 1985')
})

it('N2: nothing is claimed and there is no menu without a sign-in method', async () => {
  answers['GET /api/auth/config'] = () => json({ local: false, oidc: false })
  answers['GET /api/auth/session'] = () => json({ detail: 'Sign-in is off' }, 503)
  await open()
  expect(menu()).toEqual([])
  expect(claims()).toEqual([])
})

it.each([
  ['opening the first screen', 'the waiting request', CLAIM],
  ['opening the first screen', 'the sign-out', CLAIM],
  ['loading the profile', 'the waiting request', 'GET /api/household-profile'],
  ['loading the profile', 'the sign-out', 'GET /api/household-profile'],
])('signing out of an expired session while %s says it expired when %s is refused first', async (_, first, name) => {
  const [waiting, signOut] = [later(), later()]
  answers[name] = () => waiting.promise
  answers['POST /api/auth/logout'] = () => signOut.promise
  let textWhenScrolled
  vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function () {
    textWhenScrolled = this.textContent
  })
  await open()
  await signIn('alex')
  await press('Sign out')
  expect(requests.slice(-2).map((request) => request.name)).toEqual([name, 'POST /api/auth/logout'])

  for (const answer of first === 'the sign-out' ? [signOut, waiting] : [waiting, signOut]) {
    answer.resolve(json({ detail: 'Not authenticated' }, 401))
    await flushPromises()
  }
  expect(wrapper.text()).toContain('Your session has expired. Sign in again to continue.')
  expect(wrapper.text()).not.toContain('That username and password were not accepted.')
  expect(wrapper.find('#login-username').exists()).toBe(true)
  expect(textWhenScrolled).toContain('Your session has expired. Sign in again to continue.')
})

it('a wrong password says the username and password were not accepted', async () => {
  answers['POST /api/auth/login'] = () => json({ detail: 'Invalid username or password' }, 401)
  await open()
  await signIn('alex')
  expect(wrapper.text()).toContain('That username and password were not accepted.')
  expect(wrapper.text()).not.toContain('Your session has expired.')
  expect(wrapper.find('#login-username').exists()).toBe(true)
})
