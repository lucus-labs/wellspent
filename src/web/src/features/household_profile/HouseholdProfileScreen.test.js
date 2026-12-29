import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import HouseholdProfileScreen from './HouseholdProfileScreen.vue'

// Test names start with the criterion they cover, from the household profile story.
// Answers come from a stand-in for the server, so the real request code runs too.
const nothing = { name: null, birth_date: null, age: null }
const alex = { name: 'Alex Example', birth_date: '1985-06-04', age: 42 }
const NOT_SAVED = "Your changes weren't saved. Try again."
const REFUSED = 'Nothing was saved. Fix the detail marked below.'
const CANNOT_TELL = "Something went wrong while saving, and we can't tell if your changes were saved. Try again."
const FIELDS = ['Name', 'Day', 'Month', 'Year']
let answers
let wrapper

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

function refusal(code) {
  return () => json({ detail: code }, 422)
}

beforeEach(() => {
  answers = {}
  vi.stubGlobal('fetch', vi.fn(async (url, { method }) => {
    expect(new URL(url).pathname).toBe('/api/household-profile')
    return answers[method]()
  }))
})

afterEach(() => {
  wrapper.unmount()
  vi.unstubAllGlobals()
})

async function open(profile = nothing) {
  answers.GET = () => json(profile)
  wrapper = mount(HouseholdProfileScreen, {
    props: { session: { user: { username: 'member' }, csrf_token: 'csrf-token' } },
    attachTo: document.body,
  })
  await flushPromises()
}

// Finds a field the way a person does, by its visible label.
function field(label) {
  const found = wrapper.findAll('label').find((item) => item.text() === label)
  expect(found, `label ${label}`).toBeDefined()
  return wrapper.get(`#${found.attributes('for')}`)
}

function button(text) {
  return wrapper.findAll('button').find((item) => item.text() === text)
}

async function type(typed) {
  for (const [label, value] of Object.entries(typed)) await field(label).setValue(value)
}

function typed() {
  return Object.fromEntries(FIELDS.map((label) => [label, field(label).element.value]))
}

