import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  alex, answers, both, button, describedBy, field, jordan, json, later, messages, nothing, open, part,
  press, refusal, sam, saved, savedCard, sent, startServer, status, stopServer, submit, type, typed, wrapper,
} from './screenTestTools.js'

// Tests of adding a second adult, and of requests for one adult while the other's form is
// open. Test names start with the criteria they cover.
const SAM_TYPED = { Name: 'Sam Sample', Day: '3', Month: '11', Year: '1992' }
const ALREADY = "There's already a second adult in What's saved. Copy anything you want to keep, then cancel to see and change their details."
const STILL_WORKING = 'Wellspent is still working on something else. Try again in a moment.'
const COULD_NOT_LOAD = "We couldn't load the saved profile."
const QUIET = { first: [], second: [], line: '' }
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

const withJordan = { ...alex, second_adult: jordan }
const notSaved = (adult) => `The ${adult} adult's details weren't saved this time.`
const cannotTell = (adult) => `Something went wrong, and we can't tell if the ${adult} adult's details were saved.`
const checkFirst = (adult) => `${cannotTell(adult)} Check What's saved before you try again.`

// The three changes: saving the first adult, adding the second, and saving the second.
const CHANGES = {
  first: { adult: 'first', opened: both, button: 'Save first adult', doing: 'Saving the first adult…', done: "The first adult's details were saved." },
  add: { adult: 'second', opened: alex, button: 'Add second adult', doing: 'Adding the second adult…', done: 'The second adult was added.' },
  change: { adult: 'second', opened: both, button: 'Save second adult', doing: 'Saving the second adult…', done: "The second adult's details were saved." },
}
const KINDS = Object.keys(CHANGES)

async function openAdding(profile = alex, entered = SAM_TYPED) {
  await open(profile)
  await press('Add a second adult')
  await type('second', entered)
}

async function openFor(kind) {
  if (kind === 'add') await openAdding(alex)
  else await open(both)
}

const only = (adult, ...shown) => ({ ...QUIET, [adult]: shown })
const focused = () => document.activeElement

beforeEach(startServer)
afterEach(() => {
  stopServer()
  vi.useRealTimers()
})

