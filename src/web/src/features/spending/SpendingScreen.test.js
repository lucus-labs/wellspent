import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import SpendingScreen from './SpendingScreen.vue'

const NAMES = ['Housing', 'Food', 'Transportation', 'Household costs', 'Clothing', 'Health', 'Personal care', 'Recreation', 'Other']
const idOf = (name) => `00000000-0000-4000-8000-${String(NAMES.indexOf(name) + 1).padStart(12, '0')}`
const empty = () => ({
  month: '2027-07',
  categories: NAMES.map((name) => ({ id: idOf(name), name, total: null })),
})
const withFood = (total) => {
  const answer = empty()
  answer.categories[1].total = total
  return answer
}
const json = (data, status = 200) => new Response(JSON.stringify(data), { status })
const refusal = (code, status = 422) => () => json({ detail: code }, status)
const open = 'POST /api/spending/open'
const putFood = `PUT /api/spending/2027-07/totals/${idOf('Food')}`
const FOOD = `#spending-${idOf('Food')}`
let answers
let requests
let wrapper

beforeEach(() => {
  answers = { [open]: () => json(empty()) }
  requests = []
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    const request = `${options.method} ${new URL(url).pathname}`
    requests.push({ request, body: options.body && JSON.parse(options.body), headers: options.headers })
    return answers[request]()
  }))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function show() {
  wrapper = mount(SpendingScreen, { props: { session: { csrf_token: 'csrf-token' } }, attachTo: document.body })
  await flushPromises()
}

async function press(label) {
  const control = wrapper.findAll('button').find((item) => (item.attributes('aria-label') ?? item.text()) === label)
  expect(control, label).toBeDefined()
  control.element.focus()
  await control.trigger('click')
  await flushPromises()
}

const focused = (selector) => expect(document.activeElement).toBe(wrapper.get(selector).element)

it('E1: opens this month with the nine categories, all saying Nothing entered, and says what to leave out', async () => {
  await show()
  expect(requests).toMatchObject([{ request: open, headers: { 'X-CSRF-Token': 'csrf-token' } }])
  expect(wrapper.findAll('h3').map((heading) => heading.text())).toEqual(NAMES)
  expect(wrapper.findAll('h3')).toHaveLength(9)
  expect(wrapper.text().match(/Nothing entered/g)).toHaveLength(9)
  expect(wrapper.text()).toContain('July 2027')
  expect(wrapper.text()).toContain('Everyone in your household who signs in can see and change these totals.')
  expect(wrapper.text()).toContain('Leave out anything already taken off your pay, savings moves and credit card payments. Take off refunds.')
})

it('E1/E2: shows a saved total as Manual with its description, and $0.00 is not Nothing entered', async () => {
  answers[open] = () => json(withFood({ amount: '1150.00', description: 'Includes a birthday dinner' }))
  await show()
  expect(wrapper.get(FOOD).text()).toContain('$1,150.00')
  expect(wrapper.get(FOOD).text()).toContain('Manual')
  expect(wrapper.get(FOOD).text()).toContain('Includes a birthday dinner')
  expect(wrapper.get(FOOD).text()).not.toContain('Nothing entered')
  wrapper.unmount()
  answers[open] = () => json(withFood({ amount: '0.00', description: null }))
  await show()
  expect(wrapper.get(FOOD).text()).toContain('$0.00')
  expect(wrapper.get(FOOD).text()).not.toContain('Nothing entered')
})