async function save(answer) {
  if (answer) answers.PUT = answer
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

function sent() {
  return fetch.mock.calls.filter(([, { method }]) => method === 'PUT').map(([, options]) => options)
}

function status() {
  return wrapper.get('[role="status"]').text()
}

function messages() {
  return wrapper.findAll('[role="alert"]').map((item) => item.text())
}

function describedBy(label) {
  return field(label).attributes('aria-describedby').split(' ')
    .map((id) => document.getElementById(id).textContent.trim())
}

function summary() {
  const terms = wrapper.findAll('dt').map((item) => item.text())
  return Object.fromEntries(wrapper.findAll('dd').map((item, index) => [terms[index], item.text()]))
}

describe('what is saved', () => {
  it.each([
    ['nothing', nothing, "This profile is incomplete. It's missing a name and a birth date.", { Age: 'Unknown' }],
    ['only a name', { ...nothing, name: 'Alex Example' }, "This profile is incomplete. It's missing a birth date.", { Name: 'Alex Example', Age: 'Unknown' }],
    ['only a birth date', { ...alex, name: null }, "This profile is incomplete. It's missing a name.", { 'Birth date': 'June 4, 1985', Age: '42' }],
    ['both', alex, 'This profile is complete.', { Name: 'Alex Example', 'Birth date': 'June 4, 1985', Age: '42' }],
  ])('F6 F8 F17: shows what is missing with %s saved', async (_, profile, sentence, shown) => {
    await open(profile)
    expect(wrapper.text()).toContain(sentence)
    expect(summary()).toEqual(shown)
    // Typing changes only the form.
    const before = wrapper.get('dl').element.parentElement.textContent
    await type({ Name: 'Robin', Day: '', Month: '', Year: '' })
    expect(wrapper.get('dl').element.parentElement.textContent).toBe(before)
  })

  it('F4: a newly opened page shows the saved details in the form', async () => {
    await open(alex)
    expect(typed()).toEqual({ Name: 'Alex Example', Day: '4', Month: '06', Year: '1985' })
  })

  it('F18: says the age is unknown without a birth date, and never 0', async () => {
    await open({ ...nothing, name: 'Alex Example' })
    expect(summary().Age).toBe('Unknown')
    expect(wrapper.get('dl').text()).not.toContain('0')
  })

  it('F18: shows a real age of 0', async () => {
    await open({ ...alex, age: 0 })
    expect(summary().Age).toBe('0')
  })

  it.each([['nothing saved', nothing], ['a complete profile', alex]])(
    'F20 F21 F22 F23: explains the page with %s', async (_, profile) => {
      await open(profile)
      for (const statement of [
        'Anyone with an account in your household can see and change this profile.',
        'Wellspent is only for households in Alberta for now.',
        "A complete profile isn't a retirement projection or a finished plan.",
        'We ask for this to show who the plan is for.',
        "We ask for this only to work out the person's age.",
      ]) expect(wrapper.text()).toContain(statement)
    },
  )
})

describe('loading', () => {
  it('says the profile is loading', async () => {
    let answer
    answers.GET = () => new Promise((resolve) => { answer = resolve })
    wrapper = mount(HouseholdProfileScreen, { props: { session: { csrf_token: 'csrf-token' } } })
    await flushPromises()
    expect(status()).toBe('Loading…')
    expect(wrapper.find('form').exists()).toBe(false)
    answer(json(alex))
    await flushPromises()
    expect(status()).toBe('')
    expect(wrapper.find('form').exists()).toBe(true)
  })

  it.each([
    ['a 500', () => new Response('Internal Server Error', { status: 500 })],
    ['an unreadable answer', () => new Response('<html>', { status: 200 })],
    ['an answer without the details', () => json({})],
    ['an empty answer', () => json(null)],
    ['no connection', () => { throw new TypeError('Failed to fetch') }],
  ])('F16: a load that fails with %s shows nothing as missing, and can be tried again', async (_, answer) => {
    await open()
    wrapper.unmount()
    answers.GET = answer
    wrapper = mount(HouseholdProfileScreen, {
      props: { session: { csrf_token: 'csrf-token' } }, attachTo: document.body,
    })
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain("We couldn't load the saved profile.")
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.find('dl').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/missing|incomplete|\bage\b|unknown/i)

    answers.GET = () => json(alex)
    await button('Try again').trigger('click')
    expect(document.activeElement.textContent).toBe('Household profile')
    await flushPromises()
    expect(wrapper.text()).not.toContain("We couldn't load")
    expect(summary().Name).toBe('Alex Example')
    expect(typed().Name).toBe('Alex Example')
  })
})