describe('adding', () => {
  it.each([
    ['both details', SAM_TYPED],
    ['no name', { ...SAM_TYPED, Name: '' }],
    ['no birth date', { Name: 'Sam Sample' }],
    ['neither detail', {}],
  ].flatMap(([name, entered]) => [[name, 'nobody', nothing, entered], [name, 'a first adult', alex, entered]]))(
    'F1: with %s, and %s saved', async (_, __, profile, entered) => {
      await openAdding(profile, entered)
      const before = typed('second')
      let answer
      answers.add = (body) => {
        answer = { ...profile, second_adult: { ...body, name: body.name || null, age: body.birth_date && 34 } }
        return json(answer)
      }
      await submit('second')
      expect(sent()).toHaveLength(1)
      const { kind, body, headers } = sent()[0]
      expect(kind).toBe('add')
      expect(Object.keys(body).sort()).toEqual(['birth_date', 'id', 'name'])
      expect(body.id).toMatch(UUID)
      expect(body.name).toBe(entered.Name ?? '')
      expect(body.birth_date).toBe(entered.Day ? '1992-11-03' : null)
      expect(headers['X-CSRF-Token']).toBe('csrf-token')
      expect(messages()).toEqual(only('second', 'The second adult was added.'))
      expect(saved().adults['Second adult'].Age).toBe(entered.Day ? '34' : 'Unknown')
      expect(typed('second')).toEqual(before)

      // The same form now changes that adult.
      expect(button('Add second adult')).toBeUndefined()
      expect(button('Cancel adding second adult')).toBeUndefined()
      await press('Save second adult')
      await submit('second')
      expect(sent().at(-1)).toMatchObject({ kind: 'change', id: body.id })
    },
  )

  it('F11 F17: always says it gives no account, and offers to add only when nobody is there', async () => {
    const NO_ACCOUNT = "Adding someone here doesn't give them an account to sign in with."
    const OFFER = "If you're planning with someone, you can add them here."
    await open(alex)
    expect(part('second').text()).toContain(NO_ACCOUNT)
    expect(part('second').text()).toContain(OFFER)
    expect(savedCard().text()).not.toContain('Second')
    await press('Add a second adult')
    expect(part('second').text()).toContain(NO_ACCOUNT)
    expect(part('second').text()).not.toContain(OFFER)
    expect(button('Add a second adult')).toBeUndefined()
    expect(typed('second')).toEqual({ Name: '', Day: '', Month: '', Year: '' })
    await submit('second')
    expect(part('second').text()).toContain(NO_ACCOUNT)
    expect(part('second').text()).not.toContain(OFFER)
    expect(button('Add a second adult')).toBeUndefined()
    // Nobody can be removed yet.
    expect(wrapper.text()).not.toMatch(/remove/i)
  })

  it('N4: moves the focus to the heading when the form opens or is canceled', async () => {
    await open(alex)
    const heading = part('second').get('h3').element
    button('Add a second adult').element.focus()
    await press('Add a second adult')
    expect(focused()).toBe(heading)
    await type('second', SAM_TYPED)
    button('Cancel adding second adult').element.focus()
    await press('Cancel adding second adult')
    expect(focused()).toBe(heading)
    expect(sent()).toEqual([])
    expect(messages()).toEqual(QUIET)
    // What was typed is gone, and the next form is for someone else.
    await press('Add a second adult')
    expect(typed('second').Name).toBe('')
  })

  it('N4: moves the focus to the heading in a browser that does not focus a clicked button', async () => {
    await open(alex)
    const heading = part('second').get('h3').element
    for (const label of ['Add a second adult', 'Cancel adding second adult']) {
      focused().blur()
      await press(label)
      expect(focused()).toBe(heading)
    }
  })

  it.each(['button', 'field'])('N4: keeps the focus on the %s after adding', async (place) => {
    await openAdding()
    const element = place === 'button' ? button('Add second adult').element : field('second', 'Year').element
    element.focus()
    await submit('second')
    expect(status('second')).toBe('The second adult was added.')
    expect(focused()).toBe(element)
    expect(element.isConnected).toBe(true)
  })

  it('N4: does not lose the focus when the button that has it goes', async () => {
    await openAdding()
    const answer = later()
    answers.add = () => answer.promise
    await submit('second')
    button('Cancel adding second adult').element.focus()
    answer.resolve(json({ ...alex, second_adult: { ...sam, id: sent('add')[0].body.id } }))
    await flushPromises()
    expect(focused()).toBe(part('second').get('h3').element)
  })

  it('each new form has its own id', async () => {
    await openAdding()
    answers.add = refusal('name_too_long')
    await submit('second')
    await submit('second')
    await press('Cancel adding second adult')
    expect(messages()).toEqual(QUIET)
    await press('Add a second adult')
    await submit('second')
    const [first, again, next] = sent('add').map(({ body }) => body.id)
    expect(again).toBe(first)
    expect(next).not.toBe(first)
  })
})

