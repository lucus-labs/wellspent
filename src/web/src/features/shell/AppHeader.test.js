import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import AppHeader from './AppHeader.vue'

it('shows the full username on hover and emits signOut', async () => {
  const username = 'a-username-that-is-too-long-to-fit'
  const wrapper = mount(AppHeader, {
    props: { session: { user: { username } } },
  })

  const usernameElement = wrapper.get('span.truncate')
  expect(usernameElement.text()).toBe(username)
  expect(usernameElement.attributes('title')).toBe(username)
  expect(usernameElement.attributes('aria-label')).toBeUndefined()

  await wrapper.get('button').trigger('click')
  expect(wrapper.emitted('signOut')).toHaveLength(1)
})

it('disables sign out while busy', () => {
  const wrapper = mount(AppHeader, {
    props: { session: { user: { username: 'member' } }, busy: true },
  })

  expect(wrapper.get('button').element.disabled).toBe(true)
})

it('shows the tagline without a sign-out button when signed out', () => {
  const wrapper = mount(AppHeader)

  expect(wrapper.text()).toContain('Canadian household planning')
  expect(wrapper.find('button').exists()).toBe(false)
})

it('keeps the wordmark separated and lets the signed-in controls shrink', () => {
  const wrapper = mount(AppHeader, {
    props: { session: { user: { username: 'a-username-that-is-too-long-to-fit' } } },
  })

  expect(wrapper.get('header > div').classes()).toContain('gap-4')
  expect(wrapper.get('a').classes()).toEqual(expect.arrayContaining(['shrink-0', 'whitespace-nowrap']))
  expect(wrapper.get('header > div > div').classes()).toContain('min-w-0')
  expect(wrapper.get('span.truncate').classes()).toContain('truncate')
})