describe('saving', () => {
  it.each([
    ['the name', { Name: '' }, { ...alex, name: null }],
    ['the birth date', { Day: '', Month: '', Year: '' }, { ...alex, birth_date: null, age: null }],
    ['both', { Name: '', Day: '', Month: '', Year: '' }, nothing],
  ])('F3 F9: clears %s and shows it as missing', async (_, cleared, answer) => {
    await open(alex)
    await type(cleared)
    await save(() => json(answer))
    const body = JSON.parse(sent()[0].body)
    expect(Object.keys(body)).toEqual(['name', 'birth_date'])
    // The API saves blank text as null.
    expect({ name: body.name || null, birth_date: body.birth_date })
      .toEqual({ name: answer.name, birth_date: answer.birth_date })
    expect(status()).toBe('Saved.')
    expect(messages()).toEqual([])
    expect(wrapper.text().includes('missing a name')).toBe(answer.name === null)
    expect(wrapper.text().includes('a birth date.')).toBe(answer.birth_date === null)
  })

  it('F7: a name of only spaces is listed as missing after saving', async () => {
    await open(alex)
    await type({ Name: '   ' })
    await save(() => json({ ...alex, name: null }))
    expect(wrapper.text()).toContain("It's missing a name.")
    expect(summary()).not.toHaveProperty('Name')
  })

  it('F13: says each time that the save worked, and shows the values that came back', async () => {
    await open()
    await type({ Name: ' Alex Example ', Day: ' 4 ', Month: '06', Year: '1985' })
    await save(() => json(alex))
    expect(JSON.parse(sent()[0].body)).toEqual({ name: ' Alex Example ', birth_date: '1985-06-04' })
    expect(sent()[0].headers['X-CSRF-Token']).toBe('csrf-token')
    expect(status()).toBe('Saved.')
    expect(summary()).toEqual({ Name: 'Alex Example', 'Birth date': 'June 4, 1985', Age: '42' })

    let answer
    answers.PUT = () => new Promise((resolve) => { answer = resolve })
    await save()
    expect(status()).toBe('')
    answer(json(alex))
    await flushPromises()
    expect(status()).toBe('Saved.')
  })

  it('F12 F13 F14: brings the result of a save on screen, except an expired sign-in', async () => {
    const scrolled = []
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (options) {
      scrolled.push([this.id || this.getAttribute('role'), this.textContent, options, document.activeElement.id])
    })
    try {
      await open()
      await save(() => json({}, 401))
      expect(scrolled).toEqual([])

      // A refused detail: the reason, once the focus is on the field.
      field('Year').element.focus()
      await save(refusal('name_too_long'))
      expect(scrolled.splice(0)).toEqual([
        ['profile-name-error', 'Use 100 characters or fewer.', { block: 'nearest' }, 'profile-name'],
      ])
      expect(document.activeElement).toBe(field('Name').element)
      await type({ Month: '02' })
      await save()
      expect(scrolled.splice(0)).toEqual([
        ['profile-birth-date-error', 'Enter the day, month and year, or leave all three blank.', { block: 'nearest' }, 'profile-day'],
      ])
      expect(document.activeElement).toBe(field('Day').element)
      await type({ Month: '' })

      field('Year').element.focus()
      for (const [answer, message] of [
        [() => json({}, 403), "Your changes weren't saved. Copy anything you want to keep, refresh the page and try again."],
        [refusal('invalid_request'), NOT_SAVED],
        [() => json({}, 500), CANNOT_TELL],
        [() => new Response('<html>'), CANNOT_TELL],
        [() => { throw new TypeError('Failed to fetch') }, CANNOT_TELL],
      ]) {
        await save(answer)
        expect(scrolled.splice(0)).toEqual([['alert', message, { block: 'nearest' }, 'profile-year']])
      }
      await save(() => json(alex))
      expect(scrolled).toEqual([['status', 'Saved.', { block: 'nearest' }, 'profile-year']])
      expect(document.activeElement).toBe(field('Year').element)
    } finally {
      scroll.mockRestore()
    }
  })

  it('sends one save at a time, keeps the focus on Save and keeps what is typed meanwhile', async () => {
    let answer
    await open()
    await type({ Name: 'Alex Example' })
    button('Save').element.focus()
    answers.PUT = () => new Promise((resolve) => { answer = resolve })
    await save()
    const saving = button('Saving…')
    expect(saving.attributes()).not.toHaveProperty('disabled')
    expect(document.activeElement).toBe(saving.element)
    await save()
    expect(sent()).toHaveLength(1)
    await type({ Name: 'Robin Example' })
    answer(json({ ...nothing, name: 'Alex Example' }))
    await flushPromises()
    expect(button('Save').exists()).toBe(true)
    expect(summary().Name).toBe('Alex Example')
    expect(typed().Name).toBe('Robin Example')
  })
})

