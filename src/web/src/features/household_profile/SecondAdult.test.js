import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ADULTS, alex, answers, both, button, buttons, completeness, describedBy, edit, editButton, field, hasForm, heading,
  jordan, json, later, messages, nameOf, nothing, open, openForms, part, press, refusal, sam, savedNow, sent, shown,
  startServer, status, stopServer, submit, title, type, typed, wrapper,
} from './screenTestTools.js'

// Tests of adding a second adult, and of requests for one adult while the other's form is
// open. Test names start with the criteria they cover.
const SAM_TYPED = { Name: 'Sam Sample', Day: '3', Month: '11', Year: '1992' }
const OPEN_ADD = 'Add another adult'
const CANCEL_ADD = 'Cancel adding another adult'
const ALREADY = "There's already another adult in this profile. Copy anything you want to keep, then cancel to see their details."
const STILL_WORKING = 'Wellspent is still working on something else. Try again in a moment.'
const COULD_NOT_LOAD = "We couldn't load the saved profile."
const COMPARE = "Compare them with what's saved now before you try again."
const NOT_THERE = "They weren't in the profile when we checked."
const QUIET = { first: [], second: [], line: '' }
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

const withJordan = { ...alex, second_adult: jordan }

// The three changes: saving the first adult, adding the second, and saving the second.
const CHANGES = {
  first: {
    adult: 'first', opened: both, button: 'Save details for Alex Example', doing: 'Saving details for Alex Example…',
    done: 'The details for Alex Example were saved.',
    refused: "Nothing was saved this time. Fix the owner's detail marked below.",
    failed: "The owner's details weren't saved this time.",
    unknown: "Something went wrong, and we can't tell if the owner's details were saved.",
    found: COMPARE,
  },
  add: {
    adult: 'second', opened: alex, button: OPEN_ADD, doing: 'Adding another adult…', done: 'Sam Sample was added.',
    refused: "Nothing was saved this time. Fix the detail marked below for the adult you're adding.",
    failed: "The adult you're adding wasn't saved this time.",
    unknown: "Something went wrong, and we can't tell if the adult you're adding was saved.",
    found: NOT_THERE,
  },
  change: {
    adult: 'second', opened: both, button: 'Save details for Sam Sample', doing: 'Saving details for Sam Sample…',
    done: 'The details for Sam Sample were saved.',
    refused: "Nothing was saved this time. Fix the other adult's detail marked below.",
    failed: "The other adult's details weren't saved this time.",
    unknown: "Something went wrong, and we can't tell if the other adult's details were saved.",
    found: COMPARE,
  },
}
const KINDS = Object.keys(CHANGES)

// Opens the page with an add form, and the first adult's form too if it's asked for.
async function openAdding(profile = alex, entered = SAM_TYPED, both = false) {
  await open(profile)
  if (both) await edit('first')
  await press(OPEN_ADD)
  await type('second', entered)
}

