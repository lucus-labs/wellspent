import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  LABELS, alex, answers, both, button, describedBy, field, json, later, messages, nothing, open,
  part, press, refusal, sam, saved, savedCard, sent, startServer, status, stopServer, submit, type, typed,
  wrapper,
} from './screenTestTools.js'

// Tests of what the page says, and of each adult's form. Test names start with the
// criteria they cover: "profile" ones are from the household profile feature, and the
// others are from the second adult feature.
const ALEX_SHOWN = { Name: 'Alex Example', 'Birth date': 'June 4, 1985', Age: '42' }
const SAM_SHOWN = { Name: 'Sam Sample', 'Birth date': 'November 3, 1992', Age: '34' }
const BLANK = { Name: '', Day: '', Month: '', Year: '' }
const ADULTS = ['first', 'second']

beforeEach(startServer)
afterEach(stopServer)

describe('what is saved', () => {
  const noName = { name: null }
  const noDate = { birth_date: null, age: null }
  it.each([
    ['nothing', nothing, ['The first adult is missing a name and a birth date.']],
    ['only a name', { ...alex, ...noDate }, ['The first adult is missing a birth date.']],
    ['only a birth date', { ...alex, ...noName }, ['The first adult is missing a name.']],
    ['one complete adult', alex, []],
    ['two complete adults', both, []],
    ['only the second complete', { ...nothing, second_adult: sam }, ['The first adult is missing a name and a birth date.']],
    ['a second adult with no birth date', { ...alex, second_adult: { ...sam, ...noDate } }, ['The second adult is missing a birth date.']],
    ['a second adult with no name', { ...alex, second_adult: { ...sam, ...noName } }, ['The second adult is missing a name.']],
    ['a blank second adult', { ...alex, second_adult: { ...sam, ...noName, ...noDate } }, ['The second adult is missing a name and a birth date.']],
    ['something missing for both', { ...alex, ...noDate, second_adult: { ...sam, ...noName } }, [
      'The first adult is missing a birth date.', 'The second adult is missing a name.',
    ]],
  ])('F8 F9: says what is missing with %s saved', async (_, profile, missing) => {
    await open(profile)
    expect(saved().sentences).toEqual(
      missing.length ? ['This profile is incomplete.', ...missing] : ['This profile is complete.'],
    )
    // Nobody added is never something missing.
    if (!profile.second_adult) expect(savedCard().text()).not.toMatch(/second/i)
  })

  it('F2: a newly opened page shows both adults, and typing changes only the forms', async () => {
    await open(both)
    const shown = { 'First adult': ALEX_SHOWN, 'Second adult': SAM_SHOWN }
    expect(saved().adults).toEqual(shown)
    expect(typed('first')).toEqual({ Name: 'Alex Example', Day: '4', Month: '06', Year: '1985' })
    expect(typed('second')).toEqual({ Name: 'Sam Sample', Day: '3', Month: '11', Year: '1992' })
    for (const adult of ADULTS) await type(adult, BLANK)
    expect(saved().adults).toEqual(shown)
  })

  it('F7: says the age is unknown without a birth date, and shows a real age of 0', async () => {
    await open({ ...alex, birth_date: null, age: null, second_adult: { ...sam, birth_date: null, age: null } })
    expect(saved().adults).toEqual({
      'First adult': { Name: 'Alex Example', Age: 'Unknown' },
      'Second adult': { Name: 'Sam Sample', Age: 'Unknown' },
    })
    expect(savedCard().text()).not.toContain('0')
    wrapper.unmount()
    await open({ ...alex, age: 0, second_adult: { ...sam, age: 0 } })
    expect(saved().adults['First adult'].Age).toBe('0')
    expect(saved().adults['Second adult'].Age).toBe('0')
  })

  it.each([['nothing saved', nothing], ['two complete adults', both]])(
    'profile F20 F21 F22 F23: explains the page with %s', async (_, profile) => {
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
    const answer = later()
    await open(() => answer.promise)
    const area = wrapper.get('[role="status"]')
    expect(area.text()).toBe('Loading…')
    expect(wrapper.find('form').exists()).toBe(false)
    answer.resolve(json(both))
    await flushPromises()
    expect(area.text()).toBe('')
    expect(wrapper.findAll('form')).toHaveLength(2)
  })

  it.each([
    ['a 500', () => new Response('Internal Server Error', { status: 500 })],
    ['an unreadable answer', () => new Response('<html>', { status: 200 })],
    ['an answer without the details', () => json({})],
    ['an answer without the second adult', () => json({ name: null, birth_date: null, age: null })],
    ['a second adult without an id', () => json({ ...alex, second_adult: { name: null, birth_date: null, age: null } })],
    ['an empty answer', () => json(null)],
    ['no connection', () => { throw new TypeError('Failed to fetch') }],
  ])('profile F16: a load that fails with %s shows nothing as missing, and can be tried again', async (_, answer) => {
    await open(answer)
    expect(wrapper.get('[role="alert"]').text()).toContain("We couldn't load the saved profile.")
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.find('dl').exists()).toBe(false)
    expect(wrapper.text()).not.toMatch(/missing|incomplete|\bage\b|unknown/i)

    answers.load = () => json(alex)
    await button('Try again').trigger('click')
    expect(document.activeElement.textContent).toBe('Household profile')
    await flushPromises()
    expect(wrapper.text()).not.toContain("We couldn't load")
    expect(saved().adults).toEqual({ 'First adult': ALEX_SHOWN })
    expect(typed('first').Name).toBe('Alex Example')
  })
})

