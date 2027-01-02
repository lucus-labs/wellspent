import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminView from './AdminView.vue'

const users = [{ id: 2, username: 'person-2', email: 'person-2@example.test', is_admin: false, active: true, identities: [] }]
const rect = (left, right) => ({ left, right, top: 0, bottom: 0, width: right - left, height: 0 })

function mountAdmin() {
  return mount(AdminView, {
    attachTo: document.body,
    props: {
      config: { local: true, oidc: false },
      session: { user: { id: 1 } },
      users,
      linkUserIds: {},
      createUser: vi.fn(),
      resetPassword: vi.fn(),
    },
  })
}

it('measures a table that appears after the page mounts', async () => {
  const observed = []
  vi.stubGlobal('ResizeObserver', class { observe(el) { observed.push(el) } disconnect() {} })
  const wrapper = mountAdmin()
  await flushPromises()
  await wrapper.setProps({ users: [] })
  expect(observed.length).toBeGreaterThan(0)
  const before = observed.length
  await wrapper.setProps({ users })
  await flushPromises()
  expect(observed.length).toBeGreaterThan(before)
  vi.unstubAllGlobals()
  wrapper.unmount()
})

it('scrolls a focused control into view inside the accounts table', async () => {
  const wrapper = mountAdmin()
  const scroller = wrapper.find('[data-slot="table-container"]').element
  scroller.getBoundingClientRect = () => rect(16, 374)
  const button = wrapper.findAll('button').find((b) => b.text() === 'Reset password')
  button.element.getBoundingClientRect = () => rect(371, 453)
  await button.trigger('focusin')
  expect(scroller.scrollLeft).toBeGreaterThanOrEqual(453 - 374)
  wrapper.unmount()
})

it('scrolls back when focus lands left of the visible area', async () => {
  const wrapper = mountAdmin()
  const scroller = wrapper.find('[data-slot="table-container"]').element
  scroller.scrollLeft = 200
  scroller.getBoundingClientRect = () => rect(16, 374)
  const button = wrapper.findAll('button').find((b) => b.text() === 'Edit matching email')
  button.element.getBoundingClientRect = () => rect(-60, 80)
  await button.trigger('focusin')
  expect(scroller.scrollLeft).toBe(200 - (16 + 60 + 8))
  wrapper.unmount()
})

it('shows a sideways-scroll cue only when the table overflows', async () => {
  const wrapper = mountAdmin()
  expect(wrapper.find('[data-testid="accounts-scroll-hint"]').exists()).toBe(false)
  const scroller = wrapper.find('[data-slot="table-container"]').element
  Object.defineProperty(scroller, 'scrollWidth', { value: 482, configurable: true })
  Object.defineProperty(scroller, 'clientWidth', { value: 358, configurable: true })
  await wrapper.setProps({ users: [...users, { ...users[0], id: 3 }] })
  await new Promise((r) => requestAnimationFrame(r))
  await flushPromises()
  const hint = wrapper.find('[data-testid="accounts-scroll-hint"]')
  expect(hint.exists()).toBe(true)
  expect(hint.text()).toBe('This table is wider than the space it has. Scroll sideways to see every action.')
  const icon = hint.find('svg.lucide-arrow-right')
  expect(icon.exists()).toBe(true)
  expect(icon.attributes('aria-hidden')).toBe('true')
  Object.defineProperty(scroller, 'scrollWidth', { value: 358, configurable: true })
  await wrapper.setProps({ users })
  await new Promise((r) => requestAnimationFrame(r))
  await flushPromises()
  expect(wrapper.find('[data-testid="accounts-scroll-hint"]').exists()).toBe(false)
  wrapper.unmount()
})
