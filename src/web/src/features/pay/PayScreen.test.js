import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import PayScreen from './PayScreen.vue'

const owner = { role: 'owner', id: null, name: null, age_note: 'unknown', pay: null, estimate: null }
const sam = { role: 'other_adult', id: '0b9f1c52-6d3e-4a87-9c14-2f5e8d7a6b30', name: 'Sam Sample', age_note: null, pay: null, estimate: null }
const noSalary = { no_salary: true }
const salary = { no_salary: false, salary: '65000.00', schedule: 'two_weeks', payday: '2027-01-08', days: [] }
const estimate = {
  count: 2,
  pays: [
    { payday: '2027-01-08', arrived: true, full: '2500.00' },
    { payday: '2027-01-22', arrived: false, full: '2500.00' },
  ],
  months: Array.from({ length: 12 }, (_, index) => ({ month: index + 1, full: index === 0 ? '5000.00' : '0.00' })),
  year_total: { full: '5000.00' },
}

const page = (adults = [owner, sam], year = 2027) => ({ year, years: [2026, 2027], has_rules: true, adults })
const json = (data, status = 200) => new Response(JSON.stringify(data), { status })
const refusal = (code, status = 422) => () => json({ detail: code }, status)
const OWNER = '#pay-owner'
const OTHER = '#pay-other_adult'
const get = 'GET /api/pay'
const reload = 'GET /api/pay/2027'
const put = 'PUT /api/pay/2027/owner'
const remove = 'DELETE /api/pay/2027/owner'
let answers
let requests
let wrapper

beforeEach(() => {
  answers = { [get]: () => json(page()), [reload]: () => json(page()) }
  requests = []
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    const request = `${options.method} ${new URL(url).pathname}`
    const body = options.body && JSON.parse(options.body)
    requests.push({ request, body, headers: options.headers })
    return answers[request](body)
  }))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function open() {
  wrapper = mount(PayScreen, {
    props: { session: { csrf_token: 'csrf-token' } },
    attachTo: document.body,
  })
  await flushPromises()
}

function button(label) {
  return wrapper.findAll('button').find((item) => (item.attributes('aria-label') ?? item.text()) === label)
}

async function press(label) {
  const control = button(label)
  expect(control, label).toBeDefined()
  control.element.focus()
  await control.trigger('click')
  await flushPromises()
}

function focused(selector) {
  expect(document.activeElement).toBe(wrapper.get(selector).element)
}

async function enter(ownerSalary = '$65,000') {
  await press("Enter The owner's pay for 2027")
  focused(`${OWNER} input[type="radio"]`)
  await wrapper.get(`${OWNER}-salary`).setValue(ownerSalary)
  await wrapper.get(`${OWNER}-schedule`).setValue('two_weeks')
  await wrapper.get(`${OWNER}-day`).setValue('8')
  await wrapper.get(`${OWNER}-month`).setValue('01')
  await wrapper.get(`${OWNER}-year`).setValue('2027')
}