describe('telling the two adults apart', () => {
  it.each([
    ['no names', { ...nothing, second_adult: { ...sam, name: null } }],
    ['the same name', { ...both, second_adult: { ...sam, name: alex.name } }],
  ])('F10 N5: every heading, label, group and button says which adult it is for, with %s', async (_, profile) => {
    await open(profile)
    const texts = (selector) => wrapper.findAll(selector).map((item) => item.text())
    expect(texts('h3')).toEqual(["What's saved", 'First adult', 'Second adult'])
    expect(savedCard().findAll('h4').map((item) => item.text())).toEqual(['First adult', 'Second adult'])
    expect(texts('legend')).toEqual(["First adult's birth date", "Second adult's birth date"])
    expect(texts('label')).toEqual([
      "First adult's name", 'Day', 'Month', 'Year', "Second adult's name", 'Day', 'Month', 'Year',
    ])
    expect(texts('button')).toEqual(['Save first adult', 'Save second adult'])
    const names = wrapper.findAll('form').map((form) => document.getElementById(form.attributes('aria-labelledby')).textContent)
    expect(names).toEqual(['First adult', 'Second adult'])
  })

  it('N5: every id is used once, and each error is linked to its own field', async () => {
    await openAdding()
    answers.first = refusal('name_too_long')
    answers.add = refusal('birth_date_not_real')
    await submit('first')
    await submit('second')
    const ids = wrapper.findAll('[id]').map((item) => item.attributes('id'))
    expect(new Set(ids).size).toBe(ids.length)
    expect(describedBy('first', 'Name')).toEqual(['Use 100 characters or fewer.', 'We ask for this to show who the plan is for.'])
    expect(describedBy('second', 'Name')).toEqual(['We ask for this to show who the plan is for.'])
    expect(describedBy('first', 'Day')).toEqual(["We ask for this only to work out the person's age."])
    for (const label of ['Day', 'Month', 'Year']) {
      expect(describedBy('second', label)[0]).toBe('Enter a real date. Use four digits for the year.')
    }
  })
})

describe('keeping what is typed', () => {
  const EDITED = { Name: 'Robin Example', Day: '31', Month: '02', Year: '19' }

  it.each([
    ['works', undefined],
    ['is refused', refusal('birth_date_not_real')],
    ['fails', () => json({}, 500)],
    ['finds someone else', () => json({}, 409)],
  ])('F5: keeps the first adult\'s text when adding %s', async (_, answer) => {
    await openAdding()
    await type('first', EDITED)
    if (answer) answers.add = answer
    await submit('second')
    expect(typed('first')).toEqual(EDITED)
    expect(typed('second')).toEqual(SAM_TYPED)
  })

  it.each([
    ['works', undefined],
    ['is refused', refusal('birth_date_not_real')],
    ['fails', () => json({}, 500)],
  ])('F5: keeps both adults\' text when saving either one %s', async (_, answer) => {
    await open(both)
    await type('first', EDITED)
    await type('second', { ...SAM_TYPED, Name: 'Jordan Sample' })
    if (answer) Object.assign(answers, { first: answer, change: answer })
    await submit('second')
    expect(typed('first')).toEqual(EDITED)
    await type('second', EDITED)
    await type('first', SAM_TYPED)
    await submit('first')
    expect(typed('second')).toEqual(EDITED)
    expect(typed('first')).toEqual(SAM_TYPED)
  })

  it('F5: keeps the first adult\'s text when opening and canceling an add', async () => {
    await open(alex)
    await type('first', EDITED)
    await press('Add a second adult')
    await press('Cancel adding second adult')
    expect(typed('first')).toEqual(EDITED)
  })

  it('F5 F12: keeps an add form when saving the first adult finds that someone else was added', async () => {
    await openAdding()
    answers.first = () => json(withJordan)
    await submit('first')
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(messages()).toEqual({ ...only('first', CHANGES.first.done), line: ALREADY })
    expect(saved().adults['Second adult'].Name).toBe('Jordan Sample')
    await press('Cancel adding second adult')
    expect(typed('second').Name).toBe('Jordan Sample')
    expect(messages()).toEqual(QUIET)
    expect(button('Save second adult')).toBeDefined()
  })

  it('F8: What\'s saved shows a newer change to the other adult', async () => {
    await open(both)
    answers.first = () => json({ ...both, second_adult: { ...sam, name: 'Sam Newer' } })
    await submit('first')
    expect(saved().adults['Second adult'].Name).toBe('Sam Newer')
    expect(typed('second').Name).toBe('Sam Sample')
  })
})

