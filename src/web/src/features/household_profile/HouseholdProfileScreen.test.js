import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ADULTS, LABELS, alex, answers, both, button, buttons, completeness, describedBy, edit, editButton, field, hasForm,
  heading, json, later, messages, nameOf, nothing, open, openForms, part, press, refusal, sam, savedNow, seen, sent,
  shown, startServer, status, stopServer, submit, title, type, typed, wrapper,
} from './screenTestTools.js'

// Tests of what the page says, and of each adult's form. Test names start with the
// criteria they cover: "profile" ones are from the household profile feature, and the
// others are from the second adult feature.
const ALEX_SHOWN = { Heading: 'Alex Example Owner', 'Birth date': 'June 4, 1985', Age: '42' }
const SAM_SHOWN = { Heading: 'Sam Sample', 'Birth date': 'November 3, 1992', Age: '34' }
const ALEX_TYPED = { Name: 'Alex Example', Day: '4', Month: '06', Year: '1985' }
const SAM_TYPED = { Name: 'Sam Sample', Day: '3', Month: '11', Year: '1992' }
const BLANK = { Name: '', Day: '', Month: '', Year: '' }
const QUIET = { first: [], second: [], line: '' }
const focused = () => document.activeElement

beforeEach(startServer)
afterEach(stopServer)

describe('what is saved', () => {
  const noName = { name: null }
  const noDate = { birth_date: null, age: null }
  it.each([
    ['nothing', nothing, ['The owner is missing a name and a birth date.']],
    ['only a name', { ...alex, ...noDate }, ['Alex Example is missing a birth date.']],
    ['only a birth date', { ...alex, ...noName }, ['The owner is missing a name.']],
    ['one complete adult', alex, []],
    ['two complete adults', both, []],
    ['only the second complete', { ...nothing, second_adult: sam }, ['The owner is missing a name and a birth date.']],
    ['a second adult with no birth date', { ...alex, second_adult: { ...sam, ...noDate } }, ['Sam Sample is missing a birth date.']],
    ['a second adult with no name', { ...alex, second_adult: { ...sam, ...noName } }, ['The other adult is missing a name.']],
    ['a blank second adult', { ...alex, second_adult: { ...sam, ...noName, ...noDate } }, ['The other adult is missing a name and a birth date.']],
    ['something missing for both', { ...alex, ...noDate, second_adult: { ...sam, ...noName } }, [
      'Alex Example is missing a birth date.', 'The other adult is missing a name.',
    ]],
    ['the same name and no birth dates', { ...alex, ...noDate, second_adult: { ...sam, ...noDate, name: alex.name } }, [
      'Alex Example (owner) is missing a birth date.', 'Alex Example (other adult) is missing a birth date.',
    ]],
  ])('F8 F9 F10: says what is missing with %s saved', async (_, profile, missing) => {
    await open(profile)
    // Nobody added is never something missing.
    expect(completeness()).toEqual(
      missing.length ? ['This profile is incomplete.', ...missing] : ['This profile is complete.'],
    )
  })

  it('F2: a newly opened page shows both adults and no fields, and Edit opens one form in place', async () => {
    await open(both)
    expect([shown('first'), shown('second')]).toEqual([ALEX_SHOWN, SAM_SHOWN])
    expect(wrapper.find('form, input, select').exists()).toBe(false)
    expect(buttons()).toEqual(['Remove the other adult, Sam Sample', 'Edit details for Alex Example', 'Edit details for Sam Sample'])
    for (const adult of ADULTS) {
      expect(editButton(adult).text()).toBe('Edit')
      expect(editButton(adult).get('svg').attributes('aria-hidden')).toBe('true')
    }
    expect(part('first').find('[data-adult-action]').exists()).toBe(false)
    expect(part('second').find('[data-adult-action]').exists()).toBe(false)

    const record = wrapper.get('[aria-label="Current household record"]')
    expect(wrapper.get('[data-profile-actions]').element.parentElement.parentElement).toBe(record.element)

    const card = part('second').get('[data-slot="card"]').element
    await edit('second')
    expect(part('second').get('[data-slot="card"]').element).toBe(card)
    expect(title('second')).toBe('Sam Sample')
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(shown('first')).toEqual(ALEX_SHOWN)
    expect(buttons()).toEqual(['Save details for Sam Sample', 'Cancel changes for Sam Sample', 'Edit details for Alex Example'])
    // Both can be open. What's typed changes neither heading nor button.
    await edit('first')
    expect(typed('first')).toEqual(ALEX_TYPED)
    for (const adult of ADULTS) await type(adult, { Name: 'Robin Example' })
    expect(ADULTS.map((adult) => title(adult))).toEqual(['Alex Example Owner', 'Sam Sample'])
    expect(buttons()).toEqual([
      'Save details for Alex Example', 'Cancel changes for Alex Example',
      'Save details for Sam Sample', 'Cancel changes for Sam Sample',
    ])
  })

  it('F7: says the age is unknown without a birth date, and shows a real age of 0', async () => {
    await open({ ...alex, birth_date: null, age: null, second_adult: { ...sam, birth_date: null, age: null } })
    expect(shown('first')).toEqual({ ...ALEX_SHOWN, 'Birth date': 'Not saved yet', Age: 'Unknown' })
    expect(shown('second')).toEqual({ ...SAM_SHOWN, 'Birth date': 'Not saved yet', Age: 'Unknown' })
    wrapper.unmount()
    await open({ ...alex, age: 0, second_adult: { ...sam, age: 0 } })
    expect(shown('first').Age).toBe('0')
    expect(shown('second').Age).toBe('0')
  })

  it.each([['nothing saved', nothing], ['two complete adults', both]])(
    'profile F20 F21 F22 F23: explains the page with %s', async (_, profile) => {
      await openForms(profile)
      for (const statement of [
        "Anyone with an account in your household can see and change this profile. The Owner badge doesn't change that.",
        'The current profile workflow supports Alberta households with one or two adults.',
        "A complete profile isn't a retirement projection or a finished plan.",
      ]) expect(wrapper.text()).toContain(statement)
      for (const adult of profile.second_adult ? ADULTS : ['first']) {
        expect(part(adult).text()).toContain('We ask for this to show who the plan is for.')
        expect(part(adult).text()).toContain("We ask for this only to work out the person's age.")
      }
    },
  )
})