async function openFor(kind) {
  if (kind === 'add') await openAdding()
  else await openForms(both, [CHANGES[kind].adult])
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
      const name = entered.Name ? 'Sam Sample' : 'The other adult'
      expect(messages()).toEqual(only('second', `${name} was added.`))
      expect(hasForm('second')).toBe(false)
      expect(shown('second')).toEqual({
        Heading: entered.Name ? 'Sam Sample' : 'No name yet Other adult',
        'Birth date': entered.Day ? 'November 3, 1992' : 'Not saved yet',
        Age: entered.Day ? '34' : 'Unknown',
      })
      expect(button(OPEN_ADD)).toBeUndefined()

      // Their card now changes that adult.
      await edit('second')
      await submit('second')
      expect(sent().at(-1)).toMatchObject({ kind: 'change', id: body.id })
    },
  )

  it('F11 F17: always says it gives no account, and offers to add only when nobody is there', async () => {
    const NO_ACCOUNT = "Adding someone here doesn't give them an account to sign in with."
    const OFFER = "If you're planning with someone, you can add them here."
    await open(alex)
    expect(wrapper.get('[aria-label="Current household record"]').text()).toContain(`${OFFER} ${NO_ACCOUNT}`)
    expect(button(OPEN_ADD).element.closest('[data-profile-actions]')).not.toBeNull()
    expect(completeness()).toEqual(['This profile is complete.'])
    await press(OPEN_ADD)
    expect(title('second')).toBe('Add another adult')
    expect(part('second').text()).toContain(NO_ACCOUNT)
    expect(part('second').text()).not.toContain(OFFER)
    expect(typed('second')).toEqual({ Name: '', Day: '', Month: '', Year: '' })
    // The one button with that name now adds them.
    expect(wrapper.findAll('button').filter((item) => nameOf(item) === OPEN_ADD).map((item) => item.text())).toEqual(['Add'])
    // Who's being added is said where the fields are named.
    expect(part('second').get('label').element.textContent).toBe("Name for the adult you're adding")
    expect(part('second').get('legend').element.textContent).toBe("Birth date for the adult you're adding")
    await submit('second')
    expect(part('second').text()).not.toContain(OFFER)
    expect(button(OPEN_ADD)).toBeUndefined()
  })

  it.each([true, false])('N4: moves the focus to the heading, then back to the button (button focused: %s)', async (focus) => {
    // Safari doesn't focus a button that's clicked.
    const at = (name) => (focus ? button(name).element.focus() : focused().blur())
    await open(alex)
    at(OPEN_ADD)
    await press(OPEN_ADD)
    expect(focused()).toBe(heading('second').element)
    await type('second', SAM_TYPED)
    at(CANCEL_ADD)
    await press(CANCEL_ADD)
    expect(focused()).toBe(button(OPEN_ADD).element)
    expect(sent()).toEqual([])
    expect(messages()).toEqual(QUIET)
    // What was typed is gone, and the next form is for someone else.
    await press(OPEN_ADD)
    expect(typed('second').Name).toBe('')
  })

  it.each([
    ['the Add button', () => button(OPEN_ADD).element, true],
    ['a field', () => field('second', 'Year').element, true],
    ['the first adult\'s field', () => field('first', 'Year').element, false],
  ])('N4: after adding with the focus on %s, focuses Edit unless that takes it from the other part', async (_, place, moves) => {
    await openAdding(alex, SAM_TYPED, true)
    const element = place()
    element.focus()
    await submit('second')
    expect(status('second')).toBe('Sam Sample was added.')
    expect(focused()).toBe(moves ? editButton('second').element : element)
  })

  it('F5: if more was typed while adding, the form stays open and now changes them', async () => {
    await openAdding()
    const answer = later()
    answers.add = () => answer.promise
    await submit('second')
    await type('second', { Name: 'Robin Example' })
    const { id } = sent('add')[0].body
    answer.resolve(json({ ...alex, second_adult: { ...sam, id } }))
    await flushPromises()
    expect(messages()).toEqual(only('second', "Sam Sample was added. What you've typed since then hasn't been saved."))
    expect(title('second')).toBe('Sam Sample')
    expect(typed('second')).toEqual({ ...SAM_TYPED, Name: 'Robin Example' })
    await submit('second')
    expect(sent().at(-1)).toMatchObject({ kind: 'change', id, body: { name: 'Robin Example' } })
  })

  it('each new form has its own id', async () => {
    await openAdding()
    answers.add = refusal('name_too_long')
    await submit('second')
    await submit('second')
    await press(CANCEL_ADD)
    expect(messages()).toEqual(QUIET)
    await press(OPEN_ADD)
    await submit('second')
    const [first, again, next] = sent('add').map(({ body }) => body.id)
    expect(again).toBe(first)
    expect(next).not.toBe(first)
  })
})

