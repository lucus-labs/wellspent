import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import AppNavigation from './AppNavigation.vue'

it('labels the navigation Main', () => {
  const wrapper = mount(AppNavigation, {
    props: {
      items: [{ id: 'account', label: 'Account' }],
      current: 'account',
    },
  })

  expect(wrapper.get('nav').attributes('aria-label')).toBe('Main')
})