describe('a refused detail', () => {
  it.each([
    [{ Day: '4', Month: '', Year: '' }],
    [{ Day: '', Month: '06', Year: '' }],
    [{ Day: '', Month: '', Year: '1985' }],
    [{ Day: '4', Month: '06', Year: '' }],
    [{ Day: '4', Month: '', Year: '1985' }],
    [{ Day: ' ', Month: '06', Year: '1985' }],
  ])('F10 F12: a birth date with only %o filled in sends nothing', async (date) => {
    await open()
    await save(() => json(nothing))
    expect(status()).toBe('Saved.')
    fetch.mockClear()
    const entered = { Name: 'Alex Example', ...date }
    await type(entered)
    await save()
    expect(sent()).toEqual([])
    expect(messages()).toEqual([REFUSED, 'Enter the day, month and year, or leave all three blank.'])
    expect(status()).toBe('')
    expect(typed()).toEqual(entered)
    expect(document.activeElement).toBe(field('Day').element)
  })

  it.each([
    ['birth_date_not_real', { Day: '30', Month: '02', Year: '1985' }, 'Enter a real date. Use four digits for the year.'],
    ['birth_date_not_real', { Day: '004', Month: '06', Year: '19 85 or so' }, 'Enter a real date. Use four digits for the year.'],
    ['birth_date_in_future', { Day: '4', Month: '06', Year: '2985' }, "The birth date can't be later than today in Alberta."],
  ])('F12 N6 N8: %s is explained beside the birth date', async (code, date, reason) => {
    await open()
    await save(() => json(nothing))
    const entered = { Name: ' Alex Example ', ...date }
    await type(entered)
    await save(refusal(code))
    expect(messages()).toEqual([REFUSED, reason])
    expect(status()).toBe('')
    expect(typed()).toEqual(entered)
    for (const label of ['Day', 'Month', 'Year']) {
      expect(field(label).attributes('aria-invalid')).toBe('true')
      expect(describedBy(label)[0]).toBe(reason)
    }
    expect(field('Name').attributes('aria-invalid')).toBe('false')
    expect(document.activeElement).toBe(field('Day').element)
    // The message is in the birth date's group.
    expect(wrapper.get('fieldset [role="alert"]').text()).toBe(reason)

    await save(() => json(alex))
    expect(messages()).toEqual([])
    expect(status()).toBe('Saved.')
    expect(describedBy('Day')).toEqual(["We ask for this only to work out the person's age."])
  })

  it.each([
    ['name_too_long', 'x'.repeat(101), 'Use 100 characters or fewer.'],
    ['name_not_accepted', 'Al\u0000ex', "This name has a character Wellspent can't save. Try typing it instead of pasting it."],
  ])('F14 N8: %s is explained beside the name', async (code, name, reason) => {
    await open()
    const entered = { Name: name, Day: '4', Month: '06', Year: '1985' }
    await type(entered)
    await save(refusal(code))
    expect(messages()).toEqual([REFUSED, reason])
    expect(typed()).toEqual(entered)
    expect(field('Name').attributes('aria-invalid')).toBe('true')
    expect(describedBy('Name')[0]).toBe(reason)
    expect(field('Day').attributes('aria-invalid')).toBe('false')
    expect(document.activeElement).toBe(field('Name').element)
  })
})

