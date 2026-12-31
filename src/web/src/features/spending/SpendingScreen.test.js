import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import SpendingScreen from './SpendingScreen.vue'

const NAMES = ['Housing', 'Food', 'Transportation', 'Household costs', 'Clothing', 'Health', 'Personal care', 'Recreation', 'Other']
const idOf = (name) => `00000000-0000-4000-8000-${String(NAMES.indexOf(name) + 1).padStart(12, '0')}`
const payOf = (adults = [{ role: 'owner', name: 'Alex', state: 'not_entered', pays: [] }], total = '0.00') => ({
  month_over: false, pay_error: false, adults, arrived_total: total, left: null, not_shown: [],
})
const empty = () => ({
  month: '2027-07',
  ...payOf(),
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
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)').map((heading) => heading.text())).toEqual(NAMES)
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)')).toHaveLength(9)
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

it('keeps focus on the invalid field and brings its message into view', async () => {
  const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
  try {
    answers[putFood] = refusal('amount_invalid')
    await show()
    await press('Enter Food, July 2027')
    await wrapper.get(`${FOOD}-amount`).setValue('-5')
    await press('Save Food, July 2027')
    focused(`${FOOD}-amount`)
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest' })
    expect(scroll.mock.instances).toContain(wrapper.get(`${FOOD}-amount-error`).element)
  } finally {
    scroll.mockRestore()
  }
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
  expect(wrapper.findAll('h3:not(#spending-left-title)')).toHaveLength(0)
  expect(leftText()).toBe("Pay and spending can't be loaded.")
  answers[open] = () => json(empty())
  await press('Try again')
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)')).toHaveLength(9)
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
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)')).toHaveLength(9)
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

const deleteFood = `DELETE /api/spending/2027-07/totals/${idOf('Food')}`
const saved = () => withFood({ amount: '1150.00', description: 'Includes a birthday dinner' })

it('S3 E1: Delete asks first, then confirming deletes only Food, with focus kept on the page', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = () => json(empty())
  await show()
  expect(wrapper.findAll('button').filter((item) => item.attributes('aria-label')?.startsWith('Delete '))).toHaveLength(1)
  await press('Delete Food, July 2027')
  expect(requests.map((item) => item.request)).toEqual([open])
  expect(wrapper.get(FOOD).text()).toContain("Delete the total for Food, July 2027? This can't be undone.")
  expect(wrapper.get(FOOD).text()).toContain('$1,150.00')
  await press('Confirm delete Food, July 2027')
  expect(requests.at(-1)).toMatchObject({ request: deleteFood, headers: { 'X-CSRF-Token': 'csrf-token' } })
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
  expect(wrapper.get(FOOD).text()).not.toContain('$1,150.00')
  expect(wrapper.get(`${FOOD} [role="status"]`).text()).toBe('Deleted the total for Food, July 2027.')
  expect(wrapper.text().match(/Nothing entered/g)).toHaveLength(9)
  // The Delete button is gone with the total; focus lands on the button that replaced it.
  focused(`${FOOD} [data-focus="change"]`)
  expect(wrapper.findAll('button').some((item) => item.attributes('aria-label')?.startsWith('Delete '))).toBe(false)
})

it('S3 E2/N2: cancelling changes nothing and returns focus to Delete for Food', async () => {
  answers[open] = () => json(saved())
  await show()
  await press('Delete Food, July 2027')
  // Focus moves into the confirmation, to the safe choice.
  focused(`${FOOD} [data-focus="confirm-cancel"]`)
  expect(wrapper.get(`${FOOD} [data-focus="confirm-cancel"]`).attributes('aria-label')).toBe('Cancel deleting Food, July 2027')
  await press('Cancel deleting Food, July 2027')
  expect(requests.map((item) => item.request)).toEqual([open])
  expect(wrapper.get(FOOD).text()).toContain('$1,150.00')
  expect(wrapper.text()).not.toContain("This can't be undone")
  focused(`${FOOD} [data-focus="delete"]`)
  expect(wrapper.get(`${FOOD} [data-focus="delete"]`).attributes('aria-label')).toBe('Delete Food, July 2027')
})