it('E2/E3: saves with only a keyboard, labels each field with its category and month, and sends what was typed', async () => {
  answers[putFood] = () => json(withFood({ amount: '1150.00', description: 'Includes a birthday dinner' }))
  await show()
  await press('Enter Food, July 2027')
  focused(`${FOOD}-amount`)
  expect(wrapper.get(`${FOOD}-amount`).element.labels[0].textContent).toBe('Amount for Food, July 2027')
  expect(wrapper.get(`${FOOD}-description`).element.labels[0].textContent).toBe('Description (optional) for Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('$1,150.00')
  await wrapper.get(`${FOOD}-description`).setValue('Includes a birthday dinner')
  await wrapper.get(`${FOOD} form`).trigger('submit')
  await flushPromises()
  expect(requests.at(-1)).toMatchObject({
    request: putFood,
    headers: { 'X-CSRF-Token': 'csrf-token' },
    body: { amount: '$1,150.00', description: 'Includes a birthday dinner' },
  })
  expect(wrapper.get(FOOD).text()).toContain('$1,150.00')
  expect(wrapper.find(`${FOOD} form`).exists()).toBe(false)
  expect(wrapper.get(`${FOOD} [role="status"]`).text()).toBe('Saved.')
  focused(`${FOOD} [data-focus="change"]`)
  expect(wrapper.findAll('button').find((item) => item.attributes('aria-label') === 'Change Food, July 2027')).toBeDefined()
})

it.each([
  ['', 'amount_missing', 'amount', 'Enter an amount.'],
  ['12.345', 'amount_invalid', 'amount', 'Enter an amount from $0 to $999,999.99'],
  ['-5', 'amount_invalid', 'amount', 'no minus sign'],
  ['1,000,000.00', 'amount_invalid', 'amount', 'no more than two decimal places'],
  ['12abc', 'amount_invalid', 'amount', 'Enter an amount from'],
  ['5', 'description_too_long', 'description', 'Use 200 characters or fewer'],
])('E3: refusing %j shows the reason beside %s, linked to it, and keeps what was typed', async (typed, code, field, reason) => {
  answers[putFood] = refusal(code)
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue(typed)
  await wrapper.get(`${FOOD}-description`).setValue(code === 'description_too_long' ? 'x'.repeat(201) : 'Kept words')
  await press('Save Food, July 2027')
  const input = wrapper.get(`${FOOD}-${field}`)
  focused(`${FOOD}-${field}`)
  expect(input.attributes('aria-invalid')).toBe('true')
  expect(wrapper.get(`#${input.attributes('aria-describedby')}`).text()).toContain(reason)
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe(typed)
  expect(wrapper.get(`${FOOD}-description`).element.value).toBe(code === 'description_too_long' ? 'x'.repeat(201) : 'Kept words')
  expect(wrapper.get(`${FOOD} [role="alert"]`).text()).toBe('Nothing was saved. Fix the field marked below.')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
})

it('E3: Cancel discards what was typed, and typed text stays while saving fails', async () => {
  answers[putFood] = refusal('amount_invalid')
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('abc')
  await press('Cancel editing Food, July 2027')
  focused(`${FOOD} [data-focus="change"]`)
  expect(wrapper.find(`${FOOD} form`).exists()).toBe(false)
  await press('Enter Food, July 2027')
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe('')
})

it('E5: a failed save says so without any name, amount or description, and keeps what was typed', async () => {
  answers[putFood] = () => json({ detail: 'Food 76543.21 Sam Sample' }, 500)
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('76543.21')
  await wrapper.get(`${FOOD}-description`).setValue('Sam Sample dentist')
  await press('Save Food, July 2027')
  const message = wrapper.get(`${FOOD} [role="alert"]`).text()
  expect(message).toBe("This total wasn't saved this time. What you typed is still here.")
  focused(`${FOOD} [role="alert"]`)
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe('76543.21')
  expect(wrapper.get(`${FOOD}-description`).element.value).toBe('Sam Sample dentist')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
})

it('E5: when the month changed, reloads, says nothing was saved and keeps what was typed', async () => {
  answers[putFood] = refusal('month_not_offered', 404)
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('10')
  answers[open] = () => json({ ...empty(), month: '2027-08' })
  await press('Save Food, July 2027')
  expect(wrapper.text()).toContain('August 2027')
  expect(wrapper.get(`${FOOD} [role="alert"]`).text()).toContain('Nothing was saved')
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe('10')
})

it('E5: when spending cannot be loaded, says so and shows no amounts or Nothing entered, then loads on Try again', async () => {
  answers[open] = () => json({}, 500)
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
  expect(wrapper.text()).not.toContain('Nothing entered')
  expect(wrapper.text()).not.toContain('$')
  expect(wrapper.findAll('h3')).toHaveLength(0)
  answers[open] = () => json(empty())
  await press('Try again')
  expect(wrapper.findAll('h3')).toHaveLength(9)
  expect(wrapper.text()).not.toContain("We couldn't load spending.")
})

it('E5: an answer that is not spending counts as not loaded', async () => {
  answers[open] = () => json({ month: '2027-07', categories: [{ id: 'x', name: 'Food', total: null }] })
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
  expect(wrapper.text()).not.toContain('Nothing entered')
})

it('E5: an expired session on load or save asks to sign in again and keeps nothing typed', async () => {
  answers[putFood] = () => json({ detail: 'session_expired' }, 401)
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('76543.21')
  await press('Save Food, July 2027')
  expect(wrapper.emitted('session-error')).toEqual([[{ status: 401 }]])
  expect(wrapper.html()).not.toContain('76543.21')
  expect(wrapper.findAll('h3')).toHaveLength(0)
  wrapper.unmount()
  answers[open] = () => json({}, 401)
  await show()
  expect(wrapper.emitted('session-error')).toEqual([[{ status: 401 }]])
  expect(wrapper.text()).not.toContain('Nothing entered')
  expect(wrapper.text()).not.toContain("We couldn't load")
})

it('E5: the longest name and amount wrap instead of scrolling sideways', async () => {
  const name = 'W'.repeat(100)
  const answer = empty()
  answer.categories[0] = { id: idOf('Housing'), name, total: { amount: '999999.99', description: 'd'.repeat(200) } }
  answers[open] = () => json(answer)
  await show()
  const card = wrapper.get(`#spending-${idOf('Housing')}`)
  expect(card.get('h3').classes()).toContain('[overflow-wrap:anywhere]')
  expect(card.get('dd:last-of-type').classes()).toContain('[overflow-wrap:anywhere]')
  expect(card.text()).toContain('$999,999.99')
  expect(wrapper.classes()).toContain('min-w-0')
})

it('does not save twice when saving is pressed twice quickly', async () => {
  let release
  answers[putFood] = () => new Promise((resolve) => { release = () => resolve(json(withFood({ amount: '5.00', description: null }))) })
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('5')
  await press('Save Food, July 2027')
  await press('Save Food, July 2027')
  expect(requests.filter(({ request }) => request === putFood)).toHaveLength(1)
  release()
  await flushPromises()
  expect(wrapper.get(FOOD).text()).toContain('$5.00')
})
