import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import SetupScreen from './SetupScreen.vue'

// Answers come from a stand-in for the server, so the real request code runs too.
const session = { user: { username: 'member' }, csrf_token: 'csrf-token' }
const started = { step: 'about_you', name: null, birth_date: null, age: null }
const saved = { step: 'summary', name: 'Robin Example', birth_date: '1985-03-14', age: 41 }
let answers
let wrapper

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

beforeEach(() => {
  answers = {}
  vi.stubGlobal('fetch', vi.fn(async (url, options = {}) => {
    const key = `${options.method ?? 'GET'} ${new URL(url, document.baseURI).pathname}`
    if (!answers[key]) throw new Error(`Unexpected request: ${key}`)
    return answers[key]()
  }))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
})

async function open(setup) {
  answers['GET /api/setup'] = () => json(setup)
  wrapper = mount(SetupScreen, { props: { session }, attachTo: document.body })
  await flushPromises()
}

function sent(method, path) {
  const call = fetch.mock.calls.find(([url, options]) =>
    options?.method === method && String(url).endsWith(path))
  return call && { ...call[1], body: call[1].body && JSON.parse(call[1].body) }
}

async function press(text) {
  await wrapper.findAll('button').find((item) => item.text() === text).trigger('click')
  await flushPromises()
}

async function enter({ name = 'Robin Example', day = '14', month = '03', year = '1985' } = {}) {
  await wrapper.get('#setup-name').setValue(name)
  await wrapper.get('#setup-day').setValue(day)
  await wrapper.get('#setup-month').setValue(month)
  await wrapper.get('#setup-year').setValue(year)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

it('saves the answers, shows the summary and moves focus to it', async () => {
  await open(started)
  expect(wrapper.text()).toContain('Wellspent covers Alberta only for now.')
  answers['PUT /api/setup/about-you'] = () => json(saved)
  await enter({ day: '4' })
  const request = sent('PUT', 'api/setup/about-you')
  expect(request.body).toEqual({ name: 'Robin Example', birth_date: '1985-03-04' })
  expect(new Headers(request.headers).get('X-CSRF-Token')).toBe('csrf-token')
  expect(wrapper.findAll('dd').map((item) => item.text())).toEqual(['Robin Example', 'March 14, 1985', '41'])
  expect(document.activeElement.textContent).toBe('Your summary')
})

it('skips the step and shows what was not added', async () => {
  await open(started)
  answers['POST /api/setup/about-you/skip'] = () => json({ ...started, step: 'summary' })
  await press('Skip for now')
  expect(wrapper.findAll('dd').map((item) => item.text())).toEqual(['Not added', 'Not added', 'Not added'])
})

it('explains a refused birth date beside the field and keeps what was typed', async () => {
  await open(started)
  answers['PUT /api/setup/about-you'] = () => json({ detail: 'That date isn’t real.' }, 422)
  await enter({ day: '31', month: '02' })
  expect(wrapper.get('#setup-birth-date-error').text()).toBe('That date isn’t real.')
  expect(['name', 'day', 'month', 'year'].map((field) => wrapper.get(`#setup-${field}`).element.value))
    .toEqual(['Robin Example', '31', '02', '1985'])
  expect(document.activeElement.id).toBe('setup-day')
  expect(document.activeElement.getAttribute('aria-describedby')).toBe('setup-birth-date-error')
})

it('asks for missing answers without sending anything', async () => {
  await open(started)
  await enter({ name: ' ', month: '' })
  expect(wrapper.text()).toContain('Enter your name.')
  expect(wrapper.text()).toContain('Enter the day, month and year.')
  expect(document.activeElement.id).toBe('setup-name')
  expect(sent('PUT', 'api/setup/about-you')).toBeUndefined()
})

it('keeps what was typed when saving fails', async () => {
  await open(started)
  answers['PUT /api/setup/about-you'] = () => json({ detail: 'Internal' }, 500)
  await enter()
  expect(wrapper.get('[role="alert"]').text()).not.toBe('')
  expect(wrapper.get('#setup-name').element.value).toBe('Robin Example')
  expect(wrapper.find('#setup-birth-date-error').exists()).toBe(false)
})

it('finishes from the summary', async () => {
  await open(saved)
  answers['POST /api/setup/finish'] = () => json({ ...saved, step: 'done' })
  await press('Finish')
  expect(wrapper.text()).toContain('Setup is finished.')
  expect(wrapper.findAll('button').map((item) => item.text())).toEqual(['Change'])
})

it('changes the details from the summary, or leaves them alone', async () => {
  await open({ ...saved, step: 'done' })
  await press('Change')
  expect(wrapper.get('#setup-day').element.value).toBe('14')
  expect(wrapper.get('#setup-month').element.value).toBe('03')
  await wrapper.get('#setup-name').setValue('Someone Else')
  await press('Cancel')
  expect(wrapper.text()).toContain('Robin Example')

  await press('Change')
  answers['PUT /api/setup/about-you'] = () => json({ ...saved, step: 'done', name: 'Robin Sample' })
  await enter({ name: 'Robin Sample' })
  expect(wrapper.get('dd').text()).toBe('Robin Sample')
})

it('waits for a save instead of cancelling it', async () => {
  let reply
  await open({ ...saved, step: 'done' })
  await press('Change')
  answers['PUT /api/setup/about-you'] = () => new Promise((resolve) => { reply = resolve })
  await enter({ name: 'Robin Sample' })
  await press('Cancel')
  reply(json({ ...saved, step: 'done', name: 'Robin Sample' }))
  await flushPromises()
  expect(wrapper.get('dd').text()).toBe('Robin Sample')
})

it('reports an expired session', async () => {
  await open(started)
  answers['PUT /api/setup/about-you'] = () => json({ detail: 'Unauthorized' }, 401)
  await enter()
  expect(wrapper.emitted('session-error')[0][0].status).toBe(401)
})

it('can try again when setup does not load', async () => {
  answers['GET /api/setup'] = () => json({ detail: 'Unavailable' }, 503)
  wrapper = mount(SetupScreen, { props: { session } })
  await flushPromises()
  answers['GET /api/setup'] = () => json(started)
  await press('Try again')
  expect(wrapper.get('h2').text()).toBe('About you')
})