describe.each(ADULTS)('the %s adult', (adult) => {
  const other = adult === 'first' ? 'second' : 'first'
  const kind = adult === 'first' ? 'first' : 'change'
  const REFUSED = `Nothing was saved this time. Fix the ${adult} adult's detail marked below.`
  const SAVED = `The ${adult} adult's details were saved.`

  it.each([
    ['the name', { Name: '' }, { name: '' }, 'a name'],
    ['the birth date', { Day: '', Month: '', Year: '' }, { birth_date: null }, 'a birth date'],
    ['both', BLANK, { name: '', birth_date: null }, 'a name and a birth date'],
  ])('F4: clears %s, and shows it as missing', async (_, cleared, change, missing) => {
    await open(both)
    const { name, birth_date } = adult === 'first' ? alex : sam
    await type(adult, cleared)
    // The API saves blank text as null.
    const blankAsNull = (body) => ({ ...body, name: body.name || null, age: null })
    answers.first = (body) => json({ ...both, ...blankAsNull(body) })
    answers.change = (body, id) => json({ ...alex, second_adult: { id, ...blankAsNull(body) } })
    await submit(adult)
    expect(sent()).toHaveLength(1)
    expect(sent(kind)[0].body).toEqual({ name, birth_date, ...change })
    expect(sent(kind)[0].headers['X-CSRF-Token']).toBe('csrf-token')
    if (adult === 'second') expect(sent(kind)[0].id).toBe(sam.id)
    expect(messages()).toEqual({ first: [], second: [], line: '', [adult]: [SAVED] })
    expect(saved().sentences).toEqual(['This profile is incomplete.', `The ${adult} adult is missing ${missing}.`])
  })

  it.each([
    [{ Day: '4', Month: '', Year: '' }],
    [{ Day: '', Month: '06', Year: '' }],
    [{ Day: '', Month: '', Year: '1985' }],
    [{ Day: '4', Month: '06', Year: '' }],
    [{ Day: '4', Month: '', Year: '1985' }],
    [{ Day: ' ', Month: '06', Year: '1985' }],
  ])('F6: a birth date with only %o filled in sends nothing', async (date) => {
    await open(both)
    const entered = { Name: 'Jordan Sample', ...date }
    await type(adult, entered)
    await submit(adult)
    expect(sent()).toEqual([])
    expect(messages()).toEqual({
      first: [], second: [], line: '', [adult]: [REFUSED, 'Enter the day, month and year, or leave all three blank.'],
    })
    expect(typed(adult)).toEqual(entered)
    expect(document.activeElement).toBe(field(adult, 'Day').element)
  })

  it.each([
    ['birth_date_not_real', { Day: '30', Month: '02', Year: '1985' }, 'Enter a real date. Use four digits for the year.', 'Day'],
    ['birth_date_not_real', { Day: '004', Month: '06', Year: '19 85 or so' }, 'Enter a real date. Use four digits for the year.', 'Day'],
    ['birth_date_in_future', { Day: '4', Month: '06', Year: '2985' }, "The birth date can't be later than today in Alberta.", 'Day'],
    ['name_too_long', { Name: 'x'.repeat(101) }, 'Use 100 characters or fewer.', 'Name'],
    ['name_not_accepted', { Name: 'Jor\u0000dan' }, "This name has a character Wellspent can't save. Try typing it instead of pasting it.", 'Name'],
  ])('F6 N4 N5: %s is explained beside the right field', async (code, change, reason, marked) => {
    await open(both)
    const entered = { ...typed(adult), ...change }
    const otherTyped = typed(other)
    await type(adult, entered)
    answers[kind] = refusal(code)
    await submit(adult)
    expect(messages()).toEqual({ first: [], second: [], line: '', [adult]: [REFUSED, reason] })
    expect(typed(adult)).toEqual(entered)
    expect(typed(other)).toEqual(otherTyped)
    expect(sent('load')).toHaveLength(1)
    expect(document.activeElement).toBe(field(adult, marked).element)
    const inDate = marked === 'Day'
    for (const label of LABELS) {
      const wrong = (label !== 'Name') === inDate
      expect(field(adult, label).attributes('aria-invalid')).toBe(String(wrong))
      if (wrong) expect(describedBy(adult, label)[0]).toBe(reason)
      expect(field(other, label).attributes('aria-invalid')).toBe('false')
    }
    // The reason for a birth date is in its group.
    expect(part(adult).findAll('fieldset [role="alert"]').map((item) => item.text())).toEqual(inDate ? [reason] : [])

    answers[kind] = () => json(both)
    await submit(adult)
    expect(messages()).toEqual({ first: [], second: [], line: '', [adult]: [SAVED] })
    expect(describedBy(adult, 'Day')).toEqual(["We ask for this only to work out the person's age."])
  })

  it('N4: brings each result on screen, and keeps the focus', async () => {
    const scrolled = []
    vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (options) {
      scrolled.push([this.id || this.getAttribute('role'), this.textContent.trim(), options, document.activeElement.id])
    })
    const nearest = { block: 'nearest' }
    try {
      await open(both)
      answers[kind] = refusal('name_too_long')
      field(adult, 'Year').element.focus()
      await submit(adult)
      expect(scrolled.splice(0)).toEqual([
        [`${adult}-adult-name-error`, 'Use 100 characters or fewer.', nearest, `${adult}-adult-name`],
      ])
      await type(adult, { Month: '' })
      await submit(adult)
      expect(scrolled.splice(0)).toEqual([[
        `${adult}-adult-birth-date-error`, 'Enter the day, month and year, or leave all three blank.', nearest, `${adult}-adult-day`,
      ]])
      await type(adult, { Month: '02' })
      field(adult, 'Year').element.focus()
      for (const answer of [() => json({}, 403), () => json({}, 404), () => json({}, 500)]) {
        answers[kind] = answer
        await submit(adult)
        expect(scrolled.splice(0)).toEqual([['alert', messages()[adult][0], nearest, `${adult}-adult-year`]])
      }
      answers[kind] = () => json(both)
      await submit(adult)
      expect(scrolled.splice(0)).toEqual([['status', SAVED, nearest, `${adult}-adult-year`]])
      answers[kind] = () => json({}, 401)
      await submit(adult)
      expect(scrolled).toEqual([])
    } finally {
      vi.restoreAllMocks()
    }
  })

  it('shows the values that came back, and keeps what is typed meanwhile', async () => {
    await open(both)
    const answer = later()
    answers[kind] = () => answer.promise
    await type(adult, { Name: '  Jordan Sample ', Day: ' 4 ' })
    await submit(adult)
    expect(sent()[0].body.name).toBe('  Jordan Sample ')
    expect(sent()[0].body.birth_date).toMatch(/-04$/)
    await type(adult, { Name: 'Robin Example' })
    const details = { name: 'Jordan Sample' }
    answer.resolve(json(adult === 'first' ? { ...both, ...details } : { ...alex, second_adult: { ...sam, ...details } }))
    await flushPromises()
    expect(saved().adults[`${adult === 'first' ? 'First' : 'Second'} adult`].Name).toBe('Jordan Sample')
    expect(typed(adult).Name).toBe('Robin Example')
  })
})