it('S3 N2: the confirmation is a labelled group of real buttons, in order, each naming its category', async () => {
  answers[open] = () => json(saved())
  await show()
  await press('Delete Food, July 2027')
  const buttons = wrapper.findAll(`${FOOD} button`)
  expect(buttons.map((item) => item.attributes('aria-label'))).toEqual(['Confirm delete Food, July 2027', 'Cancel deleting Food, July 2027'])
  expect(buttons.every((item) => item.element.tagName === 'BUTTON' && item.attributes('tabindex') === undefined)).toBe(true)
  const group = wrapper.get(`${FOOD} [role="group"]`)
  expect(group.attributes('aria-labelledby')).toBe(`spending-${idOf('Food')}-confirm-title`)
  expect(wrapper.get(`#spending-${idOf('Food')}-confirm-title`).text()).toContain('Food, July 2027')
})

it('S3 E3: a total someone else already deleted ends as Nothing entered with no error', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = () => json(empty())
  await show()
  await press('Delete Food, July 2027')
  await press('Confirm delete Food, July 2027')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
  expect(wrapper.find(`${FOOD} [role="alert"]`).exists()).toBe(false)
})

it('S3 E4: a failed delete says so, keeps $1,150.00, repeats no private text, and can be tried again', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = () => json({ detail: 'Food 1150.00 Sam Sample' }, 500)
  await show()
  await press('Delete Food, July 2027')
  await press('Confirm delete Food, July 2027')
  expect(wrapper.get(`${FOOD} [role="alert"]`).text()).toBe("This total wasn't deleted this time. It is still saved.")
  focused(`${FOOD} [role="alert"]`)
  expect(wrapper.get(FOOD).text()).toContain('$1,150.00')
  expect(wrapper.html()).not.toContain('Sam Sample')
  answers[deleteFood] = () => json(empty())
  await press('Delete Food, July 2027')
  await press('Confirm delete Food, July 2027')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
  expect(wrapper.find(`${FOOD} [role="alert"]`).exists()).toBe(false)
})

it('S3 E4: when the month changed, reloads and says nothing was deleted', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = refusal('month_not_offered', 404)
  await show()
  await press('Delete Food, July 2027')
  answers[open] = () => json({ ...empty(), month: '2027-08' })
  await press('Confirm delete Food, July 2027')
  expect(wrapper.text()).toContain('August 2027')
  expect(wrapper.get(`${FOOD} [role="alert"]`).text()).toBe('Nothing was deleted, because the month or category changed.')
})

it('S3 E5: an expired session asks to sign in again and shows no totals', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = () => json({ detail: 'session_expired' }, 401)
  await show()
  await press('Delete Food, July 2027')
  await press('Confirm delete Food, July 2027')
  expect(wrapper.emitted('session-error')).toEqual([[{ status: 401 }]])
  expect(wrapper.html()).not.toContain('1,150.00')
  expect(wrapper.findAll('h3')).toHaveLength(0)
})