it('starts on the server’s Alberta year, keeps focus on the select, and allows no pay on an unsupported year', async () => {
  answers[get] = () => json({ ...page([owner], 2028), years: [2026, 2027, 2028], has_rules: false })
  answers['GET /api/pay/2026'] = () => json({ ...page([owner], 2026), years: [2026, 2027, 2028] })
  await open()
  expect(wrapper.get('#pay-year').element.value).toBe('2028')
  expect(wrapper.text()).toContain("Wellspent can't work out pay for 2028 yet.")
  expect(wrapper.find('button, form').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('Not entered')
  wrapper.get('#pay-year').element.focus()
  await wrapper.get('#pay-year').setValue('2026')
  await flushPromises()
  expect(requests.map(({ request }) => request)).toEqual([get, 'GET /api/pay/2026'])
  focused('#pay-year')
  expect(wrapper.text()).toContain('Not entered')
})

it('distinguishes not entered, no salary, and an out-of-range age, and uses the supplied paydays and totals', async () => {
  answers[get] = () => json(page([owner, { ...sam, name: null, pay: noSalary }]))
  await open()
  expect(wrapper.get(OWNER).text()).toContain('Not entered')
  expect(wrapper.get(OTHER).text()).toContain('No salary this year')
  expect(wrapper.get(`${OTHER} h3`).text()).toBe('The other adult')
  expect(wrapper.text()).not.toContain('$0')
  expect(wrapper.text()).toContain("No birth date is saved for the owner, so this assumes they're 18 to 69.")

  answers['GET /api/pay/2026'] = () => json(page([{ ...owner, age_note: 'out_of_range', pay: { ...salary, payday: '2026-01-08' } }], 2026))
  await wrapper.get('#pay-year').setValue('2026')
  await flushPromises()
  expect(wrapper.text()).toContain("Wellspent can't estimate the owner's pay for 2026 because of their age. What you entered is saved.")
  expect(wrapper.text()).not.toContain('$')

  answers[reload] = () => json(page([{ ...owner, pay: salary, estimate }]))
  await wrapper.get('#pay-year').setValue('2027')
  await flushPromises()
  expect(wrapper.text()).toContain('2 paydays in 2027')
  expect(wrapper.findAll('li').map((li) => li.text())).toEqual([
    'January 8, 2027Full pay$2,500.00',
    'January 22, 2027Not arrived yetFull pay$2,500.00',
  ])
  expect(wrapper.text()).toContain('January total · Full pay$5,000.00')
  expect(wrapper.text()).toContain('2027 total · Full pay$5,000.00')
})

it('links a refusal to the right field and saves exact text without replacing a simultaneous draft', async () => {
  const before = [location.href, localStorage.length, sessionStorage.length, document.cookie]
  answers[put] = refusal('salary_zero')
  await open()
  await enter('$0')
  await press("Enter Sam Sample's pay for 2027")
  await wrapper.get(`${OTHER}-salary`).setValue('$72,345.67')
  await press("Save The owner's pay for 2027")
  focused(`${OWNER}-salary`)
  const salaryField = wrapper.get(`${OWNER}-salary`)
  expect(salaryField.element.value).toBe('$0')
  expect(salaryField.attributes('aria-invalid')).toBe('true')
  expect(wrapper.get(`#${salaryField.attributes('aria-describedby')}`).text()).toContain('choose “No salary this year”')
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toBe('Nothing was saved. Fix the field marked below.')

  answers[put] = () => json(page([{ ...owner, pay: salary, estimate }, { ...sam, pay: noSalary }]))
  await salaryField.setValue(' $65,000 ')
  await press("Save The owner's pay for 2027")
  expect(requests.at(-1)).toMatchObject({
    request: put, headers: { 'X-CSRF-Token': 'csrf-token' },
    body: { no_salary: false, salary: ' $65,000 ', schedule: 'two_weeks', payday: '2027-01-08', days: [] },
  })
  expect(wrapper.get(`${OWNER} [role="status"]`).text()).toBe("The owner's pay for 2027 was saved.")
  focused(`${OWNER} [data-focus="change"]`)
  expect(wrapper.get(`${OTHER}-salary`).element.value).toBe('$72,345.67')
  expect(wrapper.get(OTHER).text()).toContain('No salary this year')
  await press("Cancel editing Sam Sample's pay for 2027")
  focused(`${OTHER} [data-focus="change"]`)
  expect([location.href, localStorage.length, sessionStorage.length, document.cookie]).toEqual(before)
})

it('requires confirmation before deleting and restores focus on both paths', async () => {
  answers[get] = () => json(page([{ ...owner, name: 'Sam Sample', pay: noSalary }, sam]))
  answers[remove] = () => json(page([{ ...owner, name: 'Sam Sample' }, sam]))
  await open()
  const label = "Delete Sam Sample (owner)'s pay for 2027"
  await press(label)
  focused(`${OWNER} [data-focus="question"]`)
  await press("Cancel, keep Sam Sample (owner)'s pay for 2027")
  focused(`${OWNER} [data-focus="delete"]`)
  expect(requests.map(({ request }) => request)).toEqual([get])
  await press(label)
  await press("Yes, delete Sam Sample (owner)'s pay for 2027")
  focused(`${OWNER} h3`)
  expect(wrapper.get(`${OWNER} [role="status"]`).text()).toContain('was deleted')
  expect(wrapper.get(OWNER).text()).toContain('Not entered')
  expect(requests.at(-1)).toMatchObject({ request: remove, headers: { 'X-CSRF-Token': 'csrf-token' } })
})

it('shows the last saved state when another change won before the successful response', async () => {
  answers[put] = () => json(page())
  await open()
  await enter()
  await press("Save The owner's pay for 2027")
  expect(wrapper.get(OWNER).text()).toContain('Not entered')
  expect(wrapper.get(`${OWNER} [role="status"]`).text()).toBe("The owner's pay for 2027 was saved.")
  expect(wrapper.find(`${OWNER} form`).exists()).toBe(false)
  expect(requests.map(({ request }) => request)).toEqual([get, put])
})

it('reloads after an adult was removed, discards only that adult’s draft, and focuses the safe message', async () => {
  const route = `PUT /api/pay/2027/other-adult/${sam.id}`
  answers[route] = refusal('other_adult_removed', 404)
  answers[reload] = () => json(page([owner, { ...sam, id: '7c2d4e18-95ab-4f60-8e31-d6b0a9c3f572', name: 'Jordan Sample' }]))
  await open()
  await enter()
  await press("Enter Sam Sample's pay for 2027")
  await wrapper.get(`${OTHER} input[aria-label*="No salary"]`).setValue()
  await press("Save Sam Sample's pay for 2027")
  expect(requests.slice(-2)).toMatchObject([
    { request: route, body: { no_salary: true, salary: null, schedule: null, payday: null, days: [] } },
    { request: reload },
  ])
  expect(wrapper.text()).not.toContain('Sam Sample')
  expect(wrapper.get(OTHER).text()).toContain('Jordan Sample')
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
  expect(wrapper.get('[role="alert"]').text()).toBe("The other adult was removed from the household profile, so their pay wasn't saved.")
  focused('[role="alert"]')
})

it('waits at most 20 seconds, blocks repeat submissions and year changes, and ignores a late 401', async () => {
  await open()
  await enter()
  vi.useFakeTimers()
  let late
  answers[put] = () => new Promise((resolve) => { late = resolve })
  await wrapper.get(`${OWNER} form`).trigger('submit')
  await wrapper.get(`${OWNER} form`).trigger('submit')
  expect(button("Save The owner's pay for 2027").attributes('aria-disabled')).toBe('true')
  await wrapper.get('#pay-year').setValue('2026')
  expect(wrapper.get('#pay-year').element.value).toBe('2027')
  expect(requests.map(({ request }) => request)).toEqual([get, put])
  await vi.advanceTimersByTimeAsync(20_000)
  await flushPromises()
  expect(requests.at(-1).request).toBe(reload)
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toContain("Check what's saved before you try again.")
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
  late(json({}, 401))
  await flushPromises()
  expect(wrapper.emitted('session-error')).toBeUndefined()
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
})

it('treats an incomplete reply as unavailable, retries, and clears typed pay on a current 401', async () => {
  answers[get] = () => json(page([{ ...owner, pay: { ...salary, salary: 65000 }, estimate }]))
  await open()
  expect(wrapper.get('[role="alert"]').text()).toContain("We couldn't load pay.")
  expect(wrapper.text()).not.toContain('Not entered')
  answers[get] = () => json(page())
  await press('Try again')
  await enter()
  answers[put] = refusal('not_authenticated', 401)
  await press("Save The owner's pay for 2027")
  expect(wrapper.emitted('session-error')).toEqual([[{ status: 401 }]])
  expect(wrapper.find('form').exists()).toBe(false)
  expect(wrapper.html()).not.toContain('65,000')
})

it('keeps a failed delete confirmation, then clears the whole page on a current delete 401', async () => {
  answers[get] = () => json(page([{ ...owner, pay: salary, estimate }, sam]))
  answers[remove] = refusal('not_allowed', 403)
  await open()
  await press("Delete The owner's pay for 2027")
  await press("Yes, delete the owner's pay for 2027")
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toBe("The owner's pay for 2027 wasn't deleted this time.")
  expect(button("Yes, delete the owner's pay for 2027")).toBeDefined()
  expect(wrapper.get(OWNER).text()).toContain('$65,000.00')
  answers[remove] = refusal('not_authenticated', 401)
  await press("Yes, delete the owner's pay for 2027")
  expect(wrapper.emitted('session-error')).toEqual([[{ status: 401 }]])
  expect(wrapper.find(OWNER).exists()).toBe(false)
  expect(wrapper.html()).not.toContain('65,000')
})

it.each([
  [403, 'Sam Sample $65,000 2027-01-08', "The owner's pay for 2027 wasn't saved this time.", false],
  [404, 'year_not_offered', "Wellspent can't work out pay for 2027 yet, so nothing was saved.", true],
  [500, 'Sam Sample $65,000 2027-01-08', "The owner's pay for 2027 wasn't saved this time. Check what's saved before you try again.", true],
])('uses only fixed messages for a %s failure and preserves the draft', async (status, detail, message, reread) => {
  answers[put] = refusal(detail, status)
  await open()
  await enter()
  await press("Save The owner's pay for 2027")
  expect(requests.map(({ request }) => request)).toEqual(reread ? [get, put, reload] : [get, put])
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toBe(message)
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
})

it('shows the refreshed saved pay and keeps the draft when the save committed but its response failed', async () => {
  answers[put] = refusal('Internal Server Error', 500)
  answers[reload] = () => json(page([{ ...owner, pay: salary, estimate }]))
  await open()
  await enter(' $65,000 ')
  await press("Save The owner's pay for 2027")
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toBe(
    "The owner's pay for 2027 wasn't saved this time. Check what's saved before you try again.",
  )
  expect(wrapper.get(OWNER).text()).toContain('2 paydays in 2027')
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe(' $65,000 ')
})

it('keeps the typed pay, but does not show it as saved or enable another save when reloading fails', async () => {
  answers[put] = answers[reload] = refusal('Internal Server Error', 500)
  await open()
  await enter()
  await press("Save The owner's pay for 2027")
  expect(wrapper.text()).toContain("We couldn't load pay for 2027.")
  expect(wrapper.text()).not.toContain('Not entered')
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
  expect(button("Save The owner's pay for 2027").attributes('aria-disabled')).toBe('true')
  answers[reload] = () => json(page())
  await press('Try again')
  expect(wrapper.get(`${OWNER}-salary`).element.value).toBe('$65,000')
  expect(button("Save The owner's pay for 2027").attributes('aria-disabled')).toBeUndefined()
})

it('sends twice-monthly days as integers and links a clash to the entered days', async () => {
  answers[put] = refusal('days_clash')
  await open()
  await enter()
  await wrapper.get(`${OWNER}-schedule`).setValue('twice_a_month')
  const first = wrapper.get(`${OWNER}-month-day-0`)
  const second = wrapper.get(`${OWNER}-month-day-1`)
  await first.setValue('29')
  await second.setValue('30.5')
  await press("Save The owner's pay for 2027")
  expect(requests.map(({ request }) => request)).toEqual([get])
  focused(`${OWNER}-month-day-1`)
  expect(first.attributes('aria-invalid')).toBe('false')
  expect(wrapper.get(`#${second.attributes('aria-describedby')}`).text()).toContain('Enter a whole day')

  answers[put] = refusal('day_missing')
  await second.setValue('')
  await press("Save The owner's pay for 2027")
  focused(`${OWNER}-month-day-1`)
  expect(first.attributes('aria-invalid')).toBe('false')
  expect(wrapper.get(`#${second.attributes('aria-describedby')}`).text()).toContain('Enter each day')

  answers[put] = refusal('days_clash')
  await second.setValue('30')
  await press("Save The owner's pay for 2027")
  expect(requests.at(-1)).toMatchObject({ body: { schedule: 'twice_a_month', payday: null, days: [29, 30] } })
  expect(wrapper.get(`#${first.attributes('aria-describedby')}`).text()).toContain('same date in a short month')
  expect(first.element.value).toBe('29')
  expect(second.element.value).toBe('30')
})

it('does not attach a delayed refusal to payday fields that changed after submitting', async () => {
  let finish
  answers[put] = () => new Promise((resolve) => { finish = resolve })
  await open()
  await enter()
  await wrapper.get(`${OWNER}-schedule`).setValue('twice_a_month')
  const first = wrapper.get(`${OWNER}-month-day-0`)
  const second = wrapper.get(`${OWNER}-month-day-1`)
  await first.setValue('32')
  await second.setValue('15')
  await press("Save The owner's pay for 2027")
  expect(requests.at(-1).body.days).toEqual([32, 15])

  await first.setValue('15')
  await second.setValue('32')
  second.element.focus()
  finish(json({ detail: 'day_invalid' }, 422))
  await flushPromises()
  expect(wrapper.get(`${OWNER} [role="alert"]`).text()).toBe('Nothing was saved. Check your changes and try again.')
  expect(first.attributes('aria-invalid')).toBe('false')
  expect(second.attributes('aria-invalid')).toBe('false')
  expect([first.element.value, second.element.value]).toEqual(['15', '32'])
  focused(`${OWNER}-month-day-1`)
})
