import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import AppLayout from './AppLayout.vue'

let wrapper

function mountLayout(props = {}) {
  wrapper = mount(AppLayout, {
    props,
    slots: { default: '<p>Page content</p>' },
    attachTo: document.body,
  })
  return wrapper
}

afterEach(() => wrapper.unmount())

it('keeps only the page content inside the main landmark', () => {
  mountLayout()
  expect(wrapper.findAll('main')).toHaveLength(1)
  expect(wrapper.get('main').text()).toBe('Page content')
  expect(wrapper.find('header').exists()).toBe(true)
  expect(wrapper.find('footer').exists()).toBe(true)
  expect(wrapper.find('main header, main footer').exists()).toBe(false)
})

it('puts the skip link before every other control', () => {
  mountLayout({ session: { user: { username: 'member' } } })
  const first = wrapper.get('a, button, input, select, textarea, [tabindex]')
  expect(first.text()).toBe('Skip to content')
  expect(first.attributes('href')).toBe(`#${wrapper.get('main').attributes('id')}`)
})

it('moves focus to the main content without following the link', () => {
  mountLayout()
  const link = wrapper.get('a[href="#main-content"]')
  link.element.focus()
  const click = new MouseEvent('click', { bubbles: true, cancelable: true })
  link.element.dispatchEvent(click)
  expect(click.defaultPrevented).toBe(true)
  expect(document.activeElement).toBe(wrapper.get('main').element)
})

it.each([
  [{ loading: true }, 'true'],
  [{ busy: true }, 'true'],
  [{}, 'false'],
])('marks the main content busy for %o', (props, expected) => {
  mountLayout(props)
  expect(wrapper.get('main').attributes('aria-busy')).toBe(expected)
})