it('S3: a confirmation asks about one category, and what was typed elsewhere stays', async () => {
  const both = saved()
  both.categories[0].total = { amount: '900.00', description: null }
  answers[open] = () => json(both)
  answers[deleteFood] = () => json({ ...both, categories: both.categories.map((item) => (item.name === 'Food' ? { ...item, total: null } : item)) })
  await show()
  await press('Change Housing, July 2027')
  await wrapper.get(`#spending-${idOf('Housing')}-amount`).setValue('950')
  await press('Delete Food, July 2027')
  expect(wrapper.text().match(/This can't be undone/g)).toHaveLength(1)
  await press('Confirm delete Food, July 2027')
  expect(wrapper.get(`#spending-${idOf('Housing')}-amount`).element.value).toBe('950')
  expect(wrapper.get(`#spending-${idOf('Housing')}`).text()).not.toContain('Nothing entered')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
})

it('S3: a second quick click on Confirm sends one delete, and a category with a form open has no Delete', async () => {
  answers[open] = () => json(saved())
  answers[deleteFood] = () => json(empty())
  await show()
  await press('Change Food, July 2027')
  expect(wrapper.findAll('button').some((item) => item.attributes('aria-label')?.startsWith('Delete '))).toBe(false)
  await press('Cancel editing Food, July 2027')
  await press('Delete Food, July 2027')
  const confirm = wrapper.findAll('button').find((item) => item.attributes('aria-label') === 'Confirm delete Food, July 2027')
  await confirm.trigger('click')
  await confirm.trigger('click')
  await flushPromises()
  expect(requests.filter((item) => item.request === deleteFood)).toHaveLength(1)
})

it('S3: a confirmation closes when a new answer shows its total is gone, and does not come back', async () => {
  const both = saved()
  both.categories[0].total = { amount: '900.00', description: null }
  const deleteHousing = `DELETE /api/spending/2027-07/totals/${idOf('Housing')}`
  answers[open] = () => json(both)
  answers[deleteHousing] = refusal('month_not_offered', 404)
  await show()
  await press('Delete Food, July 2027')
  expect(wrapper.get(FOOD).text()).toContain("This can't be undone")
  await press('Delete Housing, July 2027')
  // Someone else deleted Food; the reload after Housing's refusal shows nothing saved.
  answers[open] = () => json(empty())
  await press('Confirm delete Housing, July 2027')
  expect(wrapper.get(FOOD).text()).toContain('Nothing entered')
  expect(wrapper.text()).not.toContain("This can't be undone")
  expect(wrapper.findAll('button').some((item) => item.attributes('aria-label')?.startsWith('Confirm delete'))).toBe(false)
})

// Story 4: the pay that arrived
const NOV = {
  month: '2026-11',
  month_over: true,
  pay_error: false,
  arrived_total: '7500.00',
  adults: [
    { role: 'owner', name: 'Alex', state: 'estimated', pays: [
      { payday: '2026-11-06', arrived: true, amount: '2150.00' },
      { payday: '2026-11-20', arrived: true, amount: '2150.00' },
    ] },
    { role: 'other_adult', name: 'Sam', state: 'estimated', pays: [{ payday: '2026-11-15', arrived: true, amount: '3200.00' }] },
  ],
}
const november = () => ({ ...empty(), ...NOV })
const paySection = () => wrapper.get('[aria-labelledby="spending-pay-title"]')

it('S4 E1: lists each adult with each pay marked arrived, and counts $7,500.00 before anything comes off', async () => {
  answers[open] = () => json(november())
  await show()
  const text = paySection().text()
  expect(text).toContain('Alex')
  expect(text).toContain('November 6: $2,150.00, arrived')
  expect(text).toContain('November 20: $2,150.00, arrived')
  expect(text).toContain('Sam')
  expect(text).toContain('November 15: $3,200.00, arrived')
  expect(text).toContain('Pay that arrived: $7,500.00, before anything comes off.')
  expect(text).not.toContain("isn't over")
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)')).toHaveLength(9)
})

it('S4 E2: a pay that has not arrived is listed as not arrived, and the page says the month is not over', async () => {
  const answer = november()
  answer.month_over = false
  answer.arrived_total = '4300.00'
  answer.adults[1].pays = [{ payday: '2026-11-30', arrived: false, amount: '3200.00' }]
  answers[open] = () => json(answer)
  await show()
  expect(paySection().text()).toContain('November 30: $3,200.00, not arrived')
  expect(paySection().text()).toContain('$4,300.00')
  expect(paySection().text()).toContain("This month isn't over.")
})

it('S4 E3: names each adult with no pay to count and why, and counts nothing for them', async () => {
  const answer = november()
  answer.arrived_total = '0.00'
  answer.adults = [
    { role: 'owner', name: 'Alex', state: 'not_entered', pays: [] },
    { role: 'other_adult', name: 'Sam', state: 'no_salary', pays: [] },
  ]
  answers[open] = () => json(answer)
  await show()
  expect(paySection().text()).toContain("Alex: pay isn't entered for 2026.")
  expect(paySection().text()).toContain('Sam: no salary this year.')
  expect(paySection().text()).toContain('$0.00')
  answer.adults[0].state = 'out_of_range'
  wrapper.unmount()
  await show()
  expect(paySection().text()).toContain("Alex: pay can't be estimated because of age.")
})

it('S4 E3: two adults with the same name are told apart by role', async () => {
  const answer = november()
  answer.adults[1].name = 'alex'
  answers[open] = () => json(answer)
  await show()
  expect(paySection().text()).toContain('(owner)')
  expect(paySection().text()).toContain('(other adult)')
})

it('S4 E4: an old pay answer that arrives after another person signs in is dropped, and nobody is signed out', async () => {
  let release
  let asked = 0
  answers[open] = () => (++asked === 1
    ? new Promise((resolve) => { release = () => resolve(json(november())) })
    : json({ ...empty(), adults: [{ role: 'owner', name: 'Lee', state: 'not_entered', pays: [] }] }))
  await show()
  await wrapper.setProps({ session: { csrf_token: 'lee-token' } })
  await flushPromises()
  release()
  await flushPromises()
  expect(wrapper.text()).toContain('Lee')
  expect(wrapper.text()).not.toContain('Alex')
  expect(wrapper.text()).not.toContain('$7,500.00')
  expect(wrapper.emitted('session-error')).toBeUndefined()
})

it('S4 E5: pay that cannot be loaded says so in an alert and shows no adult as having no pay', async () => {
  answers[open] = () => json({ ...empty(), pay_error: true, adults: null, arrived_total: null })
  await show()
  expect(paySection().get('[role="alert"]').text()).toBe("Pay can't be loaded.")
  expect(paySection().text()).not.toContain("isn't entered")
  expect(paySection().text()).not.toContain('$')
  expect(wrapper.findAll('h3:not(#spending-pay-title):not(#spending-left-title)')).toHaveLength(9)
})

it('S4: an answer with pay missing or mixed up counts as not loaded', async () => {
  const { adults, ...without } = empty()
  answers[open] = () => json(without)
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
  wrapper.unmount()
  answers[open] = () => json({ ...empty(), pay_error: true })
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
})

it('S4 N2: every adult and pay has its name and state in text, nothing is shown by position alone, and long names wrap', async () => {
  const answer = november()
  answer.adults[0].name = 'A'.repeat(200)
  answers[open] = () => json(answer)
  await show()
  const items = paySection().findAll('li')
  expect(items.length).toBeGreaterThan(0)
  for (const item of items.filter((entry) => entry.text().includes('$'))) expect(item.text()).toMatch(/(not )?arrived$/)
  expect(paySection().html()).toContain('overflow-wrap:anywhere')
})

it('S4 N1: a month answer replaces the pay with that month\'s pay', async () => {
  answers['GET /api/spending/2027-06'] = () => json({ ...earlier('2027-06'), ...payOf([{ role: 'owner', name: 'Alex', state: 'estimated', pays: [{ payday: '2027-06-05', arrived: true, amount: '100.00' }] }], '100.00'), month_over: true })
  await show()
  await wrapper.get('#spending-month').setValue('06')
  await flushPromises()
  expect(paySection().text()).toContain('June 5: $100.00, arrived')
  expect(paySection().text()).toContain('June 2027')
})

it('S4 E3: an adult with no name is called by role, and an estimated adult with no pay in the month says so', async () => {
  const answer = november()
  answer.arrived_total = '0.00'
  answer.adults = [
    { role: 'owner', name: null, state: 'estimated', pays: [] },
    { role: 'other_adult', name: 'Sam', state: 'estimated', pays: [] },
  ]
  answers[open] = () => json(answer)
  await show()
  const text = paySection().text()
  expect(text).not.toContain('null')
  expect(text).toContain('The owner: no pay in November 2026.')
  expect(text).toContain('Sam: no pay in November 2026.')
  expect(text).toContain('$0.00')
  expect(text).not.toContain("isn't entered")
})

it('S4: two pays on one payday are both listed', async () => {
  const answer = november()
  answer.arrived_total = '4300.00'
  answer.adults = [{ role: 'owner', name: 'Alex', state: 'estimated', pays: [
    { payday: '2026-11-06', arrived: true, amount: '2150.00' },
    { payday: '2026-11-06', arrived: true, amount: '2150.00' },
  ] }]
  answers[open] = () => json(answer)
  const warn = vi.spyOn(console, 'warn')
  await show()
  expect(paySection().text().match(/November 6: \$2,150\.00, arrived/g)).toHaveLength(2)
  expect(warn).not.toHaveBeenCalled()
  warn.mockRestore()
})

it('S3/S4: a save keeps its new total on screen when the answer says pay could not be loaded', async () => {
  const answer = withFood({ amount: '321.00', description: null })
  answer.pay_error = true
  answer.adults = null
  answer.arrived_total = null
  answers[putFood] = () => json(answer)
  await show()
  await press('Enter Food, July 2027')
  await wrapper.get(`${FOOD}-amount`).setValue('321.00')
  await press('Save Food, July 2027')
  expect(wrapper.get(FOOD).text()).toContain('$321.00')
  expect(wrapper.text()).not.toContain("This total wasn't saved")
  expect(paySection().text()).toContain("Pay can't be loaded.")
})

// What's left (story 5)
const ALEX = { role: 'owner', name: 'Alex', state: 'estimated', pays: [] }
const finished = (left, { total = '7500.00', adults = [ALEX], over = true, full = true, notShown = [] } = {}) => {
  const answer = { ...empty(), ...payOf(adults, total), month_over: over, left, not_shown: notShown }
  if (full) answer.categories.forEach((category) => { category.total = { amount: '1.00', description: null } })
  return answer
}
const leftText = () => wrapper.get('[data-left]').text()

it('left E1: says what is left in a status area', async () => {
  answers[open] = () => json(finished({ amount: '3310.00', over: false }))
  await show()
  expect(leftText()).toBe("What's left: $3,310.00")
  expect(wrapper.get('[data-left]').attributes('role')).toBe('status')
})

it('left E2: an overspend says how much more, never $0 or a minus sign; exactly zero is left', async () => {
  answers[open] = () => json(finished({ amount: '350.00', over: true }))
  await show()
  expect(leftText()).toBe('You spent $350.00 more than your pay before anything comes off')
  expect(leftText()).not.toContain('-')
  wrapper.unmount()
  answers[open] = () => json(finished({ amount: '0.00', over: false }))
  await show()
  expect(leftText()).toBe("What's left: $0.00")
})

it('left E3: everyone with no salary still shows the overspend', async () => {
  const sam = { ...ALEX, role: 'other_adult', name: 'Sam', state: 'no_salary' }
  answers[open] = () => json(finished({ amount: '400.00', over: true }, { total: '0.00', adults: [{ ...ALEX, state: 'no_salary' }, sam] }))
  await show()
  expect(leftText()).toBe('You spent $400.00 more than your pay before anything comes off')
})

it('left E4: always says what is not counted and that pay is a full-year estimate', async () => {
  await show()
  expect(wrapper.text()).toContain("Only pay from a salary counts as income for now, so what's left can be too low.")
  expect(wrapper.text()).toContain('Pay is an estimate for a full year, so what\'s left can be too high if other amounts come off or if a job started or ended partway through the year.')
})

it('left E5: without reasons it only says it cannot be worked out yet', async () => {
  answers[open] = () => json(finished(null, { over: false, full: false, adults: [{ ...ALEX, state: 'not_entered' }] }))
  await show()
  expect(leftText()).toBe("We can't work out what's left yet.")
})

it('left: an amount for a month that is not over is refused', async () => {
  answers[open] = () => json(finished({ amount: '5.00', over: false }, { over: false }))
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
  expect(wrapper.text()).not.toContain('$5.00')
})

it('left E5: pay that cannot be loaded says so, with no amount and no adult without pay', async () => {
  answers[open] = () => json({ ...empty(), month_over: true, pay_error: true, adults: null, arrived_total: null, left: null })
  await show()
  expect(leftText()).toBe("Pay and spending can't be loaded.")
  expect(wrapper.text()).not.toContain('no salary')
  expect(wrapper.text()).not.toContain("pay isn't entered")
})

it('left E5: spending that cannot be loaded shows no amount', async () => {
  answers[open] = () => json({ detail: 'x' }, 500)
  await show()
  expect(leftText()).toBe("Pay and spending can't be loaded.")
  expect(wrapper.text()).toContain("We couldn't load spending.")
  expect(wrapper.text()).not.toContain('$')
})

it('left N2: a long amount wraps instead of scrolling sideways', async () => {
  answers[open] = () => json(finished({ amount: '999999999.00', over: true }))
  await show()
  expect(wrapper.get('[data-left]').classes()).toContain('[overflow-wrap:anywhere]')
  expect(leftText()).toContain('$999,999,999.00')
})

it('left: an answer with a negative or contradictory amount is refused', async () => {
  answers[open] = () => json(finished({ amount: '-5.00', over: true }))
  await show()
  expect(leftText()).toBe("Pay and spending can't be loaded.")
  expect(wrapper.text()).toContain("We couldn't load spending.")
  expect(wrapper.text()).not.toContain('$')
})

// Why what's left isn't shown (story 6)
const SAM = { role: 'other_adult', name: 'Sam', state: 'not_entered', pays: [] }
const shown = (notShown, options = {}) => {
  answers[open] = () => json(finished(null, { full: false, notShown, ...options }))
  return show()
}
const items = () => wrapper.get('[data-left]').findAll('li').map((item) => item.text())

it('not shown: with no reasons given (month not over, a category empty) it only says it cannot be worked out yet, with no list', async () => {
  answers[open] = () => json(finished(null, { over: false, full: false, adults: [ALEX], notShown: [] }))
  await show()
  expect(leftText()).toBe("We can't work out what's left yet.")
  expect(wrapper.get('[data-left]').findAll('li')).toHaveLength(0)
})

it('not shown E1: no spending entered says so and shows no amount', async () => {
  await shown([{ reason: 'no_spending', role: null }], { adults: [ALEX] })
  expect(wrapper.get('[data-left] p').text()).toBe("What's left isn't shown.")
  expect(items()).toEqual(['No spending is entered for July 2027 yet.'])
  expect(leftText()).not.toContain('$')
})

it('not shown E2: a year with no pay rules says so, and a total can still be typed', async () => {
  await shown([{ reason: 'no_rules', role: null }], { adults: [{ ...ALEX, state: 'not_entered' }] })
  expect(items()).toEqual(['2027 has no pay rules.'])
  expect(wrapper.find(FOOD).exists()).toBe(true)
  await press('Enter Food, July 2027')
  expect(wrapper.get(FOOD).find('form').exists()).toBe(true)
})

it.each([
  ['not_entered', "Alex: pay isn't entered for 2027."],
  ['out_of_range', "Alex: pay can't be estimated because of age."],
])('not shown E3: %s names Alex and the reason', async (reason, sentence) => {
  await shown([{ reason, role: 'owner' }], { adults: [{ ...ALEX, state: reason }] })
  expect(items()).toEqual([sentence])
  expect(wrapper.get('[data-left] bdi').text()).toBe('Alex')
})

it('not shown E4: two reasons are both listed, in a status area, with nothing scrolling sideways', async () => {
  await shown([{ reason: 'not_entered', role: 'owner' }, { reason: 'out_of_range', role: 'other_adult' }, { reason: 'no_spending', role: null }],
    { adults: [{ ...ALEX, state: 'not_entered' }, { ...SAM, state: 'out_of_range' }] })
  expect(items()).toEqual([
    "Alex: pay isn't entered for 2027.",
    "Sam: pay can't be estimated because of age.",
    'No spending is entered for July 2027 yet.',
  ])
  const status = wrapper.get('[data-left]')
  expect(status.attributes('role')).toBe('status')
  expect(status.classes()).toContain('[overflow-wrap:anywhere]')
  expect(status.find('ul').classes()).toContain('min-w-0')
})

it('not shown: an unnamed adult is called by their role, not by nothing', async () => {
  await shown([{ reason: 'not_entered', role: 'owner' }], { adults: [{ ...ALEX, name: null, state: 'not_entered' }] })
  expect(items()[0]).toMatch(/^[A-Z][^:]*: pay isn't entered for 2027\.$/)
})

it.each([
  ['an unknown reason', [{ reason: 'nope', role: null }]],
  ['a reason that needs a role, without one', [{ reason: 'not_entered', role: null }]],
  ['a role on a reason that has none', [{ reason: 'no_spending', role: 'owner' }]],
  ['a role with no adult', [{ reason: 'not_entered', role: 'other_adult' }]],
  ['not a list', 'no_spending'],
])('not shown: refuses %s', async (_, notShown) => {
  await shown(notShown)
  expect(wrapper.text()).toContain("We couldn't load spending.")
})

it('not shown: refuses reasons beside an amount', async () => {
  answers[open] = () => json(finished({ amount: '5.00', over: false }, { notShown: [{ reason: 'no_spending', role: null }] }))
  await show()
  expect(wrapper.text()).toContain("We couldn't load spending.")
})

it('not shown: a name that looks like markup is text, not markup', async () => {
  await shown([{ reason: 'not_entered', role: 'owner' }], { adults: [{ ...ALEX, name: '<b>Al</b>', state: 'not_entered' }] })
  expect(wrapper.get('[data-left]').find('b').exists()).toBe(false)
  expect(items()[0]).toContain('<b>Al</b>')
})
