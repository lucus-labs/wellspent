import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '@/App.vue'

// Opens the profile from the app's menu. Test names start with the criterion they cover.
const incomplete = { name: null, birth_date: null, age: null, second_adult: null }
const alex = { name: 'Alex Example', birth_date: '1985-06-04', age: 42, second_adult: null }
let answers
let wrapper
// Finds a button by the name a screen reader says.
const button = (label) => wrapper.findAll('button').find((item) => (item.attributes('aria-label') ?? item.text()) === label)

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

beforeEach(() => {
  answers = {
    'GET /api/auth/config': () => json({ local: true, oidc: false }),
    'GET /api/auth/csrf': () => json({ csrf_token: 'login-token' }),
    'POST /api/auth/login': () => json({}),
    'POST /api/auth/logout': () => json({}),
    'GET /api/admin/users': () => json([]),
    'GET /api/admin/link-requests': () => json([]),
    'GET /api/household-profile': () => json(incomplete),
  }
  vi.stubGlobal('fetch', vi.fn(async (url, { method, body }) => answers[`${method} ${new URL(url).pathname}`](body)))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
})

async function open(isAdmin) {
  answers['GET /api/auth/session'] = () =>
    json({ user: { id: '1', username: 'alex', is_admin: isAdmin }, csrf_token: 'csrf-token' })
  wrapper = mount(App, { attachTo: document.body })
  await flushPromises()
}

function menu() {
  return wrapper.findAll('nav[aria-label="Main"] button')
}

async function choose(label) {
  await menu().find((item) => item.text() === label).trigger('click')
  await flushPromises()
}

it.each([
  ['a member', false, ['Account', 'Household profile', 'Pay', 'Spending'], 'Account', 'Change password'],
  ['an administrator', true, ['Account', 'Household profile', 'Pay', 'Spending', 'Administration'], 'Administration', 'Create account'],
])('F1 F2: %s opens the profile from the menu, and leaves it incomplete', async (_, isAdmin, items, next, shown) => {
  await open(isAdmin)
  expect(menu().map((item) => item.text())).toEqual(items)
  await choose('Household profile')
  expect(wrapper.get('#page-title').text()).toBe('Household profile')
  expect(wrapper.get('#household-profile-title').text()).toBe('Household details')
  expect(wrapper.text()).toContain('This profile is incomplete.')
  await choose(next)
  expect(wrapper.text()).toContain(shown)
  expect(wrapper.text()).not.toContain('This profile is incomplete.')
})

it('F15: an expired sign-in opens the sign-in page, and what was typed is gone afterwards', async () => {
  answers['GET /api/household-profile'] = () => json(alex)
  answers['PUT /api/household-profile'] = () => json({ detail: 'Not authenticated' }, 401)
  await open(false)
  await choose('Household profile')
  await button('Edit details for Alex Example').trigger('click')
  await wrapper.get('#first-adult-name').setValue('Robin Example')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('Your session has expired. Sign in again to continue.')
  expect(wrapper.html()).not.toContain('Robin')

  await wrapper.get('#login-username').setValue('alex')
  await wrapper.get('#login-password').setValue('a made-up passphrase')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await choose('Household profile')
  expect(wrapper.get('#first-adult-title').text()).toContain('Alex Example')
  await button('Edit details for Alex Example').trigger('click')
  expect(wrapper.get('#first-adult-name').element.value).toBe('Alex Example')
  expect(wrapper.html()).not.toContain('Robin')
})

it('F15: a sign-in that expired before the profile loads opens the sign-in page', async () => {
  answers['GET /api/household-profile'] = () => json({ detail: 'Not authenticated' }, 401)
  await open(false)
  await choose('Household profile')
  expect(wrapper.text()).toContain('Your session has expired. Sign in again to continue.')
})

it.each([
  ['works', (id) => json({ ...alex, second_adult: { id, name: 'Sam Sample', birth_date: null, age: null } })],
  ['fails', () => json({}, 500)],
  ['says the session expired', () => json({}, 401)],
])('a late answer that %s shows and sends nothing after signing out and in as someone else', async (_, lateAnswer) => {
  let answer
  let id
  answers['POST /api/household-profile/second-adult'] = (body) => {
    id = JSON.parse(body).id
    return new Promise((resolve) => { answer = resolve })
  }
  await open(false)
  await choose('Household profile')
  await button('Add another adult').trigger('click')
  await wrapper.get('#second-adult-name').setValue('Sam Sample')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await button('Sign out').trigger('click')
  await flushPromises()
  await wrapper.get('#login-username').setValue('jordan')
  await wrapper.get('#login-password').setValue('a made-up passphrase')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await choose('Household profile')

  const before = wrapper.html()
  const calls = fetch.mock.calls.length
  answer(lateAnswer(id))
  await flushPromises()
  expect(wrapper.html()).toBe(before)
  expect(wrapper.html()).not.toContain('Sam Sample')
  expect(fetch.mock.calls).toHaveLength(calls)
})

it.each([
  ['works', () => json(alex)],
  ['fails', () => json({}, 500)],
  ['says the session expired', () => json({}, 401)],
])('a late answer to a removal that %s shows and sends nothing after someone else signs in', async (_, lateAnswer) => {
  const sam = { id: '0b9f1c52-6d3e-4a87-9c14-2f5e8d7a6b30', name: 'Sam Sample', birth_date: null, age: null }
  let answer
  answers['GET /api/household-profile'] = () => json({ ...alex, second_adult: sam })
  answers[`DELETE /api/household-profile/second-adult/${sam.id}`] = () => new Promise((resolve) => { answer = resolve })
  await open(false)
  await choose('Household profile')
  await button('Remove the other adult, Sam Sample').trigger('click')
  await button('Yes, remove the other adult, Sam Sample').trigger('click')
  await flushPromises()
  await button('Sign out').trigger('click')
  await flushPromises()
  answers['GET /api/household-profile'] = () => json(incomplete)
  await wrapper.get('#login-username').setValue('jordan')
  await wrapper.get('#login-password').setValue('a made-up passphrase')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await choose('Household profile')

  const before = wrapper.html()
  const calls = fetch.mock.calls.length
  answer(lateAnswer())
  await flushPromises()
  expect(wrapper.html()).toBe(before)
  expect(wrapper.html()).not.toContain('Sam Sample')
  expect(fetch.mock.calls).toHaveLength(calls)
})

it('N2: there is no menu without a sign-in method', async () => {
  answers['GET /api/auth/config'] = () => json({ local: false, oidc: false })
  answers['GET /api/auth/session'] = () => json({ detail: 'Sign-in is off' }, 503)
  wrapper = mount(App)
  await flushPromises()
  expect(menu()).toEqual([])
  expect(wrapper.text()).not.toContain('Household profile')
  wrapper.unmount()

  answers['GET /api/auth/session'] = () => json({ detail: 'Not authenticated' }, 401)
  wrapper = mount(App)
  await flushPromises()
  expect(wrapper.text()).toContain('No sign-in method is currently available.')
  expect(menu()).toEqual([])
  expect(wrapper.text()).not.toContain('Household profile')
})