describe('someone else was added first', () => {
  it('F12 N5: a 409 shows them, keeps what was typed, and canceling opens their form', async () => {
    await openAdding()
    answers.add = () => json({ detail: 'second_adult_exists' }, 409)
    answers.load = () => json(withJordan)
    const area = part('second').get('form [role="status"]').element
    expect(area.textContent.trim()).toBe('')
    const shown = []
    const observer = new MutationObserver(() => { shown.push(area.textContent.trim()) })
    observer.observe(area, { childList: true, subtree: true, characterData: true })

    for (let tries = 1; tries <= 2; tries += 1) {
      await submit('second')
      expect(messages()).toEqual({ ...only('second', notSaved('second')), line: ALREADY })
      expect(typed('second')).toEqual(SAM_TYPED)
      expect(saved().adults['Second adult'].Name).toBe('Jordan Sample')
      expect(sent('add')).toHaveLength(tries)
      expect(sent('load')).toHaveLength(1 + tries)
    }
    // It's the same area each time, and it was emptied before the second try, so it's read out again.
    expect(part('second').get('form [role="status"]').element).toBe(area)
    expect(shown).toEqual([ALREADY, '', ALREADY])
    observer.disconnect()
    // The line comes after the alert.
    const [alert] = part('second').findAll('[role="alert"]')
    expect(alert.element.compareDocumentPosition(area)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)

    await press('Cancel adding second adult')
    expect(typed('second')).toEqual({ Name: 'Jordan Sample', Day: '20', Month: '04', Year: '1990' })
    expect(messages()).toEqual(QUIET)
    await submit('second')
    expect(sent().at(-1)).toMatchObject({ kind: 'change', id: jordan.id })
  })

  it('F12: an unknown result can find them too', async () => {
    await openAdding()
    answers.add = () => json({}, 500)
    answers.load = () => json(withJordan)
    await submit('second')
    expect(messages()).toEqual({ ...only('second', checkFirst('second')), line: ALREADY })
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(button('Add second adult')).toBeDefined()
  })

  it('F15: an answer about someone else does not count as added', async () => {
    await openAdding()
    answers.add = () => json(withJordan)
    answers.load = () => json(withJordan)
    await submit('second')
    expect(messages()).toEqual({ ...only('second', checkFirst('second')), line: ALREADY })
  })
})