describe('F10 N5: what each adult is called', () => {
  const named = (first, second) => ({ ...both, name: first, second_adult: { ...sam, name: second } })
  it.each([
    ['different names', named('Alex Example', 'Sam Sample'), ['Alex Example Owner', 'Sam Sample'], ['Alex Example', 'Sam Sample'], 'the other adult, Sam Sample'],
    ['no names', named(null, null), ['No name yet Owner', 'No name yet Other adult'], ['the owner', 'the other adult'], 'the other adult, who has no saved name'],
    ['no owner name', named(null, 'Sam Sample'), ['No name yet Owner', 'Sam Sample'], ['the owner', 'Sam Sample'], 'the other adult, Sam Sample'],
    ['no name for the other', named('Alex Example', null), ['Alex Example Owner', 'No name yet Other adult'], ['Alex Example', 'the other adult'], 'the other adult, who has no saved name'],
    ['the same name', named('Alex Example', 'Alex Example'), ['Alex Example Owner', 'Alex Example Other adult'],
      ['Alex Example (owner)', 'Alex Example (other adult)'], 'the other adult, Alex Example'],
    ['names that only look the same', named('Zoë Example', ' zoe\u0308  EXAMPLE '), ['Zoë Example Owner', 'zoe\u0308 EXAMPLE Other adult'],
      ['Zoë Example (owner)', ' zoe\u0308  EXAMPLE  (other adult)'], 'the other adult,  zoe\u0308  EXAMPLE '],
  ])('with %s', async (_, profile, headings, [first, second], asked) => {
    await open(profile)
    const squeezed = (text) => text.replace(/\s+/g, ' ').trim()
    const shownHeadings = () => wrapper.findAll('h3').map((item) => squeezed(item.text()))
    // The question and its buttons always say the role, and only once.
    const removing = asked.replace(', who has no saved name', '')
    expect(shownHeadings()).toEqual(headings)
    expect(buttons()).toEqual([`Remove ${removing}`, `Edit details for ${first}`, `Edit details for ${second}`])
    await press(`Remove ${removing}`)
    expect(wrapper.get('#removal-question').element.textContent).toBe(`Remove ${asked}?`)
    expect(buttons()).toEqual([`Yes, remove ${removing}`, `Cancel, keep ${removing}`, `Edit details for ${first}`])
    await press(`Cancel, keep ${removing}`)

    for (const adult of ADULTS) await edit(adult)
    expect(shownHeadings()).toEqual(headings)
    expect(buttons()).toEqual([
      `Save details for ${first}`, `Cancel changes for ${first}`, `Save details for ${second}`, `Cancel changes for ${second}`,
    ])
    for (const [adult, name] of [['first', first], ['second', second]]) {
      expect(part(adult).findAll('label').map((item) => item.element.textContent)).toEqual([`Name for ${name}`, 'Day', 'Month', 'Year'])
      expect(part(adult).findAll('label').map(seen)).toEqual(LABELS)
      expect(part(adult).get('legend').element.textContent).toBe(`Birth date for ${name}`)
      expect(seen(part(adult).get('legend'))).toBe('Birth date')
      const titleId = heading(adult).attributes('id')
      expect(part(adult).get('form').attributes('aria-labelledby')).toBe(titleId)
      expect(part(adult).get('[data-slot="card"]').attributes()).toMatchObject({ role: 'group', 'aria-labelledby': titleId })
    }

    // Working and success messages use the same names.
    for (const [adult, name] of [['first', first], ['second', second]]) {
      const answer = later()
      answers[adult === 'first' ? 'first' : 'change'] = () => answer.promise
      await submit(adult)
      expect(part(adult).element.lastElementChild.textContent).toBe(`Saving details for ${name}…`)
      answer.resolve(json(profile))
      await flushPromises()
      expect(part(adult).element.lastElementChild.textContent).toBe(`The details for ${name} were saved.`)
    }
  })

  it.each([
    ['zero-width characters', '\u200b\u2060\ufeff'], ['spaces and a joiner', ' \u200d '], ['a filler letter', '\u3164'],
    ['blank Braille', '\u2800\u2800'], ['direction controls', '\u202e\u202c'],
  ])('F10: a name of only %s is no name anywhere', async (_, unseen) => {
    await open(named(unseen, unseen))
    expect([title('first'), title('second')]).toEqual(['No name yet Owner', 'No name yet Other adult'])
    expect(completeness()).toEqual([
      'This profile is incomplete.', 'The owner is missing a name.', 'The other adult is missing a name.',
    ])
    await press('Remove the other adult')
    expect(wrapper.get('#removal-question').text()).toBe('Remove the other adult, who has no saved name?')
    await press('Cancel, keep the other adult')
    for (const adult of ADULTS) {
      await edit(adult)
      answers[adult === 'first' ? 'first' : 'change'] = () => json({}, 500)
      await submit(adult)
      expect(savedNow(adult).Name).toBe('Not saved yet')
    }
  })

  // What's saved, then what the page shows.
  const TRICKY = [
    ['turned around', '\u202eelpmaxE xelA\u202c', 'elpmaxE xelA'],
    ['with unclosed direction controls', '\u2067\u202eSam\u2066 Sample\u202b', 'Sam Sample'],
    ['with a lookalike letter', '\u0410lex Example', '\u0410lex Example'],
    ['that says it is the owner', 'Alex Example (owner)', 'Alex Example (owner)'],
    ['written right to left', '\u05d3\u05d5\u05d2\u05de\u05d4 \u05dc\u05de\u05e9\u05dc\u200f', '\u05d3\u05d5\u05d2\u05de\u05d4 \u05dc\u05de\u05e9\u05dc\u200f'],
  ]
  it.each(TRICKY)('F13: a name %s is cleaned, kept apart, and removed as the other adult', async (_, saved, name) => {
    const profile = named('Alex Example', saved)
    const who = `the other adult, ${name}`
    // Every place that shows the name keeps it apart from the text around it.
    const apart = (item) => expect(item.findAll('bdi').map((found) => found.element.textContent)).toEqual([name])
    await open(profile)
    expect(title('second')).toBe(name)
    apart(heading('second'))
    expect(buttons()).toEqual([`Remove ${who}`, 'Edit details for Alex Example', `Edit details for ${name}`])
    await press(`Remove ${who}`)
    const question = wrapper.get('#removal-question')
    expect(question.element.textContent).toBe(`Remove ${who}?`)
    apart(question)
    expect(buttons()).toEqual([`Yes, remove ${who}`, `Cancel, keep ${who}`, 'Edit details for Alex Example'])
    await press(`Cancel, keep ${who}`)

    // The field has exactly what's saved, and that's what is sent.
    await edit('second')
    expect(field('second', 'Name').element.value).toBe(saved)
    apart(part('second').get('label'))
    apart(part('second').get('legend'))
    answers.change = () => json({}, 500)
    await submit('second')
    expect(sent('change')[0].body.name).toBe(saved)
    expect(savedNow('second').Name).toBe(name)
    apart(part('second').get('form dl'))
    answers.change = () => json(profile)
    await submit('second')
    expect(status('second')).toBe(`The details for ${name} were saved.`)
    apart(part('second').findAll('[role="status"]').at(-1))

    await press(`Remove ${who}`)
    await press(`Yes, remove ${who}`)
    expect(status('second')).toBe(`The other adult, ${name}, was removed.`)
    apart(part('second').findAll('[role="status"]').at(-1))
  })

  it('F10: matches the names as they show, without direction controls', async () => {
    await open({ ...named('\u202aAlex\u2800Example', '\u2066Alex Example'), birth_date: null, age: null })
    expect(title('first')).toBe('Alex\u2800Example Owner')
    expect(title('second')).toBe('Alex Example Other adult')
    const [, sentence] = wrapper.findAll('section p').filter((item) => item.find('bdi').exists() || item.text().startsWith('This profile'))
    expect(sentence.text()).toBe('Alex\u2800Example (owner) is missing a birth date.')
    expect(sentence.get('bdi').text()).toBe('Alex\u2800Example')
  })

  it('the Owner badge is on the adult stored first, whoever has signed in', async () => {
    for (const username of ['alex', 'sam', 'Sam Sample']) {
      await open(both, username)
      const badges = wrapper.findAll('[role="group"] [data-slot="badge"]')
      expect(badges.map((item) => item.text())).toEqual(['Owner'])
      expect(heading('first').element.contains(badges[0].element)).toBe(true)
      expect(badges[0].get('svg').attributes('aria-hidden')).toBe('true')
      wrapper.unmount()
    }
    await open()
  })

  it('every button starts with the words people see', async () => {
    const check = () => {
      for (const item of wrapper.findAll('button')) expect(nameOf(item).startsWith(item.text())).toBe(true)
    }
    await open(both)
    check()
    await press('Remove the other adult, Sam Sample')
    check()
    await edit('first')
    check()
    wrapper.unmount()
    await open(alex)
    await press('Add another adult')
    check()
  })
})

