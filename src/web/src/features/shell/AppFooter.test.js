import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import AppFooter from './AppFooter.vue'

it('shows the brand, tagline, and planning disclaimer', () => {
  const wrapper = mount(AppFooter)

  expect(wrapper.get('footer').text()).toContain('wellspent')
  expect(wrapper.get('footer').text()).toContain('Plan for what matters.')
  expect(wrapper.get('footer').text()).toContain('For planning only. Not tax or financial advice.')
})