describe('telling the two adults apart', () => {
  it('N5: every id is used once, and each error is linked to its own field', async () => {
    await openAdding(alex, SAM_TYPED, true)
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
    await openAdding(alex, SAM_TYPED, true)
    await type('first', EDITED)
    if (answer) answers.add = answer
    await submit('second')
    expect(typed('first')).toEqual(EDITED)
    if (answer) expect(typed('second')).toEqual(SAM_TYPED)
    else expect(shown('second').Heading).toBe('Sam Sample')
  })

  it.each([
    ['works', undefined],
    ['is refused', refusal('birth_date_not_real')],
    ['fails', () => json({}, 500)],
  ])('F5: keeps the other adult\'s text when saving either one %s', async (_, answer) => {
    for (const adult of ADULTS) {
      const other = adult === 'first' ? 'second' : 'first'
      await openForms(both)
      await type(other, EDITED)
      if (answer) Object.assign(answers, { first: answer, change: answer })
      await type(adult, SAM_TYPED)
      await submit(adult)
      expect(sent()).toHaveLength(1)
      expect(typed(other)).toEqual(EDITED)
      expect(hasForm(adult)).toBe(Boolean(answer))
      if (answer) expect(typed(adult)).toEqual(SAM_TYPED)
      wrapper.unmount()
      startServer()
    }
    await open()
  })

  it('F5: keeps the first adult\'s text when opening and canceling anything of the second\'s', async () => {
    await open(alex)
    await edit('first')
    await type('first', EDITED)
    await press(OPEN_ADD)
    await press(CANCEL_ADD)
    expect(typed('first')).toEqual(EDITED)
    wrapper.unmount()

    await openForms(both)
    await type('first', EDITED)
    for (const name of ['Cancel changes for Sam Sample', 'Remove the other adult, Sam Sample', 'Cancel, keep the other adult, Sam Sample', 'Remove the other adult, Sam Sample', 'Yes, remove the other adult, Sam Sample']) {
      await press(name)
      expect(typed('first')).toEqual(EDITED)
    }
    expect(status('second')).toBe('The other adult, Sam Sample, was removed.')
  })

  it('F5: keeps the second adult\'s text when opening and canceling the first\'s form', async () => {
    await openForms(both, ['second'])
    await type('second', EDITED)
    await edit('first')
    await press('Cancel changes for Alex Example')
    expect(typed('second')).toEqual(EDITED)
  })

  it('F5 F12: keeps an add form when saving the first adult finds that someone else was added', async () => {
    await openAdding(alex, SAM_TYPED, true)
    answers.first = () => json(withJordan)
    await submit('first')
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(messages()).toEqual({ ...only('first', CHANGES.first.done), line: ALREADY })
    await press(CANCEL_ADD)
    expect(shown('second').Heading).toBe('Jordan Sample')
    expect(focused()).toBe(editButton('second').element)
    expect(messages()).toEqual(QUIET)
  })

  it('F8: a newer change to the other adult shows in their heading, and not in what is typed', async () => {
    await openForms(both)
    answers.first = () => json({ ...both, second_adult: { ...sam, name: 'Sam Newer' } })
    await submit('first')
    expect(title('second')).toBe('Sam Newer')
    expect(button('Save details for Sam Newer')).toBeDefined()
    expect(typed('second').Name).toBe('Sam Sample')
  })
})

