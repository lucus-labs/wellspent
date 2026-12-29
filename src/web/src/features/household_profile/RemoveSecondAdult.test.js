import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  alex, answers, both, button, field, jordan, json, later, messages, nothing, open, part, press,
  refusal, sam, saved, savedCard, sent, startServer, status, stopServer, submit, type, typed, wrapper,
} from './screenTestTools.js'

// Tests of removing the second adult, and of finding that someone else removed them. Test
// names start with the criteria they cover.
const ASK = 'Remove second adult'
const YES = 'Yes, remove second adult'
const KEEP = 'Cancel, keep second adult'
const SAM_QUESTION = 'Remove the second adult, Sam Sample?'
const NO_NAME_QUESTION = 'Remove the second adult, who has no saved name?'
const WARNING = "Their name and birth date will be deleted, with anything you've typed for them. This can't be undone."
const REMOVING = 'Removing the second adult…'
const REMOVED = 'The second adult was removed.'
const REMOVED_THEN_ADDED = 'The second adult you chose was removed. Someone has since added a second adult.'
const HAS_GONE = "The second adult you had open has been removed. The details below won't be saved unless you add them."
const ALREADY = "There's already a second adult in What's saved. Copy anything you want to keep, then cancel to see and change their details."
const NOT_REMOVED = "The second adult wasn't removed this time."
const CANNOT_TELL = "Something went wrong, and we can't tell if the second adult was removed."
const CHECK_FIRST = `${CANNOT_TELL} Check What's saved before you try again.`
const NOT_SAVED = "The second adult's details weren't saved this time."
const FIRST_SAVED = "The first adult's details were saved."
const SECOND_SAVED = "The second adult's details were saved."
const STILL_WORKING = 'Wellspent is still working on something else. Try again in a moment.'
const COULD_NOT_LOAD = "We couldn't load the saved profile."
const QUIET = { first: [], second: [], line: '' }

const FOR_FIRST = { Name: 'Robin Example', Day: '31', Month: '02', Year: '19' }
const FOR_SECOND = { Name: 'Samantha Typed', Day: '30', Month: '02', Year: '1990' }
const JORDAN_TYPED = { Name: 'Jordan Sample', Day: '20', Month: '04', Year: '1990' }

const withJordan = { ...alex, second_adult: jordan }
const fails = () => json({}, 500)
const notFound = () => json({ detail: 'second_adult_not_found' }, 404)
const only = (adult, ...shown) => ({ ...QUIET, [adult]: shown })
const focused = () => document.activeElement
const heading = () => part('second').get('h3').element
const alertIn = (adult) => part(adult).get('[role="alert"]').element

// The question, found the way a screen reader names it.
function question() {
  return wrapper.findAll('[role="group"][aria-labelledby]').find((group) => (
    document.getElementById(group.attributes('aria-labelledby')).textContent.startsWith('Remove the second adult')
  ))
}

async function openTyped(profile = both) {
  await open(profile)
  await type('first', FOR_FIRST)
  await type('second', FOR_SECOND)
}

async function openAsking(profile = both) {
  await openTyped(profile)
  await press(ASK)
}

// Checks that the form for someone who has gone would now add them as someone new.
async function expectAddForm() {
  expect(question()).toBeUndefined()
  for (const label of [ASK, YES, KEEP, 'Save second adult']) expect(button(label)).toBeUndefined()
  expect(typed('second')).toEqual(FOR_SECOND)
  const calls = sent().length
  await submit('second')
  expect(sent()).toHaveLength(calls + 1)
  const { kind, body } = sent().at(-1)
  expect(kind).toBe('add')
  expect(body.id).not.toBe(sam.id)
  // The question doesn't come back once they're added.
  expect(question()).toBeUndefined()
}

