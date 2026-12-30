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

const earlier = (month) => ({ ...empty(), month })
const options = (id) => wrapper.findAll(`#${id} option`).map((option) => option.element.value)

it('E1: offers January 2000 to the current month, and nothing later', async () => {
  await show()
  expect(wrapper.get('label[for="spending-year"]').text()).toBe('Year')
  expect(wrapper.get('label[for="spending-month"]').text()).toBe('Month')
  const years = options('spending-year')
  expect(years[0]).toBe('2027')
  expect(years.at(-1)).toBe('2000')
  expect(years).toHaveLength(28)
  expect(wrapper.get('#spending-year').element.value).toBe('2027')
  expect(options('spending-month')).toEqual(['01', '02', '03', '04', '05', '06', '07'])
  expect(wrapper.get('#spending-month').element.value).toBe('07')
  expect(wrapper.findAll('#spending-month option').at(-1).text()).toBe('July')
})

it('E1: an earlier year offers all twelve months, and going back to this year keeps no later month', async () => {
  answers['GET /api/spending/2026-07'] = () => json(earlier('2026-07'))
  answers['GET /api/spending/2027-07'] = () => json(empty())
  answers['GET /api/spending/2026-12'] = () => json(earlier('2026-12'))
  await show()
  await wrapper.get('#spending-year').setValue('2026')
  await flushPromises()
  expect(options('spending-month')).toHaveLength(12)
  await wrapper.get('#spending-month').setValue('12')
  await flushPromises()
  expect(wrapper.text()).toContain('December 2026')
  answers['GET /api/spending/2027-07'] = () => json(empty())
  await wrapper.get('#spending-year').setValue('2027')
  await flushPromises()
  // December of this year isn't offered, so the newest month is shown.
  expect(requests.at(-1).request).toBe('GET /api/spending/2027-07')
  expect(wrapper.get('#spending-month').element.value).toBe('07')
})

