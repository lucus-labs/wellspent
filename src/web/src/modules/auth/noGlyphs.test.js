import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AccountView from './AccountView.vue'
import AdminView from './AdminView.vue'
import SignInView from './SignInView.vue'

const glyphs = /[\u2190-\u21ff\u2713\u2714\u2715\u2716\u2717\u2718\u00d7]|\p{Extended_Pictographic}/u
const config = { local: true, oidc: true }
const users = [{ id: 2, username: 'person-2', email: 'person-2@example.test', is_admin: false, active: true, identities: [] }]

it.each([
  ['sign-in', SignInView, { config, signIn: vi.fn() }],
  ['Account', AccountView, { config, changePassword: vi.fn() }],
  ['Administration', AdminView, { config, session: { user: { id: 1 } }, users, linkUserIds: {}, createUser: vi.fn(), resetPassword: vi.fn() }],
])('%s shows no arrow, tick or emoji in its text', (_name, component, props) => {
  const wrapper = mount(component, { props })
  expect(wrapper.text()).not.toMatch(glyphs)
  wrapper.unmount()
})