describe('loading', () => {
  it('says the profile is loading', async () => {
    const answer = later()
    await open(() => answer.promise)
    const area = wrapper.get('[role="status"]')
    expect(area.text()).toBe('Loading…')
    expect(wrapper.find('h3').exists()).toBe(false)
    answer.resolve(json(both))
    await flushPromises()
    expect(area.text()).toBe('')
    expect(wrapper.findAll('h3')).toHaveLength(2)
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
    expect(buttons()).toEqual(['Try again'])
    expect(wrapper.text()).not.toMatch(/missing|incomplete|\bage\b|unknown|not saved yet/i)

    answers.load = () => json(alex)
    await button('Try again').trigger('click')
    expect(document.activeElement.textContent).toBe('Household details')
    await flushPromises()
    expect(wrapper.text()).not.toContain("We couldn't load")
    expect(shown('first')).toEqual(ALEX_SHOWN)
  })
})

describe.each(ADULTS)('the %s adult', (adult) => {
  const other = adult === 'first' ? 'second' : 'first'
  const kind = adult === 'first' ? 'first' : 'change'
  const role = adult === 'first' ? 'owner' : 'other adult'
  const NAME = adult === 'first' ? 'Alex Example' : 'Sam Sample'
  const TYPED = adult === 'first' ? ALEX_TYPED : SAM_TYPED
  const REFUSED = `Nothing was saved this time. Fix the ${role}'s detail marked below.`
  const SAVED = `The details for ${NAME} were saved.`
  const only = (...items) => ({ ...QUIET, [adult]: items })
  // An answer with something changed for this adult.
  const changed = (details) => json(adult === 'first' ? { ...both, ...details } : { ...alex, second_adult: { ...sam, ...details } })

  it.each([
    ['the name', { Name: '' }, { name: '' }, 'a name'],
    ['the birth date', { Day: '', Month: '', Year: '' }, { birth_date: null }, 'a birth date'],
    ['both', BLANK, { name: '', birth_date: null }, 'a name and a birth date'],
  ])('F4: clears %s, and shows it as missing', async (_, cleared, change, missing) => {
    await open(both)
    await edit(adult)
    const { name, birth_date } = adult === 'first' ? alex : sam
    await type(adult, cleared)
    // The API saves blank text as null.
    answers[kind] = (body) => changed({ ...body, name: body.name || null, age: null })
    await submit(adult)
    expect(sent()).toHaveLength(1)
    expect(sent(kind)[0].body).toEqual({ name, birth_date, ...change })
    expect(sent(kind)[0].headers['X-CSRF-Token']).toBe('csrf-token')
    if (adult === 'second') expect(sent(kind)[0].id).toBe(sam.id)
    const [who, subject] = 'Name' in cleared ? [`the ${role}`, `The ${role}`] : [NAME, NAME]
    expect(messages()).toEqual(only(`The details for ${who} were saved.`))
    expect(completeness()).toEqual(['This profile is incomplete.', `${subject} is missing ${missing}.`])
    expect(hasForm(adult)).toBe(false)
    expect(title(adult)).toContain('Name' in cleared ? 'No name yet' : NAME)
  })

  it('N4: Edit focuses the name, and Cancel closes the form, forgets what was typed and focuses Edit', async () => {
    await open(both)
    // Safari doesn't focus a button that's clicked, so this works with and without the focus.
    for (const focus of [true, false]) {
      if (focus) editButton(adult).element.focus()
      else focused().blur()
      await edit(adult)
      expect(focused()).toBe(field(adult, 'Name').element)
      expect(typed(adult)).toEqual(TYPED)
      await type(adult, { Name: 'Robin Example', Year: '1' })
      if (focus) button(`Cancel changes for ${NAME}`).element.focus()
      else focused().blur()
      await press(`Cancel changes for ${NAME}`)
      expect(focused()).toBe(editButton(adult).element)
      expect(shown(adult)).toEqual(adult === 'first' ? ALEX_SHOWN : SAM_SHOWN)
    }
    expect(sent()).toEqual([])
    expect(messages()).toEqual(QUIET)
  })

  it('N4: a save closes the form and focuses Edit, unless the focus is in the other part', async () => {
    const places = [
      ['the Save button', () => button(`Save details for ${NAME}`).element, true],
      ['a field', () => field(adult, 'Year').element, true],
      ['nothing', () => document.body, true],
      ['a field of the other adult', () => field(other, 'Year').element, false],
      ['the Save button of the other adult', () => part(other).get('button[type="submit"]').element, false],
    ]
    for (const [name, place, moves] of places) {
      await openForms(both)
      const answer = later()
      answers[kind] = () => answer.promise
      await submit(adult)
      if (place() === document.body) focused().blur()
      else place().focus()
      const element = focused()
      answer.resolve(json(both))
      await flushPromises()
      expect(hasForm(adult), name).toBe(false)
      expect(hasForm(other), name).toBe(true)
      expect(focused(), name).toBe(moves ? editButton(adult).element : element)
      expect(status(adult), name).toBe(SAVED)
      wrapper.unmount()
    }
    await open()
  })

  it('N4: a refused detail takes the focus only from its own part', async () => {
    await openForms(both)
    const answer = later()
    answers[kind] = () => answer.promise
    await submit(adult)
    field(other, 'Year').element.focus()
    answer.resolve(json({ detail: 'name_too_long' }, 422))
    await flushPromises()
    expect(messages()[adult]).toHaveLength(2)
    expect(focused()).toBe(field(other, 'Year').element)
  })

  it('has the newest saved details when Edit is chosen', async () => {
    await open(both)
    await edit(other)
    answers[other === 'first' ? 'first' : 'change'] = () => changed({ name: 'Robin Example' })
    await submit(other)
    expect(shown(adult).Heading).toContain('Robin Example')
    await press('Edit details for Robin Example')
    expect(typed(adult).Name).toBe('Robin Example')
  })

  it.each([
    [{ Day: '4', Month: '', Year: '' }],
    [{ Day: '', Month: '06', Year: '' }],
    [{ Day: '', Month: '', Year: '1985' }],
    [{ Day: '4', Month: '06', Year: '' }],
    [{ Day: '4', Month: '', Year: '1985' }],
    [{ Day: ' ', Month: '06', Year: '1985' }],
  ])('F6: a birth date with only %o filled in sends nothing', async (date) => {
    await openForms(both)
    const entered = { Name: 'Jordan Sample', ...date }
    await type(adult, entered)
    field(adult, 'Year').element.focus()
    await submit(adult)
    expect(sent()).toEqual([])
    expect(messages()).toEqual(only(REFUSED, 'Enter the day, month and year, or leave all three blank.'))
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
    await openForms(both)
    const entered = { ...typed(adult), ...change }
    const otherTyped = typed(other)
    await type(adult, entered)
    answers[kind] = refusal(code)
    field(adult, 'Year').element.focus()
    await submit(adult)
    expect(messages()).toEqual(only(REFUSED, reason))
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

    // The next try clears them.
    answers[kind] = () => json({}, 400)
    await submit(adult)
    expect(messages()[adult]).toHaveLength(1)
    expect(describedBy(adult, 'Day')).toEqual(["We ask for this only to work out the person's age."])
    answers[kind] = () => json(both)
    await submit(adult)
    expect(messages()).toEqual(only(SAVED))
    expect(typed(other)).toEqual(otherTyped)
  })

  it('N4: brings each result on screen, and keeps the focus after an error', async () => {
    const scrolled = []
    vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (options) {
      const at = document.activeElement.id || document.activeElement.textContent.trim()
      scrolled.push([this.id || this.getAttribute('role'), this.textContent.trim(), options, at])
    })
    const nearest = { block: 'nearest' }
    try {
      await open(both)
      await edit(adult)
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
      expect(scrolled.splice(0)).toEqual([['status', SAVED, nearest, 'Edit']])
      await edit(adult)
      answers[kind] = () => json({}, 401)
      await submit(adult)
      expect(scrolled).toEqual([])
    } finally {
      vi.restoreAllMocks()
    }
  })

  it('F15: a save closes the form with the values that came back', async () => {
    await open(both)
    await edit(adult)
    await type(adult, { Name: '  Jordan Sample ', Day: ' 4 ' })
    answers[kind] = () => changed({ name: 'Jordan Sample' })
    await submit(adult)
    expect(sent()[0].body.name).toBe('  Jordan Sample ')
    expect(sent()[0].body.birth_date).toMatch(/-04$/)
    expect(shown(adult).Heading).toContain('Jordan Sample')
    expect(messages()).toEqual(only('The details for Jordan Sample were saved.'))
  })

  it.each([
    ['the name', { Name: 'Robin Example' }], ['the day', { Day: '9' }],
    ['the month', { Month: '01' }], ['the year', { Year: '1999' }],
  ])('F5: keeps the form open if %s changed while the save ran, and says what is not saved', async (_, since) => {
    await open(both)
    await edit(adult)
    const answer = later()
    answers[kind] = () => answer.promise
    await type(adult, { Name: 'Jordan Sample' })
    await submit(adult)
    field(adult, 'Name').element.focus()
    await type(adult, since)
    answer.resolve(changed({ name: 'Jordan Sample' }))
    await flushPromises()
    expect(messages()).toEqual(only("The details for Jordan Sample were saved. What you've typed since then hasn't been saved."))
    expect(typed(adult)).toEqual({ ...TYPED, Name: 'Jordan Sample', ...since })
    expect(title(adult)).toContain('Jordan Sample')
    expect(focused()).toBe(field(adult, 'Name').element)
    // Saving again sends it, and this time closes the form.
    answers[kind] = () => changed({ name: 'Jordan Sample' })
    await submit(adult)
    expect(sent()).toHaveLength(2)
    expect(hasForm(adult)).toBe(false)
  })

  it('F5: closes the form if a change made while the save ran was undone', async () => {
    await open(both)
    await edit(adult)
    const answer = later()
    answers[kind] = () => answer.promise
    await submit(adult)
    await type(adult, { Name: 'Robin Example' })
    await type(adult, { Name: NAME })
    answer.resolve(json(both))
    await flushPromises()
    expect(messages()).toEqual(only(SAVED))
    expect(hasForm(adult)).toBe(false)
  })

  it('F15: an unknown result shows what is saved now in the form, until the next try', async () => {
    await open(both)
    await edit(adult)
    await type(adult, { Name: 'Jordan Sample' })
    expect(savedNow(adult)).toBeUndefined()
    answers[kind] = () => {
      answers.load = () => changed({ name: null, birth_date: null, age: null })
      return json({}, 500)
    }
    await submit(adult)
    const CANNOT_TELL = `Something went wrong, and we can't tell if the ${role}'s details were saved.`
    expect(messages()).toEqual(only(`${CANNOT_TELL} Compare them with what's saved now before you try again.`))
    expect(savedNow(adult)).toEqual({ Name: 'Not saved yet', 'Birth date': 'Not saved yet' })
    expect(typed(adult)).toEqual({ ...TYPED, Name: 'Jordan Sample' })

    // It isn't shown while the saved profile isn't known, but it is once that loads.
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(adult)
    expect(messages()).toEqual(only(CANNOT_TELL))
    expect(savedNow(adult)).toBeUndefined()
    answers.load = () => json(both)
    await press('Try again')
    expect(savedNow(adult)).toEqual({ Name: NAME, 'Birth date': adult === 'first' ? 'June 4, 1985' : 'November 3, 1992' })
    // A definite answer takes it away.
    answers[kind] = () => json({}, 400)
    await submit(adult)
    expect(savedNow(adult)).toBeUndefined()
  })

  it('F16: does not say there is no name while what is saved is not known', async () => {
    const badge = { first: 'Owner', second: 'Other adult' }[adult]
    const noNames = { ...both, name: null, second_adult: { ...sam, name: null } }
    await open(noNames)
    await edit(adult)
    expect(title(adult)).toBe(`No name yet ${badge}`)
    await type(adult, { Name: 'Jordan Sample' })
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(adult)
    expect(messages()).toEqual(only(`Something went wrong, and we can't tell if the ${role}'s details were saved.`))
    // The badge alone still names the card and the form.
    expect(title(adult)).toBe(badge)
    expect(part(adult).get('form').attributes('aria-labelledby')).toBe(heading(adult).attributes('id'))
    expect(wrapper.text()).not.toMatch(/no name|no saved name|not saved yet/i)
    expect(buttons()).toEqual(['Try again', `Save details for the ${role}`, `Cancel changes for the ${role}`])
    // Once it's known, the page says which it was.
    answers.load = () => json(noNames)
    await press('Try again')
    expect(title(adult)).toBe(`No name yet ${badge}`)
    answers.load = () => json({}, 500)
    await submit(adult)
    answers.load = () => changed({ name: 'Jordan Sample' })
    await press('Try again')
    expect(title(adult)).toContain('Jordan Sample')
  })

  it('F15: only says to compare while what is saved now is there to compare with', async () => {
    const COMPARE = "Compare them with what's saved now before you try again."
    await openForms(both)
    answers[kind] = () => json({}, 500)
    await submit(adult)
    const [unknown] = messages()[adult]
    expect(unknown).toContain(COMPARE)
    // The other adult's save loses the profile, and "Saved now" with it.
    answers[other === 'first' ? 'first' : 'change'] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(other)
    expect(savedNow(adult)).toBeUndefined()
    expect(messages()[adult]).toEqual([unknown.replace(` ${COMPARE}`, '')])
    answers.load = () => json(both)
    await press('Try again')
    expect(savedNow(adult)).toBeDefined()
    expect(messages()[adult]).toEqual([unknown])
  })

  it('keeps an open form when the profile can\'t be loaded, and canceling hides the card until it is', async () => {
    await open(both)
    await edit(adult)
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(adult)
    expect(hasForm(adult)).toBe(true)
    expect(title(adult)).toContain(NAME)
    expect(part(other).find('h3').exists()).toBe(false)
    expect(completeness()).toBeUndefined()
    expect(buttons()).toEqual(['Try again', `Save details for ${NAME}`, `Cancel changes for ${NAME}`])
    await press(`Cancel changes for ${NAME}`)
    expect(buttons()).toEqual(['Try again'])
    expect(wrapper.find('h3').exists()).toBe(false)
    expect(focused()).toBe(wrapper.get('h2').element)
    expect(wrapper.text()).not.toMatch(/missing|incomplete|unknown|not saved yet/i)
    answers.load = () => json(both)
    await press('Try again')
    expect([shown('first'), shown('second')]).toEqual([ALEX_SHOWN, SAM_SHOWN])
  })
})