describe.each(KINDS)('F15: the messages after "%s"', (kind) => {
  const { adult, button: label, done, doing, opened } = CHANGES[kind]
  const refused = `Nothing was saved this time. Fix the ${adult} adult's detail marked below.`

  it.each([
    ['422 with a code', refusal('name_too_long'), [refused, 'Use 100 characters or fewer.'], 0],
    ['403', () => json({ detail: 'Alex' }, 403), [`${notSaved(adult)} Copy anything you want to keep, refresh the page and try again.`], 0],
    ['400', () => json({}, 400), [notSaved(adult)], 0],
    ['404', () => json({ detail: 'second_adult_not_found' }, 404), [notSaved(adult)], 1],
    ['409', () => json({ detail: 'second_adult_exists' }, 409), [notSaved(adult)], 1],
    ['413', () => new Response('<html>', { status: 413 }), [notSaved(adult)], 0],
    ['422 invalid_request', refusal('invalid_request'), [notSaved(adult)], 0],
    ['422 with an unknown code', refusal('toString'), [notSaved(adult)], 0],
    ['422 with a list', () => json({ detail: [{ input: 'Alex' }] }, 422), [notSaved(adult)], 0],
    ['500', () => new Response('Alex', { status: 500 }), [checkFirst(adult)], 1],
    ['502', () => new Response('<html>', { status: 502 }), [checkFirst(adult)], 1],
    ['504', () => new Response('<html>', { status: 504 }), [checkFirst(adult)], 1],
    ['500 with a known code', () => json({ detail: 'name_too_long' }, 500), [checkFirst(adult)], 1],
    ['an unreadable answer', () => new Response('<html>', { status: 200 }), [checkFirst(adult)], 1],
    ['an answer without the second adult', () => json({ name: null, birth_date: null, age: null }), [checkFirst(adult)], 1],
    ['no connection', () => { throw new TypeError('Failed to fetch') }, [checkFirst(adult)], 1],
  ])('%s', async (_, answer, shown, loads) => {
    await openFor(kind)
    const entered = { Name: 'Jordan Sample', Day: '30', Month: '02', Year: '1990' }
    await type(adult, entered)
    answers[kind] = answer
    await submit(adult)
    // The exact messages also show that nothing typed is repeated, and nothing else is said.
    expect(messages()).toEqual(only(adult, ...shown))
    expect(typed(adult)).toEqual(entered)
    expect(sent('load')).toHaveLength(1 + loads)
    expect(saved().adults).toMatchObject({ 'First adult': { Name: 'Alex Example' } })
    expect(wrapper.emitted('session-error')).toBeUndefined()
    // Trying again can work.
    answers[kind] = kind === 'add' ? (body) => json({ ...alex, second_adult: { ...body, age: 37 } }) : () => json(both)
    await submit(adult)
    expect(messages()).toEqual(only(adult, done))
  })

  it('says when the profile could not be loaded either', async () => {
    await openFor(kind)
    const entered = typed(adult)
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(adult)
    expect(messages()).toEqual(only(adult, cannotTell(adult)))
    expect(savedCard()).toBeUndefined()
    expect(wrapper.text()).toContain(COULD_NOT_LOAD)
    expect(button('Add a second adult')).toBeUndefined()
    expect(typed(adult)).toEqual(entered)

    // The error stays until something in its own part is chosen.
    answers.load = () => json(opened)
    await press('Try again')
    expect(wrapper.text()).not.toContain(COULD_NOT_LOAD)
    expect(savedCard()).toBeDefined()
    expect(messages()).toEqual(only(adult, cannotTell(adult)))
    expect(typed(adult)).toEqual(entered)
  })

  it('a 401 goes to the app, and nothing more is sent', async () => {
    await openFor(kind)
    answers[kind] = () => json({ detail: 'Not authenticated' }, 401)
    await submit(adult)
    expect(wrapper.emitted('session-error')).toHaveLength(1)
    expect(wrapper.emitted('session-error')[0][0].status).toBe(401)
    expect(messages()).toEqual(QUIET)
    const calls = fetch.mock.calls.length
    await submit('first')
    await submit('second')
    expect(fetch.mock.calls).toHaveLength(calls)
    expect(messages()).toEqual(QUIET)
  })

  it('a 401 while loading the profile again goes to the app too', async () => {
    await openFor(kind)
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 401)
    await submit(adult)
    expect(wrapper.emitted('session-error')).toHaveLength(1)
    expect(messages()).toEqual(QUIET)
  })

  it('N5: a repeated error is a new alert, so it is read out again', async () => {
    await openFor(kind)
    await type(adult, { Day: '' })
    await submit(adult)
    const alert = part(adult).get('[role="alert"]').element
    await submit(adult)
    expect(part(adult).get('[role="alert"]').text()).toBe(alert.textContent.trim())
    expect(part(adult).get('[role="alert"]').element).not.toBe(alert)
  })

  it('nothing else can start while it runs', async () => {
    await openFor(kind)
    const [change, loading] = [later(), later()]
    answers[kind] = () => change.promise
    answers.load = () => loading.promise
    const pressed = button(label).element
    pressed.focus()
    await submit(adult)

    for (const running of [change, loading]) {
      expect(status(adult)).toBe(doing)
      const buttons = wrapper.findAll('button')
      expect(buttons.map((item) => item.text())).toContain(label)
      for (const item of buttons) {
        expect(item.attributes('aria-disabled')).toBe('true')
        expect(item.classes()).toContain('aria-disabled:opacity-50')
        expect(item.attributes()).not.toHaveProperty('disabled')
      }
      const calls = fetch.mock.calls.length
      for (const item of buttons) await item.trigger('click')
      await submit('first')
      await submit('second')
      expect(fetch.mock.calls).toHaveLength(calls)
      // The other adult's part says to try again. This one still says what's happening.
      const other = adult === 'first' ? 'second' : 'first'
      expect(messages()).toEqual({ ...only(adult, doing), [other]: [STILL_WORKING] })
      expect(focused()).toBe(pressed)
      running.resolve(json(opened, running === change ? 500 : 200))
      await flushPromises()
    }
    // That line goes when the request ends.
    expect(messages()).toEqual(only(adult, checkFirst(adult)))
    for (const item of wrapper.findAll('button')) expect(item.attributes()).not.toHaveProperty('aria-disabled')
  })

  it('stops waiting after 20 seconds for each answer, and ignores late ones', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await openFor(kind)
    expect(vi.getTimerCount()).toBe(0)
    const [change, loading] = [later(), later()]
    answers[kind] = () => change.promise
    answers.load = () => loading.promise
    await submit(adult)
    const entered = { Name: 'Jordan Sample', Day: '4', Month: '05', Year: '1990' }
    await type(adult, entered)
    await vi.advanceTimersByTimeAsync(19_999)
    expect(sent('load')).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(sent('load')).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(19_999)
    expect(button(label).attributes('aria-disabled')).toBe('true')
    await vi.advanceTimersByTimeAsync(1)
    expect(button(label).attributes()).not.toHaveProperty('aria-disabled')
    expect(messages()).toEqual(only(adult, cannotTell(adult)))
    expect(wrapper.text()).toContain(COULD_NOT_LOAD)
    expect(typed(adult)).toEqual(entered)

    const before = wrapper.html()
    const id = kind === 'add' ? sent('add')[0].body.id : sam.id
    change.resolve(json({ ...both, second_adult: { ...sam, id } }))
    loading.resolve(json(both))
    await flushPromises()
    expect(wrapper.html()).toBe(before)
    expect(vi.getTimerCount()).toBe(0)
  })
})