beforeEach(startServer)
afterEach(() => {
  stopServer()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('F13: the question', () => {
  it.each([
    ['a saved name', both, SAM_QUESTION],
    ['no saved name', { ...alex, second_adult: { ...sam, name: null } }, NO_NAME_QUESTION],
  ])('F10 N5: with %s, says who will be removed and that it can\'t be undone', async (_, profile, asked) => {
    await openTyped(profile)
    expect(question()).toBeUndefined()
    await press(ASK)
    expect(button(ASK)).toBeUndefined()
    const group = question()
    expect(document.getElementById(group.attributes('aria-labelledby')).textContent).toBe(asked)
    expect(document.getElementById(group.attributes('aria-describedby')).textContent).toBe(WARNING)
    expect(group.text()).not.toContain('Samantha')
    expect(group.findAll('button').map((item) => item.text())).toEqual([YES, KEEP])
    const ids = wrapper.findAll('[id]').map((item) => item.attributes('id'))
    expect(new Set(ids).size).toBe(ids.length)
    // A long name fits a phone (N6).
    expect(wrapper.get(`#${group.attributes('aria-labelledby')}`).classes()).toEqual(expect.arrayContaining(['min-w-0', 'break-words']))
  })

  it('N4 F5: opening and canceling send nothing, keep what is typed, and move the focus', async () => {
    await openTyped()
    // Safari doesn't focus a button that's clicked, so this works with and without the focus.
    for (const focus of [true, false]) {
      if (focus) button(ASK).element.focus()
      else focused().blur()
      await press(ASK)
      expect(focused()).toBe(question().element)
      // Nothing in the group comes before "Yes", so it's the next Tab.
      expect(question().get('a, input, select, button, [tabindex="0"]').text()).toBe(YES)
      if (focus) button(KEEP).element.focus()
      await press(KEEP)
      expect(question()).toBeUndefined()
      expect(focused()).toBe(button(ASK).element)
    }
    expect(fetch.mock.calls).toHaveLength(1)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(messages()).toEqual(QUIET)
  })

  it('has the newest saved name, after either adult is saved', async () => {
    await openAsking()
    answers.first = () => json({ ...both, second_adult: { ...sam, name: 'Sam Newer' } })
    await submit('first')
    expect(question().text()).toContain('Remove the second adult, Sam Newer?')
    answers.change = () => json({ ...both, second_adult: { ...sam, name: null } })
    await submit('second')
    expect(question().text()).toContain(NO_NAME_QUESTION)
    expect(messages()).toEqual(only('second', SECOND_SAVED))
  })

  it('confirming while the first adult is being saved sends nothing, then or later', async () => {
    await openAsking()
    const answer = later()
    answers.first = () => answer.promise
    await submit('first')
    await press(YES)
    expect(messages()).toEqual({ first: ['Saving the first adult…'], second: [STILL_WORKING], line: '' })
    answer.resolve(json(both))
    await flushPromises()
    expect(sent().map(({ kind }) => kind)).toEqual(['first'])
    expect(messages()).toEqual(only('first', FIRST_SAVED))
    expect(question()).toBeDefined()
  })

  it('canceling while a removal is running does nothing, and its result still shows', async () => {
    await openAsking()
    const answer = later()
    answers.remove = () => answer.promise
    await press(YES)
    await press(KEEP)
    expect(question()).toBeDefined()
    expect(messages()).toEqual(only('second', REMOVING))
    answer.resolve(json(alex))
    await flushPromises()
    expect(messages()).toEqual(only('second', REMOVED))
    expect(sent()).toHaveLength(1)
  })
})

describe('a removal that works', () => {
  it('F14 F9 N4: says so, shows only the first adult, and focuses the heading', async () => {
    await openAsking()
    button(YES).element.focus()
    await press(YES)
    expect(sent()).toHaveLength(1)
    const { kind, id, body, headers } = sent()[0]
    expect([kind, id, body]).toEqual(['remove', sam.id, undefined])
    expect(headers['X-CSRF-Token']).toBe('csrf-token')
    expect(sent('load')).toHaveLength(1)
    expect(messages()).toEqual(only('second', REMOVED))
    expect(Object.keys(saved().adults)).toEqual(['First adult'])
    expect(saved().sentences).toEqual(['This profile is complete.'])
    expect(savedCard().text()).not.toMatch(/second/i)
    expect(focused()).toBe(heading())
    // The form has closed, and the first adult's text is still there.
    expect(part('second').find('form').exists()).toBe(false)
    expect(question()).toBeUndefined()
    expect(typed('first')).toEqual(FOR_FIRST)
    await press('Add a second adult')
    expect(typed('second')).toEqual({ Name: '', Day: '', Month: '', Year: '' })
    expect(messages()).toEqual(QUIET)
  })

  it('N4: focuses the heading even if the focus moved while it ran', async () => {
    await openAsking()
    const waiting = later()
    answers.remove = () => waiting.promise
    await press(YES)
    field('first', 'Name').element.focus()
    waiting.resolve(json(alex))
    await flushPromises()
    expect(focused()).toBe(heading())
  })

  it('F14 F5: opens the form of someone added since, and says so', async () => {
    await openAsking()
    answers.remove = () => json(withJordan)
    await press(YES)
    expect(messages()).toEqual(only('second', REMOVED_THEN_ADDED))
    expect(typed('second')).toEqual(JORDAN_TYPED)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(saved().adults['Second adult'].Name).toBe('Jordan Sample')
    expect(focused()).toBe(heading())
    expect(question()).toBeUndefined()
    await press(ASK)
    expect(question().text()).toContain('Remove the second adult, Jordan Sample?')
    await press(YES)
    expect(sent().at(-1)).toMatchObject({ kind: 'remove', id: jordan.id })
  })

  it.each([
    ['nothing', alex, []],
    ['a name', { ...alex, name: null }, ['The first adult is missing a name.']],
    ['a birth date', { ...alex, birth_date: null, age: null }, ['The first adult is missing a birth date.']],
    ['both', nothing, ['The first adult is missing a name and a birth date.']],
    ['a name for someone added since', { ...alex, second_adult: { ...jordan, name: null } }, ['The second adult is missing a name.']],
  ])('F8 F9: then says what is missing, with %s missing', async (_, answer, missing) => {
    await openAsking({ ...alex, second_adult: { ...sam, birth_date: null, age: null } })
    expect(saved().sentences).toEqual(['This profile is incomplete.', 'The second adult is missing a birth date.'])
    answers.remove = () => json(answer)
    await press(YES)
    expect(saved().sentences).toEqual(
      missing.length ? ['This profile is incomplete.', ...missing] : ['This profile is complete.'],
    )
  })

  it('F8: What\'s saved shows a newer change to the first adult', async () => {
    await openAsking()
    answers.remove = () => json({ ...alex, name: 'Alex Newer' })
    await press(YES)
    expect(saved().adults).toEqual({ 'First adult': { Name: 'Alex Newer', 'Birth date': 'June 4, 1985', Age: '42' } })
    expect(typed('first')).toEqual(FOR_FIRST)
  })

  it.each([
    ['no names', { ...nothing, second_adult: { ...sam, name: null } }, NO_NAME_QUESTION],
    ['the same name', { ...both, second_adult: { ...sam, name: alex.name } }, 'Remove the second adult, Alex Example?'],
  ])('F10: the button, question and messages say which adult, with %s', async (_, profile, asked) => {
    await open(profile)
    expect(wrapper.findAll('button').map((item) => item.text())).toEqual(['Save first adult', 'Save second adult', ASK])
    await press(ASK)
    expect(question().text()).toContain(asked)
    answers.remove = fails
    await press(YES)
    expect(messages()).toEqual(only('second', CHECK_FIRST))
    answers.remove = () => json({ ...profile, second_adult: null })
    await press(YES)
    expect(messages()).toEqual(only('second', REMOVED))
  })
})

describe('F15: a removal that fails', () => {
  it.each([
    ['403', () => json({ detail: 'Sam' }, 403), `${NOT_REMOVED} Copy anything you want to keep, refresh the page and try again.`, 0],
    ['400', () => json({}, 400), NOT_REMOVED, 0],
    ['404', notFound, NOT_REMOVED, 1],
    ['405', () => json({ detail: 'Method Not Allowed' }, 405), NOT_REMOVED, 0],
    ['409', () => json({}, 409), NOT_REMOVED, 1],
    ['422', refusal('invalid_request'), NOT_REMOVED, 0],
    ['422 with a detail\'s code', refusal('name_too_long'), NOT_REMOVED, 0],
    ['500', () => new Response('Sam', { status: 500 }), CHECK_FIRST, 1],
    ['504', () => new Response('<html>', { status: 504 }), CHECK_FIRST, 1],
    ['an unreadable answer', () => new Response('<html>', { status: 200 }), CHECK_FIRST, 1],
    ['an empty answer', () => new Response(null, { status: 204 }), CHECK_FIRST, 1],
    ['an answer without the second adult', () => json({ name: null, birth_date: null, age: null }), CHECK_FIRST, 1],
    ['an answer that still has them', () => json(both), CHECK_FIRST, 1],
    ['no connection', () => { throw new TypeError('Failed to fetch') }, CHECK_FIRST, 1],
  ])('F5 N4: %s', async (_, answer, shown, loads) => {
    await openAsking()
    answers.remove = answer
    const yes = button(YES).element
    yes.focus()
    await press(YES)
    expect(messages()).toEqual(only('second', shown))
    // The message is inside the question, which stays open.
    expect(question().get('[role="alert"]').text()).toBe(shown)
    expect(question().text()).toContain(SAM_QUESTION)
    expect(focused()).toBe(yes)
    expect(yes.isConnected).toBe(true)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(saved().adults['Second adult'].Name).toBe('Sam Sample')
    expect(sent('load')).toHaveLength(1 + loads)
    expect(wrapper.emitted('session-error')).toBeUndefined()

    // Trying again can work, with the same id.
    answers.remove = () => json(alex)
    await press(YES)
    expect(sent().map(({ kind, id }) => [kind, id])).toEqual([['remove', sam.id], ['remove', sam.id]])
    expect(messages()).toEqual(only('second', REMOVED))
  })

  it.each([
    ['500', fails], ['no connection', () => { throw new TypeError('Failed to fetch') }],
    ['an answer that still has them', () => json(both)], ['404', notFound], ['409', () => json({}, 409)],
  ])('F14: %s counts as removed if the profile it loads shows that', async (_, answer) => {
    for (const [loaded, shown] of [[alex, REMOVED], [withJordan, REMOVED_THEN_ADDED]]) {
      await openAsking()
      answers.remove = answer
      answers.load = () => json(loaded)
      await press(YES)
      expect(messages()).toEqual(only('second', shown))
      expect(focused()).toBe(heading())
      expect(typed('first')).toEqual(FOR_FIRST)
      expect(wrapper.html()).not.toContain('Sam Sample')
      if (loaded === withJordan) expect(typed('second')).toEqual(JORDAN_TYPED)
      else expect(button('Add a second adult')).toBeDefined()
      wrapper.unmount()
    }
    await open()
  })

  it.each([[fails, CANNOT_TELL], [notFound, NOT_REMOVED]])(
    'says when the profile could not be loaded either', async (answer, shown) => {
      await openAsking()
      answers.remove = answer
      answers.load = fails
      await press(YES)
      expect(messages()).toEqual(only('second', shown))
      expect(wrapper.text()).toContain(COULD_NOT_LOAD)
      expect(savedCard()).toBeUndefined()
      expect(button('Add a second adult')).toBeUndefined()
      expect(question().text()).toContain(SAM_QUESTION)
      expect(typed('second')).toEqual(FOR_SECOND)

      // They're still there, so nothing else changes.
      answers.load = () => json(both)
      await press('Try again')
      expect(messages()).toEqual(only('second', shown))
      expect(question()).toBeDefined()
      expect(typed('second')).toEqual(FOR_SECOND)
    },
  )

  it.each([['nobody', alex, ''], ['Jordan', withJordan, ALREADY]])(
    'F16: if only a later Try again shows they have gone, with %s there, it does not say they were removed by you', async (_, loaded, line) => {
      await openAsking()
      answers.remove = fails
      answers.load = fails
      await press(YES)
      answers.load = () => json(loaded)
      await press('Try again')
      expect(messages()).toEqual({ ...only('second', HAS_GONE), line })
      expect(focused()).toBe(wrapper.get('h2').element)
      expect(typed('first')).toEqual(FOR_FIRST)
      await expectAddForm()
    },
  )

  it('a new action clears a removal\'s messages, and it clears the others', async () => {
    await openAsking()
    answers.remove = () => json({}, 400)
    await press(YES)
    const alert = alertIn('second')
    await press(YES)
    // It's a new alert, so it's read out again.
    expect(alertIn('second').textContent.trim()).toBe(NOT_REMOVED)
    expect(alertIn('second')).not.toBe(alert)
    // Something in the other part leaves it.
    await submit('first')
    expect(messages()).toEqual({ first: [FIRST_SAVED], second: [NOT_REMOVED], line: '' })
    // Its own part clears it, and every success.
    await press(KEEP)
    expect(messages()).toEqual(QUIET)
    answers.first = () => json({}, 400)
    await submit('first')
    answers.change = () => json({}, 400)
    await submit('second')
    const firstError = messages().first
    expect(messages()).toEqual({ first: firstError, second: [NOT_SAVED], line: '' })
    await press(ASK)
    expect(messages()).toEqual({ first: firstError, second: [], line: '' })
    await press(YES)
    await submit('second')
    expect(messages()).toEqual({ first: firstError, second: [NOT_SAVED], line: '' })
    answers.remove = () => json(alex)
    await press(YES)
    expect(messages()).toEqual({ first: firstError, second: [REMOVED], line: '' })
  })

  it('a 401 goes to the app, and nothing more is sent', async () => {
    for (const early of [true, false]) {
      await openAsking()
      answers.remove = early ? () => json({}, 401) : fails
      answers.load = () => json({}, 401)
      await press(YES)
      expect(wrapper.emitted('session-error')).toHaveLength(1)
      expect(messages()).toEqual(QUIET)
      const calls = fetch.mock.calls.length
      for (const label of [YES, KEEP, 'Save first adult']) await press(label)
      await submit('second')
      expect(fetch.mock.calls).toHaveLength(calls)
      expect(question()).toBeDefined()
      expect(messages()).toEqual(QUIET)
      wrapper.unmount()
    }
    await open()
  })

  it.each([['works', () => json(alex)], ['fails', fails], ['says the session expired', () => json({}, 401)]])(
    'an answer that %s after the page closes shows and sends nothing', async (_, answer) => {
      await openAsking()
      const waiting = later()
      answers.remove = () => waiting.promise
      await press(YES)
      const calls = fetch.mock.calls.length
      wrapper.unmount()
      waiting.resolve(answer())
      await flushPromises()
      expect(fetch.mock.calls).toHaveLength(calls)
      expect(wrapper.emitted('session-error')).toBeUndefined()
    },
  )

  it('F13: sends nothing if the page closes as they confirm', async () => {
    await openAsking()
    button(YES).trigger('click')
    wrapper.unmount()
    await flushPromises()
    expect(sent()).toEqual([])
  })

  it('N5: nothing else can start while it runs', async () => {
    await openAsking()
    const [removal, loading] = [later(), later()]
    answers.remove = () => removal.promise
    answers.load = () => loading.promise
    const yes = button(YES).element
    yes.focus()
    await press(YES)
    for (const running of [removal, loading]) {
      expect(status('second')).toBe(REMOVING)
      const buttons = wrapper.findAll('button')
      expect(buttons.map((item) => item.text())).toEqual(['Save first adult', 'Save second adult', YES, KEEP])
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
      expect(messages()).toEqual({ first: [STILL_WORKING], second: [REMOVING], line: '' })
      expect(focused()).toBe(yes)
      running.resolve(json(both, running === removal ? 500 : 200))
      await flushPromises()
    }
    expect(messages()).toEqual(only('second', CHECK_FIRST))
    for (const item of wrapper.findAll('button')) expect(item.attributes()).not.toHaveProperty('aria-disabled')
  })

  it('the Remove button does nothing while something else runs', async () => {
    await openTyped()
    for (const [kind, adult, shown] of [['first', 'first', STILL_WORKING], ['change', 'second', 'Saving the second adult…']]) {
      const answer = later()
      answers[kind] = () => answer.promise
      await submit(adult)
      expect(button(ASK).attributes('aria-disabled')).toBe('true')
      expect(button(ASK).classes()).toContain('aria-disabled:opacity-50')
      expect(button(ASK).attributes()).not.toHaveProperty('disabled')
      await press(ASK)
      expect(question()).toBeUndefined()
      expect(status('second')).toBe(shown)
      answer.resolve(json(both))
      await flushPromises()
      expect(question()).toBeUndefined()
    }
  })

  it('stops waiting after 20 seconds for each answer, and ignores late ones', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await openAsking()
    const [removal, loading] = [later(), later()]
    answers.remove = () => removal.promise
    answers.load = () => loading.promise
    await press(YES)
    await vi.advanceTimersByTimeAsync(19_999)
    expect(sent('load')).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(sent('load')).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(19_999)
    expect(button(YES).attributes('aria-disabled')).toBe('true')
    await vi.advanceTimersByTimeAsync(1)
    for (const item of wrapper.findAll('button')) expect(item.attributes()).not.toHaveProperty('aria-disabled')
    expect(messages()).toEqual(only('second', CANNOT_TELL))
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(typed('second')).toEqual(FOR_SECOND)

    const before = wrapper.html()
    const calls = fetch.mock.calls.length
    removal.resolve(json(alex))
    loading.resolve(json(alex))
    await flushPromises()
    expect(wrapper.html()).toBe(before)
    expect(fetch.mock.calls).toHaveLength(calls)
    expect(vi.getTimerCount()).toBe(0)
    await press(KEEP)
    expect(button(ASK)).toBeDefined()
  })
})

describe('F16: saving the second adult finds that someone removed them', () => {
  it.each([
    ['a 404 with the code', notFound, () => json(alex), ''],
    ['a 404 with the code, and Jordan there', notFound, () => json(withJordan), ALREADY],
    ['a 404 with the code, and nothing loaded', notFound, fails, ''],
    ['a 404 without the code', () => json({ detail: 'Not Found' }, 404), () => json(alex), ''],
    ['an unknown result', fails, () => json(alex), ''],
    ['an unknown result, and Jordan there', fails, () => json(withJordan), ALREADY],
    ['an answer without them', () => json(alex), undefined, ''],
    ['an answer with Jordan', () => json(withJordan), undefined, ALREADY],
  ])('F5 F15 N4: with %s', async (_, answer, load, line) => {
    await openAsking()
    answers.change = answer
    if (load) answers.load = load
    button('Save second adult').element.focus()
    await submit('second')
    expect(messages()).toEqual({ ...only('second', HAS_GONE), line })
    expect(sent('load')).toHaveLength(load ? 2 : 1)
    expect(typed('first')).toEqual(FOR_FIRST)
    // The focus is on the message, so holding Enter can't add them again.
    expect(focused()).toBe(alertIn('second'))
    expect(alertIn('second').textContent.trim()).toBe(HAS_GONE)
    await expectAddForm()
  })

  it.each([
    ['a 404 without the code, and nothing loaded', () => json({ detail: 'Not Found' }, 404), fails],
    ['an unreadable 404, and nothing loaded', () => new Response('<html>', { status: 404 }), fails],
    ['a 404 without the code, and Sam still there', () => json({}, 404), () => json(both)],
    ['a 404 with the code, and Sam still there', notFound, () => json(both)],
    ['the code without a 404, and nothing loaded', () => json({ detail: 'second_adult_not_found' }, 409), fails],
  ])('%s keeps their form, and only says the details were not saved', async (_, answer, load) => {
    await openTyped()
    answers.change = answer
    answers.load = load
    const save = button('Save second adult').element
    save.focus()
    await submit('second')
    expect(messages()).toEqual(only('second', NOT_SAVED))
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(focused()).toBe(save)
    await press('Save second adult')
    await submit('second')
    expect(sent().at(-1)).toMatchObject({ kind: 'change', id: sam.id })
  })

  it('a 404 with the code for the first adult says nothing about the second', async () => {
    await openTyped()
    await type('first', { Day: '4', Month: '06', Year: '1985' })
    answers.first = notFound
    answers.load = fails
    await submit('first')
    expect(messages()).toEqual(only('first', "The first adult's details weren't saved this time."))
    expect(button('Save second adult')).toBeDefined()
  })

  it.each([['nobody', null, ''], ['Jordan', jordan, ALREADY]])(
    'F15: an add whose answer no longer has them, with %s there, says they were removed', async (_, second, line) => {
      await open(alex)
      await press('Add a second adult')
      await type('second', FOR_SECOND)
      answers.add = () => json({ ...alex, second_adult: second })
      await submit('second')
      expect(messages()).toEqual({ ...only('second', HAS_GONE), line })
      expect(sent('load')).toHaveLength(1)
      expect(focused()).toBe(alertIn('second'))
      const [{ body: { id } }] = sent('add')
      await expectAddForm()
      expect(sent('add')[1].body.id).not.toBe(id)
    },
  )

  it('F15: after a 409 for an add, nobody there means it does not say there is already one', async () => {
    await open(alex)
    await press('Add a second adult')
    await type('second', FOR_SECOND)
    answers.add = () => json({ detail: 'second_adult_exists' }, 409)
    await submit('second')
    expect(messages()).toEqual(only('second', NOT_SAVED))
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(button('Add second adult')).toBeDefined()
  })

  it('canceling the add form shows whoever is there now, even the same adult added back', async () => {
    for (const [there, shown] of [[jordan, 'Jordan Sample'], [sam, 'Sam Sample']]) {
      await openTyped()
      answers.change = notFound
      answers.load = () => json(alex)
      await submit('second')
      answers.first = () => json({ ...alex, second_adult: there })
      await submit('first')
      expect(messages()).toEqual({ first: [FIRST_SAVED], second: [HAS_GONE], line: ALREADY })
      expect(typed('second')).toEqual(FOR_SECOND)
      await press('Cancel adding second adult')
      expect(typed('second').Name).toBe(shown)
      expect(messages()).toEqual(QUIET)
      wrapper.unmount()
    }
    await open()
  })

  it('N4: does not lose the focus when the message that has it is cleared', async () => {
    await openTyped()
    answers.change = notFound
    answers.load = () => json(alex)
    await submit('second')
    expect(focused()).toBe(alertIn('second'))
    await submit('second')
    expect(status('second')).toBe('The second adult was added.')
    expect(focused()).toBe(heading())
  })
})

describe('F16: saving the first adult finds that someone removed the second', () => {
  const finds = [
    ['nobody there', () => json(alex), undefined, FIRST_SAVED, ''],
    ['Jordan there', () => json(withJordan), undefined, FIRST_SAVED, ALREADY],
    ['nobody there after an unknown result', fails, () => json(alex),
      "Something went wrong, and we can't tell if the first adult's details were saved. Check What's saved before you try again.", ''],
  ]

  async function saveFirst(answer, load, during) {
    // A complete date, so the first adult can be sent.
    await type('first', { Day: '4', Month: '06', Year: '1985' })
    const waiting = later()
    answers.first = () => waiting.promise
    if (load) answers.load = load
    await submit('first')
    const element = during()
    element.focus()
    expect(focused()).toBe(element)
    waiting.resolve(answer())
    await flushPromises()
    return element
  }

  it.each(finds)('F5: with %s, keeps all the text and says so', async (_, answer, load, shown, line) => {
    await openAsking()
    const element = await saveFirst(answer, load, () => button('Save first adult').element)
    expect(messages()).toEqual({ first: [shown], second: [HAS_GONE], line })
    expect(typed('first')).toEqual({ ...FOR_FIRST, Day: '4', Month: '06', Year: '1985' })
    expect(focused()).toBe(element)
    await expectAddForm()
  })

  it.each(finds)('N4: with %s, the focus stays unless its place has gone', async (_, answer, load) => {
    const places = [
      ['a field', false, () => field('second', 'Year').element, true],
      ['the save button', false, () => button('Save second adult').element, true],
      ['the Remove button', false, () => button(ASK).element, false],
      ['the question', true, () => question().element, false],
      ['Yes', true, () => button(YES).element, false],
      ['Cancel', true, () => button(KEEP).element, false],
    ]
    for (const [name, asking, place, stays] of places) {
      if (asking) await openAsking()
      else await openTyped()
      const element = await saveFirst(answer, load, place)
      expect(focused(), name).toBe(stays ? element : alertIn('second'))
      expect(element.isConnected, name).toBe(stays)
      wrapper.unmount()
    }
    await open()
  })
})

it('N4: brings each message on screen, unless the focus moves to the other part', async () => {
  const scrolled = []
  vi.spyOn(Element.prototype, 'scrollIntoView').mockImplementation(function (options) {
    expect(options).toEqual({ block: 'nearest' })
    scrolled.push(this.textContent.trim())
  })
  await openAsking()
  answers.remove = fails
  await press(YES)
  expect(scrolled.splice(0)).toEqual([CHECK_FIRST])
  answers.remove = () => json(both)
  answers.load = () => json(alex)
  await press(YES)
  expect(scrolled.splice(0)).toEqual([REMOVED])
  wrapper.unmount()

  await openTyped()
  answers.change = () => json(alex)
  await submit('second')
  expect(scrolled.splice(0)).toEqual([HAS_GONE])
  wrapper.unmount()

  for (const [focusOnQuestion, last] of [[false, FIRST_SAVED], [true, HAS_GONE]]) {
    await openAsking()
    answers.first = () => json(alex)
    button(focusOnQuestion ? YES : 'Save first adult').element.focus()
    await submit('first')
    expect(scrolled.splice(0).at(-1)).toBe(last)
    wrapper.unmount()
  }
  await open()
})

it('N3: removing keeps the details out of the address, storage and cookies', async () => {
  const kept = () => [
    window.location.href, window.history.length, document.cookie, JSON.stringify(localStorage), JSON.stringify(sessionStorage),
  ]
  const before = kept()
  await openAsking()
  answers.remove = fails
  await press(YES)
  answers.remove = () => json(alex)
  await press(YES)
  expect(messages()).toEqual(only('second', REMOVED))
  expect(kept()).toEqual(before)
  expect(sent('remove')).toHaveLength(2)
  for (const [url] of fetch.mock.calls) {
    expect(new URL(url).search).toBe('')
    expect(String(url)).not.toMatch(/sam|1992|1990/i)
  }
})