describe('N4: pressing more than once', () => {
  it('ignores Enter while it is held down, and leaves other keys alone', async () => {
    await openForms(alex)
    const press = (options, target) => {
      const event = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...options })
      target.element.dispatchEvent(event)
      return event.defaultPrevented
    }
    for (const target of [field('first', 'Name'), button('Save details for Alex Example'), button('Cancel changes for Alex Example')]) {
      expect(press({ key: 'Enter' }, target)).toBe(false)
      expect(press({ key: 'Enter', repeat: true }, target)).toBe(true)
      expect(press({ key: 'a', repeat: true }, target)).toBe(false)
    }
  })

  it('ignores the second click of a double-click, whichever button is there by then', async () => {
    await open(both)
    await press('Remove the other adult, Sam Sample')
    await button('Yes, remove the other adult, Sam Sample').trigger('click', { detail: 2 })
    await flushPromises()
    expect(sent()).toEqual([])
    await button('Cancel, keep the other adult, Sam Sample').trigger('click', { detail: 1 })
    await edit('first')
    const second = new MouseEvent('click', { bubbles: true, cancelable: true, detail: 2 })
    button('Save details for Alex Example').element.dispatchEvent(second)
    // So the browser doesn't submit the form.
    expect(second.defaultPrevented).toBe(true)
    // A double-click in a field still selects a word.
    const inField = new MouseEvent('click', { bubbles: true, cancelable: true, detail: 2 })
    field('first', 'Name').element.dispatchEvent(inField)
    expect(inField.defaultPrevented).toBe(false)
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
  await openForms(alex)
  await press('Add another adult')
  for (const adult of ADULTS) {
    await type(adult, { Name: 'Jordan Sample', Day: '30', Month: '02', Year: '1990' })
    for (const label of LABELS) {
      expect(field(adult, label).attributes('autocomplete')).toBe('off')
      expect(field(adult, label).attributes()).not.toHaveProperty('name')
    }
  }
  expect(kept()).toEqual(before)
  answers.add = refusal('birth_date_not_real')
  await submit('second')
  answers.add = (body) => json({ ...alex, second_adult: { ...body, age: 37 } })
  await submit('second')
  await edit('second')
  await submit('second')
  await submit('first')
  expect(sent().map(({ kind }) => kind)).toEqual(['add', 'add', 'change', 'first'])
  expect(kept()).toEqual(before)
  for (const [url] of fetch.mock.calls) {
    expect(new URL(url).search).toBe('')
    expect(String(url)).not.toMatch(/jordan|1990/i)
  }
})

it('N4 N5: uses ordinary labelled controls in reading order, and Enter saves', async () => {
  await openForms(alex)
  await press('Add another adult')
  const controls = wrapper.findAll('input, select, textarea, button, a, [tabindex="0"]')
  expect(controls.map((item) => item.element)).toEqual([
    ...LABELS.map((label) => field('first', label).element),
    button('Save details for Alex Example').element,
    button('Cancel changes for Alex Example').element,
    ...LABELS.map((label) => field('second', label).element),
    button('Add another adult').element,
    button('Cancel adding another adult').element,
  ])
  expect(field('second', 'Month').findAll('option').map((item) => item.text())).toEqual([
    'Choose', 'January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December',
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
  expect(status('second')).toBe('The other adult was added.')
})