describe('someone else was added first', () => {
  it('F12 N5: a 409 shows them, keeps what was typed, and canceling shows their details', async () => {
    await openAdding()
    answers.add = () => json({ detail: 'second_adult_exists' }, 409)
    answers.load = () => json(withJordan)
    const area = part('second').get('form [role="status"]').element
    expect(area.textContent.trim()).toBe('')
    const lines = []
    const observer = new MutationObserver(() => { lines.push(area.textContent.trim()) })
    observer.observe(area, { childList: true, subtree: true, characterData: true })

    for (let tries = 1; tries <= 2; tries += 1) {
      await submit('second')
      expect(messages()).toEqual({ ...only('second', CHANGES.add.failed), line: ALREADY })
      expect(typed('second')).toEqual(SAM_TYPED)
      expect(title('second')).toBe('Add another adult')
      expect(sent('add')).toHaveLength(tries)
      expect(sent('load')).toHaveLength(1 + tries)
    }
    // It's the same area each time, and it was emptied before the second try, so it's read out again.
    expect(part('second').get('form [role="status"]').element).toBe(area)
    expect(lines).toEqual([ALREADY, '', ALREADY])
    observer.disconnect()
    // The line comes after the alert.
    const [alert] = part('second').findAll('[role="alert"]')
    expect(alert.element.compareDocumentPosition(area)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)

    await press(CANCEL_ADD)
    expect(shown('second')).toEqual({ Heading: 'Jordan Sample', 'Birth date': 'April 20, 1990', Age: '37' })
    expect(messages()).toEqual(QUIET)
    await edit('second')
    expect(typed('second')).toEqual({ Name: 'Jordan Sample', Day: '20', Month: '04', Year: '1990' })
    await submit('second')
    expect(sent().at(-1)).toMatchObject({ kind: 'change', id: jordan.id })
  })

  it('F12: an unknown result can find them too', async () => {
    await openAdding()
    answers.add = () => json({}, 500)
    answers.load = () => json(withJordan)
    await submit('second')
    expect(messages()).toEqual({ ...only('second', `${CHANGES.add.unknown} ${NOT_THERE}`), line: ALREADY })
    expect(typed('second')).toEqual(SAM_TYPED)
    // Jordan isn't who was being added, so there's nothing to compare.
    expect(savedNow('second')).toBeUndefined()
    expect(button(CANCEL_ADD)).toBeDefined()
  })
})

