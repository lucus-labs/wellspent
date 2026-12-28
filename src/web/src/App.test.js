import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App.vue'
import { screens } from './features/index.js'
import { apiRequest, getCsrfToken, getJson } from './modules/auth/authClient.js'

vi.mock('./modules/auth/authClient.js', () => ({
  apiRequest: vi.fn(),
  getJson: vi.fn(),
  getCsrfToken: vi.fn(),
  takeCallbackResult: () => ({ error: '', notice: '' }),
  errorMessage: (error) => error.message,
}))

const administrator = { id: 'admin', username: 'admin', is_admin: true, active: true, identities: [] }
const member = { id: 'member', username: 'member', is_admin: false, active: true, identities: [] }

const realScreens = [...screens]

function button(wrapper, text) {
  const found = wrapper.findAll('button').find((item) => item.text().trim() === text)
  expect(found, `button ${text}`).toBeDefined()
  return found
}

beforeEach(() => {
  screens.length = 0
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: true }
    if (path === 'api/auth/session') return { user: administrator, csrf_token: 'csrf-token' }
    if (path === 'api/admin/users') return [administrator, member]
    if (path === 'api/admin/link-requests') return []
    throw new Error(`Unexpected request: ${path}`)
  })
  apiRequest.mockResolvedValue(null)
})

afterEach(() => {
  screens.splice(0, screens.length, ...realScreens)
  vi.clearAllMocks()
})

it('navigates to administration and resets a user password with CSRF protection', async () => {
  const wrapper = mount(App)
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await flushPromises()
  const memberRow = wrapper.findAll('tr').find((row) => row.text().includes('member'))
  await button(memberRow, 'Reset password').trigger('click')
  await wrapper.get('#reset-password').setValue('temporary-password')
  await wrapper.get('form[aria-labelledby="reset-title"]').trigger('submit')
  await flushPromises()
  expect(apiRequest).toHaveBeenCalledWith('api/admin/users/member/reset', {
    method: 'POST',
    body: { password: 'temporary-password' },
    csrfToken: 'csrf-token',
  })
  expect(wrapper.text()).toContain('A temporary password was set for member.')
  await button(wrapper, 'Account').trigger('click')
  expect(wrapper.text()).toContain('Change password')
  wrapper.unmount()
})

it('returns to sign-in if an administrator request finds an expired session', async () => {
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: false }
    if (path === 'api/auth/session') return { user: administrator, csrf_token: 'csrf-token' }
    throw Object.assign(new Error('Unauthorized'), { status: 401 })
  })
  const wrapper = mount(App)
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('Your session has expired.')
  expect(wrapper.get('input[name="username"]').exists()).toBe(true)
  wrapper.unmount()
})

it('submits the administrator checkbox value when creating an account', async () => {
  const wrapper = mount(App, { attachTo: document.body })
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await flushPromises()
  await wrapper.get('#create-username').setValue('new-user')
  await wrapper.get('#create-email').setValue('new@example.com')
  await wrapper.get('#create-password').setValue('a-secure-password')
  await wrapper.get('#create-admin').trigger('click')
  await wrapper.get('form[aria-labelledby="create-user-title"]').trigger('submit')
  await flushPromises()
  expect(apiRequest).toHaveBeenCalledWith('api/admin/users', {
    method: 'POST',
    body: {
      username: 'new-user',
      email: 'new@example.com',
      password: 'a-secure-password',
      is_admin: true,
    },
    csrfToken: 'csrf-token',
  })
  wrapper.unmount()
})

it('links the account selected in the native select', async () => {
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: true }
    if (path === 'api/auth/session') return { user: administrator, csrf_token: 'csrf-token' }
    if (path === 'api/admin/users') return [administrator, member]
    if (path === 'api/admin/link-requests') return [{ id: 'request', issuer: 'issuer', subject: 'subject' }]
    throw new Error(`Unexpected request: ${path}`)
  })
  const wrapper = mount(App)
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await flushPromises()
  await wrapper.get('#link-request').setValue('member')
  await wrapper.get('form:has(#link-request)').trigger('submit')
  await flushPromises()
  expect(apiRequest).toHaveBeenCalledWith('api/admin/link-requests/request/approve', {
    method: 'POST',
    body: { user_id: 'member' },
    csrfToken: 'csrf-token',
  })
  wrapper.unmount()
})

it('does not show results from an administrator request completed after sign-out', async () => {
  let resolveUsers
  let sessionReads = 0
  let userReads = 0
  getCsrfToken.mockResolvedValue('login-token')
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: false }
    if (path === 'api/auth/session') {
      sessionReads += 1
      return { user: { ...administrator, username: sessionReads === 1 ? 'First' : 'Second' }, csrf_token: 'csrf-token' }
    }
    if (path === 'api/admin/users') {
      userReads += 1
      if (userReads === 1) return new Promise((resolve) => { resolveUsers = resolve })
      throw new Error('Could not load accounts')
    }
    if (path === 'api/admin/link-requests') return []
    throw new Error(`Unexpected request: ${path}`)
  })
  const wrapper = mount(App)
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await button(wrapper, 'Sign out').trigger('click')
  await flushPromises()
  resolveUsers([member])
  await flushPromises()
  await wrapper.get('input[name="username"]').setValue('Second')
  await wrapper.get('input[name="password"]').setValue('password')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  await button(wrapper, 'Administration').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('Could not load accounts')
  expect(wrapper.text()).not.toContain('member')
  wrapper.unmount()
})