it('E2: choosing an earlier month shows its own totals, and a save goes to that month only', async () => {
  const putJune = `PUT /api/spending/2027-06/totals/${idOf('Food')}`
  answers['GET /api/spending/2027-06'] = () => json(earlier('2027-06'))
  answers[putJune] = () => json({ ...withFood({ amount: '2100.00', description: null }), month: '2027-06' })
  answers[open] = () => json(withFood({ amount: '2400.00', description: null }))
  await show()
  expect(wrapper.get(FOOD).text()).toContain('$2,400.00')
  await wrapper.get('#spending-month').setValue('06')
  await flushPromises()
  expect(wrapper.text()).toContain('June 2027')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
  expect(wrapper.findAll('h3')).toHaveLength(9)
  expect(wrapper.text().match(/Nothing entered/g)).toHaveLength(9)
  await press('Enter Food, June 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('2,100.00')
  await wrapper.get(`${FOOD} form`).trigger('submit')
  await flushPromises()
  expect(requests.at(-1).request).toBe(putJune)
  expect(wrapper.get(FOOD).text()).toContain('$2,100.00')
})

it('E2: opening an earlier month never posts or saves anything', async () => {
  answers['GET /api/spending/2027-06'] = () => json(earlier('2027-06'))
  await show()
  await wrapper.get('#spending-month').setValue('06')
  await flushPromises()
  expect(requests.map(({ request }) => request)).toEqual([open, 'GET /api/spending/2027-06'])
  expect(requests[1].headers['X-CSRF-Token']).toBeUndefined()
})

it('E3: while a form is open the choices are off and the page says why; Cancel turns them on', async () => {
  await show()
  expect(wrapper.find('#spending-month-note').exists()).toBe(false)
  await press('Enter Food, July 2027')
  expect(wrapper.get('#spending-year').attributes('disabled')).toBeDefined()
  expect(wrapper.get('#spending-month').attributes('disabled')).toBeDefined()
  expect(wrapper.get('#spending-month-note').text()).toBe("Save or cancel what you're typing to change the month.")
  expect(wrapper.get('#spending-month').attributes('aria-describedby')).toBe('spending-month-note')
  await press('Cancel editing Food, July 2027')
  expect(wrapper.get('#spending-month').attributes('disabled')).toBeUndefined()
  expect(wrapper.find('#spending-month-note').exists()).toBe(false)
})

it('E3: a month change while typing is ignored, so what was typed stays', async () => {
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('12')
  wrapper.get('#spending-month').element.value = '03'
  await wrapper.get('#spending-month').trigger('change')
  await flushPromises()
  expect(requests).toHaveLength(1)
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe('12')
  expect(wrapper.text()).toContain('July 2027')
})

it('E5: the choices are labelled, keep focus, and the page does not scroll sideways', async () => {
  answers['GET /api/spending/2027-06'] = () => json(earlier('2027-06'))
  await show()
  const month = wrapper.get('#spending-month')
  month.element.focus()
  await month.setValue('06')
  await flushPromises()
  expect(document.activeElement).toBe(wrapper.get('#spending-month').element)
  expect(wrapper.get('#spending-month').element.labels[0].textContent).toBe('Month')
  expect(wrapper.get('#spending-year').element.labels[0].textContent).toBe('Year')
  expect(wrapper.get('[data-month-picker]').classes()).toEqual(expect.arrayContaining(['flex-wrap', 'min-w-0']))
  expect(wrapper.classes()).toContain('min-w-0')
})

it('a month that cannot be opened keeps the month shown, says so, and puts the choice back', async () => {
  answers['GET /api/spending/2027-06'] = () => json({ detail: 'month_not_offered' }, 404)
  answers[open] = () => json(withFood({ amount: '5.00', description: null }))
  await show()
  const month = wrapper.get('#spending-month')
  month.element.focus()
  await month.setValue('06')
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toBe("We couldn't open that month. The month shown hasn't changed.")
  expect(wrapper.text()).toContain('July 2027')
  expect(wrapper.get(FOOD).text()).toContain('$5.00')
  expect(wrapper.get('#spending-month').element.value).toBe('07')
  expect(document.activeElement).toBe(wrapper.get('#spending-month').element)
})

it('a month answer that arrives after the session changed is ignored', async () => {
  let release
  answers['GET /api/spending/2027-06'] = () => new Promise((resolve) => { release = () => resolve(json(earlier('2027-06'))) })
  await show()
  await wrapper.get('#spending-month').setValue('06')
  await wrapper.setProps({ session: { csrf_token: 'other-token' } })
  await flushPromises()
  release()
  await flushPromises()
  expect(wrapper.text()).toContain('July 2027')
  expect(wrapper.text()).not.toContain('June 2027')
})

it('a second month change while one is loading is ignored', async () => {
  let release
  answers['GET /api/spending/2027-06'] = () => new Promise((resolve) => { release = () => resolve(json(earlier('2027-06'))) })
  await show()
  await wrapper.get('#spending-month').setValue('06')
  await wrapper.get('#spending-month').setValue('05')
  expect(requests.filter(({ request }) => request.startsWith('GET'))).toHaveLength(1)
  release()
  await flushPromises()
  expect(wrapper.text()).toContain('June 2027')
})

it('E5: a save in an earlier month refused with 404 shows the current month, says nothing was saved and keeps what was typed', async () => {
  const putJune = `PUT /api/spending/2027-06/totals/${idOf('Food')}`
  answers['GET /api/spending/2027-06'] = () => json(earlier('2027-06'))
  answers[putJune] = refusal('month_not_offered', 404)
  await show()
  await wrapper.get('#spending-month').setValue('06')
  await flushPromises()
  await press('Enter Food, June 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('10')
  await press('Save Food, June 2027')
  expect(requests.at(-1).request).toBe(open)
  expect(wrapper.text()).toContain('July 2027')
  expect(wrapper.text()).not.toContain('June 2027')
  expect(wrapper.get(`${FOOD} [role="alert"]`).text()).toContain('Nothing was saved')
  expect(wrapper.get(`${FOOD}-amount`).element.value).toBe('10')
})
