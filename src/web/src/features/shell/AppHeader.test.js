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

it('shows no tagline and no sign-out button when signed out', () => {
  const wrapper = mount(AppHeader)

  expect(wrapper.text()).not.toContain('household planning')
  expect(wrapper.text()).not.toContain('Household planning')
  expect(wrapper.find('button').exists()).toBe(false)
})

it('shows no tagline when signed in, and keeps the username and Sign out', () => {
  const wrapper = mount(AppHeader, {
    props: { session: { user: { username: 'member' } } },
  })

  expect(wrapper.text()).not.toMatch(/household planning/i)
  expect(wrapper.text()).toContain('member')
  expect(wrapper.get('button').text()).toBe('Sign out')
})

it('names the link once, with an empty alt on the logo, and follows the colour scheme', () => {
  const wrapper = mount(AppHeader)

  expect(wrapper.get('a').attributes('aria-label')).toBe('Wellspent home')
  expect(wrapper.get('img').attributes('alt')).toBe('')
  const dark = wrapper.get('picture source')
  expect(dark.attributes('media')).toBe('(prefers-color-scheme: dark)')
  const light = wrapper.get('img').attributes('src')
  expect(light).toBeTruthy()
  expect(dark.attributes('srcset')).toBeTruthy()
  expect(dark.attributes('srcset')).not.toBe(light)
  expect(wrapper.get('header').classes()).toEqual(
    expect.arrayContaining(['bg-brand-paper', 'text-brand-ink', 'dark:bg-brand-ink', 'dark:text-brand-paper']),
  )
})

it('shows the name as text in the same link when the logo fails to load', async () => {
  const wrapper = mount(AppHeader)

  await wrapper.get('img').trigger('error')

  expect(wrapper.find('img').exists()).toBe(false)
  expect(wrapper.get('a').text()).toBe('Wellspent')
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