it('shows a listed feature screen and returns to sign-in when it finds an expired session', async () => {
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: false }
    return { user: member, csrf_token: 'csrf-token' }
  })
  screens.push({
    id: 'budget',
    label: 'Budget',
    component: {
      props: ['session'],
      emits: ['session-error'],
      template: `<button @click="$emit('session-error', { status: 401 })">Load {{ session.csrf_token }}</button>`,
    },
  })
  const wrapper = mount(App)
  await flushPromises()
  expect(wrapper.findAll('nav button').map((item) => item.text())).toEqual(['Account', 'Budget'])
  await button(wrapper, 'Budget').trigger('click')
  expect(wrapper.text()).not.toContain('Change password')
  await button(wrapper, 'Load csrf-token').trigger('click')
  expect(wrapper.text()).toContain('Your session has expired.')
  expect(wrapper.get('input[name="username"]').exists()).toBe(true)
  wrapper.unmount()
})

function signedInWith(readSetup, user = member) {
  screens.push(...realScreens)
  getJson.mockImplementation(async (path) => {
    if (path === 'api/auth/config') return { local: true, oidc: false }
    if (path === 'api/auth/session') return { user, csrf_token: 'csrf-token' }
    if (path === 'api/setup') return readSetup()
    throw new Error(`Unexpected request: ${path}`)
  })
}

const newSetup = { step: 'about_you', name: null, birth_date: null, age: null }
const finishedSetup = { step: 'done', name: 'Robin Example', birth_date: '1985-03-14', age: 41 }

it('opens setup by itself until it is finished', async () => {
  signedInWith(() => newSetup)
  const wrapper = mount(App)
  await flushPromises()
  expect(wrapper.get('h2').text()).toBe('About you')
  expect(wrapper.get('nav [aria-current="page"]').text()).toBe('Setup')
  wrapper.unmount()
})

it('stays on the account once setup is finished, with the summary in the navigation', async () => {
  signedInWith(() => finishedSetup)
  const wrapper = mount(App)
  await flushPromises()
  expect(wrapper.text()).toContain('Change password')
  await button(wrapper, 'Setup').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('Robin Example')
  wrapper.unmount()
})

it('opens setup only after a temporary password is changed', async () => {
  let user = { ...member, must_change_password: true }
  const readSetup = vi.fn(() => newSetup)
  signedInWith(readSetup)
  getCsrfToken.mockResolvedValue('login-token')
  const answer = getJson.getMockImplementation()
  getJson.mockImplementation(async (path) =>
    path === 'api/auth/session' ? { user, csrf_token: 'csrf-token' } : answer(path))
  const wrapper = mount(App)
  await flushPromises()
  expect(readSetup).not.toHaveBeenCalled()
  expect(wrapper.text()).not.toContain('About you')

  for (const input of wrapper.findAll('input[type="password"]')) await input.setValue('a-new-long-password')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  user = member
  await wrapper.get('input[name="username"]').setValue('member')
  await wrapper.get('input[name="password"]').setValue('a-new-long-password')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('h2').text()).toBe('About you')
  wrapper.unmount()
})

it('does not move someone who chose a screen before setup was checked', async () => {
  let answer
  signedInWith(() => new Promise((resolve) => { answer = resolve }))
  const wrapper = mount(App)
  await flushPromises()
  expect(wrapper.text()).not.toContain('Change password')
  await button(wrapper, 'Account').trigger('click')
  answer(newSetup)
  await flushPromises()
  expect(wrapper.text()).toContain('Change password')
  wrapper.unmount()
})

it('shows the password form to someone who signs in while an earlier check is unfinished', async () => {
  let user = member
  signedInWith(() => new Promise(() => {}))
  getCsrfToken.mockResolvedValue('login-token')
  const answer = getJson.getMockImplementation()
  getJson.mockImplementation(async (path) =>
    path === 'api/auth/session' ? { user, csrf_token: 'csrf-token' } : answer(path))
  const wrapper = mount(App)
  await flushPromises()
  await button(wrapper, 'Sign out').trigger('click')
  await flushPromises()
  user = { ...member, must_change_password: true }
  await wrapper.get('input[name="username"]').setValue('member')
  await wrapper.get('input[name="password"]').setValue('temporary-password')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('h2').text()).toBe('Set a new password')
  wrapper.unmount()
})

it('still shows the account if setup cannot be checked', async () => {
  signedInWith(() => { throw Object.assign(new Error('Unavailable'), { status: 503 }) })
  const wrapper = mount(App)
  await flushPromises()
  expect(wrapper.text()).toContain('Change password')
  wrapper.unmount()
})