describe.each(KINDS)('F15: the messages after "%s"', (kind) => {
  const { adult, button: label, done, doing, opened, refused, failed, unknown, found } = CHANGES[kind]
  const checked = `${unknown} ${found}`

  it.each([
    ['422 with a code', refusal('name_too_long'), [refused, 'Use 100 characters or fewer.'], 0],
    ['403', () => json({ detail: 'Alex' }, 403), [`${failed} Copy anything you want to keep, refresh the page and try again.`], 0],
    ['400', () => json({}, 400), [failed], 0],
    ['404', () => json({ detail: 'second_adult_not_found' }, 404), [failed], 1],
    ['409', () => json({ detail: 'second_adult_exists' }, 409), [failed], 1],
    ['413', () => new Response('<html>', { status: 413 }), [failed], 0],
    ['422 invalid_request', refusal('invalid_request'), [failed], 0],
    ['422 with an unknown code', refusal('toString'), [failed], 0],
    ['422 with a list', () => json({ detail: [{ input: 'Alex' }] }, 422), [failed], 0],
    ['500', () => new Response('Alex', { status: 500 }), [checked], 1],
    ['502', () => new Response('<html>', { status: 502 }), [checked], 1],
    ['504', () => new Response('<html>', { status: 504 }), [checked], 1],
    ['500 with a known code', () => json({ detail: 'name_too_long' }, 500), [checked], 1],
    ['an unreadable answer', () => new Response('<html>', { status: 200 }), [checked], 1],
    ['an answer without the second adult', () => json({ name: null, birth_date: null, age: null }), [checked], 1],
    ['no connection', () => { throw new TypeError('Failed to fetch') }, [checked], 1],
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
    expect(title('first')).toBe('Alex Example Owner')
    // Only a result that can't be known shows what's saved, for someone who's there.
    expect(Boolean(savedNow(adult))).toBe(shown[0] === checked && kind !== 'add')
    expect(wrapper.emitted('session-error')).toBeUndefined()
    // Trying again can work.
    answers[kind] = kind === 'add' ? (body) => json({ ...alex, second_adult: { ...sam, id: body.id } }) : () => json(both)
    await submit(adult)
    expect(messages()).toEqual(only(adult, done))
  })

  it('says when the profile could not be loaded either', async () => {
    await openFor(kind)
    const entered = typed(adult)
    answers[kind] = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit(adult)
    expect(messages()).toEqual(only(adult, unknown))
    expect(completeness()).toBeUndefined()
    expect(wrapper.text()).toContain(COULD_NOT_LOAD)
    expect(part(adult === 'first' ? 'second' : 'first').findAll('h3, button')).toEqual([])
    expect(typed(adult)).toEqual(entered)

    // The error stays until something in its own part is chosen.
    answers.load = () => json(opened)
    await press('Try again')
    expect(wrapper.text()).not.toContain(COULD_NOT_LOAD)
    expect(completeness()).toEqual(['This profile is complete.'])
    // "Saved now" is there again, so it says to compare. Someone being added has nothing there.
    expect(messages()).toEqual(only(adult, kind === 'add' ? unknown : checked))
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
    for (const name of buttons()) await press(name)
    await submit(adult)
    expect(fetch.mock.calls).toHaveLength(calls)
    expect(messages()).toEqual(QUIET)
    expect(hasForm(adult)).toBe(true)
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
    if (kind === 'add') await openAdding(alex, SAM_TYPED, true)
    else await openForms(both)
    const [change, loading] = [later(), later()]
    answers[kind] = () => change.promise
    answers.load = () => loading.promise
    const pressed = button(label).element
    pressed.focus()
    await submit(adult)

    for (const running of [change, loading]) {
      expect(status(adult)).toBe(doing)
      expect(buttons()).toContain(label)
      for (const item of wrapper.findAll('button')) {
        expect(item.attributes('aria-disabled')).toBe('true')
        expect(item.classes()).toContain('aria-disabled:opacity-50')
        expect(item.attributes()).not.toHaveProperty('disabled')
      }
      const calls = fetch.mock.calls.length
      for (const item of wrapper.findAll('button')) await item.trigger('click')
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
    expect(messages()).toEqual(only(adult, checked))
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
    expect(messages()).toEqual(only(adult, unknown))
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
  it('F15: finding them says to compare, and the button then saves', async () => {
    await openAdding()
    answers.add = (body) => {
      answers.load = () => json({ ...alex, second_adult: { ...body, name: 'Sam Newer', age: 34 } })
      return json({}, 500)
    }
    await submit('second')
    expect(messages()).toEqual(only('second', `${CHANGES.change.unknown} ${COMPARE}`))
    expect(savedNow('second')).toEqual({ Name: 'Sam Newer', 'Birth date': 'November 3, 1992' })
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(title('second')).toBe('Sam Newer')
    expect(button(CANCEL_ADD)).toBeUndefined()
    await submit('second')
    expect(sent().map(({ kind }) => kind)).toEqual(['add', 'change'])
    expect(sent('change')[0].id).toBe(sent('add')[0].body.id)
    expect(messages()).toEqual(only('second', CHANGES.change.done))
  })

  // The add got through after the page had checked, so only a later answer has them.
  const { failed, refused, unknown } = CHANGES.change
  const late = [
    ['an unknown result', [() => json({}, 500)], [`${unknown} ${COMPARE}`], true],
    ['then a definite failure', [() => json({}, 500), () => json({}, 400)], [failed], false],
    ['then a 403', [() => json({}, 500), () => json({}, 403)], [`${failed} Copy anything you want to keep, refresh the page and try again.`], false],
    ['then a refused detail', [() => json({}, 500), refusal('name_too_long')], [refused, 'Use 100 characters or fewer.'], false],
  ]
  const added = () => json({ ...alex, second_adult: { ...sam, id: sent('add')[0].body.id } })

  it.each(late)('F16: %s, when saving the owner finds them, says what is true of an edit', async (_, results, shown, compares) => {
    await openAdding(alex, SAM_TYPED, true)
    for (const answer of results) {
      answers.add = answer
      await submit('second')
    }
    if (compares) expect(messages().second).toEqual([`${CHANGES.add.unknown} ${NOT_THERE}`])
    answers.first = added
    await submit('first')
    expect(messages()).toEqual({ first: [CHANGES.first.done], second: shown, line: '' })
    expect(Boolean(savedNow('second'))).toBe(compares)
    expect(title('second')).toBe('Sam Sample')
    expect(typed('second')).toEqual(SAM_TYPED)
    expect(button('Save details for Sam Sample')).toBeDefined()
  })

  it.each(late)('F16: %s, when only a later Try again finds them, says the same', async (_, results, shown, compares) => {
    await openAdding(alex, SAM_TYPED, true)
    for (const answer of results) {
      answers.add = answer
      await submit('second')
    }
    answers.first = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit('first')
    answers.load = added
    await press('Try again')
    expect(messages().second).toEqual(shown)
    expect(Boolean(savedNow('second'))).toBe(compares)
  })

  it('F16: with the profile not loaded either, a Try again that finds them says to compare', async () => {
    await openAdding()
    answers.add = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit('second')
    expect(messages()).toEqual(only('second', CHANGES.add.unknown))
    answers.load = added
    await press('Try again')
    expect(messages()).toEqual(only('second', `${unknown} ${COMPARE}`))
    expect(savedNow('second')).toEqual({ Name: 'Sam Sample', 'Birth date': 'November 3, 1992' })
  })

  it('F16: adds no error when a form without one starts to change them', async () => {
    await openAdding(alex, SAM_TYPED, true)
    answers.add = () => json({}, 500)
    await submit('second')
    // Sending again clears the error, and typing meanwhile keeps the form open.
    const answer = later()
    answers.add = () => answer.promise
    await submit('second')
    await type('second', { Name: 'Jordan Sample' })
    answer.resolve(added())
    await flushPromises()
    answers.first = added
    await submit('first')
    expect(button('Save details for Sam Sample')).toBeDefined()
    expect(part('second').find('[role="alert"]').exists()).toBe(false)
    expect(savedNow('second')).toBeUndefined()
  })

  it('F15: canceling with nothing loaded offers no Add button until the profile loads', async () => {
    await openAdding()
    answers.add = () => json({}, 500)
    answers.load = () => json({}, 500)
    await submit('second')
    await press(CANCEL_ADD)
    expect(messages()).toEqual(QUIET)
    expect(buttons()).toEqual(['Try again'])
    answers.load = () => json(both)
    await press('Try again')
    expect(shown('second').Heading).toBe('Sam Sample')
    expect(messages()).toEqual(QUIET)
  })
})

describe('F15: old messages', () => {
  it('a new action clears every success, and only its own part\'s error', async () => {
    await openForms(both)
    await submit('first')
    expect(messages()).toEqual(only('first', CHANGES.first.done))
    answers.change = () => json({}, 403)
    await submit('second')
    const secondError = messages().second
    expect(messages()).toEqual({ ...QUIET, second: secondError })
    expect(secondError).toHaveLength(1)
    await edit('first')
    answers.first = refusal('name_too_long')
    await submit('first')
    expect(messages().second).toEqual(secondError)
    expect(messages().first).toHaveLength(2)
    answers.first = () => json({}, 400)
    await submit('first')
    expect(messages()).toEqual({ first: [CHANGES.first.failed], second: secondError, line: '' })
    await press('Cancel changes for Alex Example')
    expect(messages()).toEqual({ ...QUIET, second: secondError })
  })

  it('opening and canceling anything clears a success', async () => {
    await open(alex)
    for (const name of [OPEN_ADD, CANCEL_ADD, 'Edit details for Alex Example']) {
      if (!hasForm('first')) await edit('first')
      await submit('first')
      expect(status('first')).toBe(CHANGES.first.done)
      await press(name)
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