it('N3: keeps the details out of the address, storage and cookies', async () => {
  function kept() {
    return [
      window.location.href, window.history.length, document.cookie,
      JSON.stringify(localStorage), localStorage.length,
      JSON.stringify(sessionStorage), sessionStorage.length,
    ]
  }
  const before = kept()
  await open(alex)
  await press('Add a second adult')
  for (const adult of ADULTS) await type(adult, { Name: 'Jordan Sample', Day: '30', Month: '02', Year: '1990' })
  expect(kept()).toEqual(before)
  answers.add = refusal('birth_date_not_real')
  await submit('second')
  answers.add = (body) => json({ ...alex, second_adult: { ...body, age: 37 } })
  await submit('second')
  await submit('second')
  await submit('first')
  expect(sent().map(({ kind }) => kind)).toEqual(['add', 'add', 'change', 'first'])
  expect(kept()).toEqual(before)
  for (const [url] of fetch.mock.calls) {
    expect(new URL(url).search).toBe('')
    expect(String(url)).not.toMatch(/jordan|1990/i)
  }
  for (const adult of ADULTS) {
    for (const label of LABELS) {
      expect(field(adult, label).attributes('autocomplete')).toBe('off')
      expect(field(adult, label).attributes()).not.toHaveProperty('name')
    }
  }
})

it('N4 N5: uses ordinary labelled controls in reading order, and Enter saves', async () => {
  await open(alex)
  await press('Add a second adult')
  const controls = wrapper.findAll('input, select, textarea, button, a, [tabindex="0"]')
  expect(controls.map((item) => item.element)).toEqual([
    ...LABELS.map((label) => field('first', label).element),
    button('Save first adult').element,
    ...LABELS.map((label) => field('second', label).element),
    button('Add second adult').element,
    button('Cancel adding second adult').element,
  ])
  for (const adult of ADULTS) {
    // A browser submits a form on Enter if its fields and a submit button are in it.
    const form = part(adult).get('form').element
    for (const control of part(adult).findAll('input, select, button')) {
      expect(control.element.form).toBe(form)
      for (const attribute of ['tabindex', 'disabled', 'required', 'maxlength']) {
        expect(control.attributes()).not.toHaveProperty(attribute)
      }
    }
    expect(part(adult).findAll('button[type="submit"]')).toHaveLength(1)
    form.requestSubmit()
    await flushPromises()
  }
  expect(sent().map(({ kind }) => kind)).toEqual(['first', 'add'])
  expect(status('second')).toBe('The second adult was added.')
  expect(field('second', 'Month').findAll('option').map((item) => item.text())).toEqual([
    'Choose', 'January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December',
  ])
})