describe('a failed save', () => {
  it.each([
    ['403', () => json({ detail: 'Alex' }, 403), "Your changes weren't saved. Copy anything you want to keep, refresh the page and try again."],
    ['422 invalid_request', refusal('invalid_request'), NOT_SAVED],
    ['422 with an unknown code', refusal('toString'), NOT_SAVED],
    ['422 with a list', () => json({ detail: [{ input: 'Alex' }] }, 422), NOT_SAVED],
    ['413', () => new Response('<html>', { status: 413 }), NOT_SAVED],
    ['500', () => new Response('Alex', { status: 500 }), CANNOT_TELL],
    ['502', () => new Response('<html>', { status: 502 }), CANNOT_TELL],
    ['504', () => new Response('<html>', { status: 504 }), CANNOT_TELL],
    ['500 with a known code', () => json({ detail: 'name_too_long' }, 500), CANNOT_TELL],
    ['an unreadable answer', () => new Response('<html>', { status: 200 }), CANNOT_TELL],
    ['an answer without the details', () => json({ name: 'Alex' }), CANNOT_TELL],
    ['no connection', () => { throw new TypeError('Failed to fetch') }, CANNOT_TELL],
  ])('F14 N4: %s shows its message and keeps everything typed', async (_, answer, message) => {
    await open()
    await save(() => json(nothing))
    const entered = { Name: 'Alex Example', Day: '4', Month: '06', Year: '1985' }
    await type(entered)
    await save(answer)
    // The exact message also shows that nothing typed is repeated.
    expect(messages()).toEqual([message])
    expect(status()).toBe('')
    expect(typed()).toEqual(entered)
    expect(summary()).toEqual({ Age: 'Unknown' })
  })

  it('F15: hands an expired sign-in to the app without a message of its own', async () => {
    await open(alex)
    await save(() => json({ detail: 'Not authenticated' }, 401))
    expect(wrapper.emitted('session-error')).toHaveLength(1)
    expect(wrapper.emitted('session-error')[0][0].status).toBe(401)
    expect(messages()).toEqual([])
  })
})

it('N5: keeps the details out of the address, storage and cookies', async () => {
  function kept() {
    return [
      window.location.href, window.history.length, document.cookie,
      JSON.stringify(localStorage), localStorage.length,
      JSON.stringify(sessionStorage), sessionStorage.length,
    ]
  }
  const before = kept()
  await open()
  await type({ Name: 'Alex Example', Day: '30', Month: '02', Year: '1985' })
  expect(kept()).toEqual(before)
  await save(refusal('birth_date_not_real'))
  expect(kept()).toEqual(before)
  await save(() => json(alex))
  expect(kept()).toEqual(before)
  for (const [url] of fetch.mock.calls) expect(new URL(url).search).toBe('')
  for (const label of FIELDS) {
    expect(field(label).attributes('autocomplete')).toBe('off')
    expect(field(label).attributes()).not.toHaveProperty('name')
  }
})

it('N6 N7: uses ordinary labelled controls in reading order, and Enter saves', async () => {
  await open()
  const controls = wrapper.findAll('input, select, textarea, button, a, [tabindex="0"]')
  expect(controls.map((item) => item.element.tagName)).toEqual(['INPUT', 'INPUT', 'SELECT', 'INPUT', 'BUTTON'])
  expect(controls.map((item) => item.element))
    .toEqual([...FIELDS.map((label) => field(label).element), button('Save').element])
  // A browser submits a form on Enter if its fields and a submit button are in it.
  const form = wrapper.get('form').element
  for (const control of controls) {
    expect(control.element.form).toBe(form)
    for (const attribute of ['tabindex', 'disabled', 'required', 'maxlength']) {
      expect(control.attributes()).not.toHaveProperty(attribute)
    }
  }
  expect(button('Save').attributes('type')).toBe('submit')
  answers.PUT = () => json(nothing)
  form.requestSubmit()
  await flushPromises()
  expect(status()).toBe('Saved.')
  expect(field('Month').findAll('option').map((item) => item.text())).toEqual([
    'Choose', 'January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December',
  ])
})

it('N8: groups the birth date and always has a status area', async () => {
  await open()
  const group = wrapper.get('fieldset')
  expect(group.get('legend').text()).toBe('Birth date')
  expect(group.findAll('label').map((item) => item.text())).toEqual(['Day', 'Month', 'Year'])
  const area = wrapper.get('[role="status"]').element
  await save(refusal('birth_date_not_real'))
  await save(() => json(nothing))
  expect(wrapper.get('[role="status"]').element).toBe(area)
  expect(area.textContent).toBe('Saved.')
})