describe('after an unknown add', () => {
  it('F15: finding them keeps the message, and the button then saves', async () => {
    await openAdding()
    answers.add = (body) => {
      answers.load = () => json({ ...alex, second_adult: { ...body, age: 34 } })
      return json({}, 500)
    }
    await submit('second')
    expect(messages()).toEqual(only('second', checkFirst('second')))
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(saved().adults['Second adult'].Name).toBe('Sam Sample')
    expect(button('Add second adult')).toBeUndefined()
    await submit('second')
    expect(sent().map(({ kind }) => kind)).toEqual(['add', 'change'])
    expect(sent('change')[0].id).toBe(sent('add')[0].body.id)
    expect(messages()).toEqual(only('second', CHANGES.change.done))
  })

  it('F15: canceling with nothing loaded offers no Add button until the profile loads', async () => {
    await openAdding()
    answers.add = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit('second')
    await press('Cancel adding second adult')
    expect(messages()).toEqual(QUIET)
    expect(button('Add a second adult')).toBeUndefined()
    answers.load = () => json(both)
    await press('Try again')
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(button('Save second adult')).toBeDefined()
  })
})

describe('F15: old messages', () => {
  it('a new action clears every success, and only its own part\'s error', async () => {
    await open(both)
    await submit('first')
    expect(messages()).toEqual(only('first', CHANGES.first.done))
    answers.change = () => json({}, 403)
    await submit('second')
    const secondError = messages().second
    expect(messages()).toEqual({ ...QUIET, second: secondError })
    expect(secondError).toHaveLength(1)
    answers.first = refusal('name_too_long')
    await submit('first')
    expect(messages().second).toEqual(secondError)
    expect(messages().first).toHaveLength(2)
    answers.first = () => json({}, 400)
    await submit('first')
    expect(messages()).toEqual({ first: [notSaved('first')], second: secondError, line: '' })
  })

  it('opening and canceling an add clear a success', async () => {
    await open(alex)
    for (const label of ['Add a second adult', 'Cancel adding second adult']) {
      await submit('first')
      expect(status('first')).toBe(CHANGES.first.done)
      await press(label)
      expect(messages()).toEqual(QUIET)
    }
  })
})

it('F15: a request that ends after the page closes shows and sends nothing', async () => {
  await openAdding()
  const answer = later()
  answers.add = () => answer.promise
  await submit('second')
  const calls = fetch.mock.calls.length
  wrapper.unmount()
  answer.resolve(json({}, 500))
  await flushPromises()
  expect(fetch.mock.calls).toHaveLength(calls)
  expect(wrapper.emitted('session-error')).toBeUndefined()
})
