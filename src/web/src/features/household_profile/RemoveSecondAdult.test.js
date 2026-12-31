import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  alex, answers, both, button, buttons, completeness, edit, editButton, field, hasForm, jordan, json, later,
  messages, nothing, open, openForms, part, press, refusal, sam, sent, shown, startServer, status, stopServer, submit,
  title, type, typed, wrapper,
} from './screenTestTools.js'

// Tests of removing the second adult, and of finding that someone else removed them. Test
// names start with the criteria they cover.
const ASK = 'Remove the other adult, Sam Sample'
const YES = 'Yes, remove the other adult, Sam Sample'
const KEEP = 'Cancel, keep the other adult, Sam Sample'
const OPEN_ADD = 'Add another adult'
const CANCEL_ADD = 'Cancel adding another adult'
const SAVE_ALEX = 'Save details for Alex Example'
const SAVE_SAM = 'Save details for Sam Sample'
const SAM_QUESTION = 'Remove the other adult, Sam Sample?'
const NO_NAME_QUESTION = 'Remove the other adult, who has no saved name?'
const WARNING = "Their name and birth date will be deleted. This can't be undone."
const REMOVING = 'Removing the other adult, Sam Sample…'
const REMOVED = 'The other adult, Sam Sample, was removed.'
const ADDED_SINCE = 'Someone has since added another adult.'
const REMOVED_THEN_ADDED = `${REMOVED} ${ADDED_SINCE}`
const SOMEONE_REMOVED = 'The other adult, Sam Sample, has been removed from this profile.'
const HAS_GONE = "The other adult you were changing has been removed. The details below won't be saved unless you add them."
const ADDED_HAS_GONE = "The other adult you were adding has been removed. The details below won't be saved unless you add them."
const ALREADY = "There's already another adult in this profile. Copy anything you want to keep, then cancel to see their details."
const NOT_REMOVED = "The other adult wasn't removed this time."
const CANNOT_TELL = "Something went wrong, and we can't tell if the other adult was removed."
const STILL_THERE = `${CANNOT_TELL} They were still in the profile when we checked.`
const NOT_SAVED = "The other adult's details weren't saved this time."
const FIRST_SAVED = 'The details for Alex Example were saved.'
const STILL_WORKING = 'Wellspent is still working on something else. Try again in a moment.'
const COULD_NOT_LOAD = "We couldn't load the saved profile."
const QUIET = { first: [], second: [], line: '' }
const SAM_SHOWN = { Heading: 'Sam Sample', 'Birth date': 'November 3, 1992', Age: '34' }
const JORDAN_SHOWN = { Heading: 'Jordan Sample', 'Birth date': 'April 20, 1990', Age: '37' }

const FOR_FIRST = { Name: 'Robin Example', Day: '31', Month: '02', Year: '19' }
const FOR_SECOND = { Name: 'Samantha Typed', Day: '30', Month: '02', Year: '1990' }

const withJordan = { ...alex, second_adult: jordan }
const fails = () => json({}, 500)
const notFound = () => json({ detail: 'second_adult_not_found' }, 404)
const only = (adult, ...items) => ({ ...QUIET, [adult]: items })
const focused = () => document.activeElement
const alertIn = (adult) => part(adult).get('[role="alert"]').element

// The question, found the way a screen reader names it.
function question() {
  return part('second').findAll('[role="group"][aria-labelledby]').find((group) => (
    document.getElementById(group.attributes('aria-labelledby')).textContent.startsWith('Remove ')
  ))
}

// Opens the page with both forms open and something typed in each.
async function openTyped(profile = both) {
  await openForms(profile)
  await type('first', FOR_FIRST)
  await type('second', FOR_SECOND)
}

// Opens the page with something typed for the first adult, and the question about the second.
async function openAsking(profile = both) {
  await openForms(profile, ['first'])
  await type('first', FOR_FIRST)
  await part('second').findAll('button').find((item) => item.text() === 'Remove').trigger('click')
  await flushPromises()
}

// Checks that the form for someone who has gone would now add them as someone new.
async function expectAddForm() {
  expect(title('second')).toBe('Add another adult')
  expect(question()).toBeUndefined()
  for (const label of [ASK, YES, KEEP, SAVE_SAM]) expect(button(label)).toBeUndefined()
  expect(typed('second')).toEqual(FOR_SECOND)
  const calls = sent().length
  await submit('second')
  expect(sent()).toHaveLength(calls + 1)
  const { kind, body } = sent().at(-1)
  expect(kind).toBe('add')
  expect(body.id).not.toBe(sam.id)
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
    ['the same name', { ...both, second_adult: { ...sam, name: alex.name } }, 'Remove the other adult, Alex Example?'],
  ])('F10 N5: with %s, says who will be removed and that it can\'t be undone', async (_, profile, asked) => {
    await openAsking(profile)
    const group = question()
    expect(document.getElementById(group.attributes('aria-labelledby')).textContent).toBe(asked)
    expect(document.getElementById(group.attributes('aria-describedby')).textContent).toBe(WARNING)
    expect(group.findAll('button').map((item) => item.text())).toEqual(['Yes, remove', 'Cancel'])
    // Their details stay, but nothing else can be chosen for them.
    expect(shown('second')).toMatchObject({ 'Birth date': 'November 3, 1992' })
    expect(part('second').findAll('button').map((item) => item.text())).toEqual(['Yes, remove', 'Cancel'])
    const ids = wrapper.findAll('[id]').map((item) => item.attributes('id'))
    expect(new Set(ids).size).toBe(ids.length)
    // A long name fits a phone (N6).
    expect(wrapper.get(`#${group.attributes('aria-labelledby')}`).classes()).toEqual(expect.arrayContaining(['min-w-0', 'break-words']))
  })

  it('F13: the owner can\'t be removed, and neither can anyone being changed', async () => {
    await open(both)
    const removes = () => wrapper.findAll('button').filter((item) => item.text() === 'Remove')
    expect(removes()).toHaveLength(1)
    expect(part('first').findAll('button').map((item) => item.text())).toEqual([])
    expect(wrapper.get('[data-profile-actions]').findAll('[data-adult-action]').map((item) => item.attributes('data-adult-action')))
      .toEqual(['edit-first', 'edit-second'])
    await edit('second')
    expect(removes()).toEqual([])
    wrapper.unmount()
    await open(alex)
    expect(removes()).toEqual([])
  })

  it('N4 F5: opening and canceling send nothing, keep what is typed, and move the focus', async () => {
    await openForms(both, ['first'])
    await type('first', FOR_FIRST)
    // Safari doesn't focus a button that's clicked, so this works with and without the focus.
    for (const focus of [true, false]) {
      if (focus) button(ASK).element.focus()
      else focused().blur()
      await press(ASK)
      expect(focused()).toBe(question().element)
      // Nothing in the group comes before "Yes", so it's the next Tab.
      expect(question().get('a, input, select, button, [tabindex="0"]').text()).toBe('Yes, remove')
      if (focus) button(KEEP).element.focus()
      else focused().blur()
      await press(KEEP)
      expect(question()).toBeUndefined()
      expect(focused()).toBe(button(ASK).element)
    }
    expect(fetch.mock.calls).toHaveLength(1)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(messages()).toEqual(QUIET)
  })

  it('has the newest saved name, after the first adult is saved', async () => {
    await openAsking()
    for (const [name, asked] of [['Sam Newer', 'Remove the other adult, Sam Newer?'], [null, NO_NAME_QUESTION]]) {
      answers.first = () => json({ ...both, second_adult: { ...sam, name } })
      if (!hasForm('first')) await edit('first')
      await submit('first')
      expect(question().text()).toContain(asked)
    }
  })

  it('confirming while the first adult is being saved sends nothing, then or later', async () => {
    await openAsking()
    await type('first', { Day: '4', Month: '06', Year: '1985' })
    const answer = later()
    answers.first = () => answer.promise
    await submit('first')
    await press(YES)
    expect(messages()).toEqual({ first: ['Saving details for Alex Example…'], second: [STILL_WORKING], line: '' })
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
  it('F14 F9 N4: says so, shows only the first adult, and focuses the Add button', async () => {
    await openAsking()
    button(YES).element.focus()
    await press(YES)
    expect(sent()).toHaveLength(1)
    const { kind, id, body, headers } = sent()[0]
    expect([kind, id, body]).toEqual(['remove', sam.id, undefined])
    expect(headers['X-CSRF-Token']).toBe('csrf-token')
    expect(sent('load')).toHaveLength(1)
    expect(messages()).toEqual(only('second', REMOVED))
    expect(wrapper.findAll('h3')).toHaveLength(1)
    expect(completeness()).toEqual(['This profile is complete.'])
    expect(focused()).toBe(button(OPEN_ADD).element)
    // The first adult's text is still there.
    expect(question()).toBeUndefined()
    expect(typed('first')).toEqual(FOR_FIRST)
    await press(OPEN_ADD)
    expect(typed('second')).toEqual({ Name: '', Day: '', Month: '', Year: '' })
    expect(messages()).toEqual(QUIET)
  })

  it.each([['nobody', alex], ['Jordan', withJordan]])(
    'N4: with %s there then, moves the focus only if it was in that part or lost', async (_, answer) => {
      const places = [
        ['Cancel', () => button(KEEP).element, true],
        ['the question', () => question().element, true],
        ['nothing', () => document.body, true],
        ['a field of the first adult', () => field('first', 'Name').element, false],
      ]
      for (const [name, place, moves] of places) {
        await openAsking()
        const waiting = later()
        answers.remove = () => waiting.promise
        await press(YES)
        if (place() === document.body) focused().blur()
        else place().focus()
        const element = focused()
        waiting.resolve(json(answer))
        await flushPromises()
        const next = answer === alex ? button(OPEN_ADD) : editButton('second')
        expect(focused(), name).toBe(moves ? next.element : element)
        wrapper.unmount()
      }
      await open()
    },
  )

  it('F14 F5: shows someone added since, and says so', async () => {
    await openAsking()
    answers.remove = () => json(withJordan)
    await press(YES)
    expect(messages()).toEqual(only('second', REMOVED_THEN_ADDED))
    expect(shown('second')).toEqual(JORDAN_SHOWN)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(question()).toBeUndefined()
    await press('Remove the other adult, Jordan Sample')
    expect(question().text()).toContain('Remove the other adult, Jordan Sample?')
    await press('Yes, remove the other adult, Jordan Sample')
    expect(sent().at(-1)).toMatchObject({ kind: 'remove', id: jordan.id })
  })

  it.each([
    ['nothing', alex, []],
    ['a name', { ...alex, name: null }, ['The owner is missing a name.']],
    ['a birth date', { ...alex, birth_date: null, age: null }, ['Alex Example is missing a birth date.']],
    ['both', nothing, ['The owner is missing a name and a birth date.']],
    ['a name for someone added since', { ...alex, second_adult: { ...jordan, name: null } }, ['The other adult is missing a name.']],
  ])('F8 F9: then says what is missing, with %s missing', async (_, answer, missing) => {
    await openAsking({ ...alex, second_adult: { ...sam, birth_date: null, age: null } })
    expect(completeness()).toEqual(['This profile is incomplete.', 'Sam Sample is missing a birth date.'])
    answers.remove = () => json(answer)
    await press(YES)
    expect(completeness()).toEqual(
      missing.length ? ['This profile is incomplete.', ...missing] : ['This profile is complete.'],
    )
  })

  it('F8: shows a newer change to the first adult', async () => {
    await open(both)
    await press(ASK)
    answers.remove = () => json({ ...alex, name: 'Alex Newer' })
    await press(YES)
    expect(shown('first')).toEqual({ Heading: 'Alex Newer Owner', 'Birth date': 'June 4, 1985', Age: '42' })
  })

  it.each([
    ['no names', { ...nothing, second_adult: { ...sam, name: null } }, 'the other adult', 'The other adult'],
    ['the same name', { ...both, second_adult: { ...sam, name: alex.name } }, 'the other adult, Alex Example', 'The other adult, Alex Example,'],
  ])('F10: the messages say which adult, with %s', async (_, profile, label, subject) => {
    await open(profile)
    await press(`Remove ${label}`)
    answers.remove = fails
    await press(`Yes, remove ${label}`)
    expect(messages()).toEqual(only('second', STILL_THERE))
    const waiting = later()
    answers.remove = () => waiting.promise
    await press(`Yes, remove ${label}`)
    expect(messages()).toEqual(only('second', `Removing ${label}…`))
    waiting.resolve(json({ ...profile, second_adult: null }))
    await flushPromises()
    expect(messages()).toEqual(only('second', `${subject} was removed.`))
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
    ['500', () => new Response('Sam', { status: 500 }), STILL_THERE, 1],
    ['504', () => new Response('<html>', { status: 504 }), STILL_THERE, 1],
    ['an unreadable answer', () => new Response('<html>', { status: 200 }), STILL_THERE, 1],
    ['an empty answer', () => new Response(null, { status: 204 }), STILL_THERE, 1],
    ['an answer without the second adult', () => json({ name: null, birth_date: null, age: null }), STILL_THERE, 1],
    ['an answer that still has them', () => json(both), STILL_THERE, 1],
    ['no connection', () => { throw new TypeError('Failed to fetch') }, STILL_THERE, 1],
  ])('F5 N4: %s', async (_, answer, message, loads) => {
    await openAsking()
    answers.remove = answer
    const yes = button(YES).element
    yes.focus()
    await press(YES)
    expect(messages()).toEqual(only('second', message))
    // The message is inside the question, which stays open.
    expect(question().get('[role="alert"]').text()).toBe(message)
    expect(question().text()).toContain(SAM_QUESTION)
    expect(focused()).toBe(yes)
    expect(yes.isConnected).toBe(true)
    expect(typed('first')).toEqual(FOR_FIRST)
    expect(shown('second')).toEqual(SAM_SHOWN)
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
    for (const [loaded, message] of [[alex, REMOVED], [withJordan, REMOVED_THEN_ADDED]]) {
      await openAsking()
      answers.remove = answer
      answers.load = () => json(loaded)
      await press(YES)
      expect(messages()).toEqual(only('second', message))
      expect(focused()).toBe(loaded === alex ? button(OPEN_ADD).element : editButton('second').element)
      expect(typed('first')).toEqual(FOR_FIRST)
      if (loaded === withJordan) expect(shown('second')).toEqual(JORDAN_SHOWN)
      wrapper.unmount()
    }
    await open()
  })

  it.each([[fails, CANNOT_TELL], [notFound, NOT_REMOVED]])(
    'says when the profile could not be loaded either', async (answer, message) => {
      await openAsking()
      answers.remove = answer
      answers.load = fails
      await press(YES)
      expect(messages()).toEqual(only('second', message))
      expect(wrapper.text()).toContain(COULD_NOT_LOAD)
      expect(completeness()).toBeUndefined()
      // The question stays, but not their details, because nobody knows what's saved.
      expect(question().text()).toContain(SAM_QUESTION)
      expect(shown('second')).toBeUndefined()
      expect(buttons()).toEqual(['Try again', SAVE_ALEX, 'Cancel changes for Alex Example', YES, KEEP])

      // They're still there, so nothing else changes.
      answers.load = () => json(both)
      await press('Try again')
      expect(messages()).toEqual(only('second', message))
      expect(question()).toBeDefined()
      expect(shown('second')).toEqual(SAM_SHOWN)
    },
  )

  it('F16: the question does not say there is no name while what is saved is not known', async () => {
    const noName = { ...alex, second_adult: { ...sam, name: null } }
    await openAsking(noName)
    expect(question().text()).toContain(NO_NAME_QUESTION)
    // Saving the first adult loses the profile too, while the question about the second is open.
    for (const [kind, act] of [['remove', () => press('Yes, remove the other adult')], ['first', () => submit('first')]]) {
      await type('first', { Day: '4', Month: '06', Year: '1985' })
      answers[kind] = fails
      answers.load = fails
      await act()
      expect(wrapper.get('#removal-question').text()).toBe('Remove the other adult?')
      expect(title('second')).toBe('Other adult')
      expect(wrapper.text()).not.toMatch(/no name|no saved name/i)
      answers.load = () => json(noName)
      await press('Try again')
      expect(wrapper.get('#removal-question').text()).toBe(NO_NAME_QUESTION)
      expect(title('second')).toBe('No name yet Other adult')
    }
  })

  it('canceling the question with nothing loaded hides their card until the profile loads', async () => {
    await openAsking()
    answers.remove = fails
    answers.load = fails
    await press(YES)
    await press(KEEP)
    expect(part('second').findAll('h3, button')).toEqual([])
    expect(focused()).toBe(wrapper.get('h2').element)
    answers.load = () => json(both)
    await press('Try again')
    expect(shown('second')).toEqual(SAM_SHOWN)
  })

  it.each([
    ['nobody', alex, SOMEONE_REMOVED], ['Jordan', withJordan, `${SOMEONE_REMOVED} ${ADDED_SINCE}`],
  ])('F16: if only a later Try again shows they have gone, with %s there, it does not say you removed them', async (_, loaded, message) => {
    for (const cancel of [false, true]) {
      await openAsking()
      answers.remove = fails
      answers.load = fails
      await press(YES)
      if (cancel) await press(KEEP)
      answers.load = () => json(loaded)
      await press('Try again')
      expect(messages()).toEqual(only('second', message))
      expect(question()).toBeUndefined()
      expect(focused()).toBe(wrapper.get('h2').element)
      expect(typed('first')).toEqual(FOR_FIRST)
      if (loaded === withJordan) expect(shown('second')).toEqual(JORDAN_SHOWN)
      else expect(button(OPEN_ADD)).toBeDefined()
      wrapper.unmount()
    }
    await open()
  })

  it('a new action clears a removal\'s messages, and it clears the others', async () => {
    await open(both)
    await press(ASK)
    answers.remove = () => json({}, 400)
    await press(YES)
    const alert = alertIn('second')
    await press(YES)
    // It's a new alert, so it's read out again.
    expect(alertIn('second').textContent.trim()).toBe(NOT_REMOVED)
    expect(alertIn('second')).not.toBe(alert)
    // Something in the other part leaves it.
    await edit('first')
    await submit('first')
    expect(messages()).toEqual({ first: [FIRST_SAVED], second: [NOT_REMOVED], line: '' })
    // Its own part clears it, and every success.
    await press(KEEP)
    expect(messages()).toEqual(QUIET)
    await edit('first')
    answers.first = () => json({}, 400)
    await submit('first')
    const firstError = messages().first
    await edit('second')
    answers.change = () => json({}, 400)
    await submit('second')
    expect(messages()).toEqual({ first: firstError, second: [NOT_SAVED], line: '' })
    await press('Cancel changes for Sam Sample')
    await press(ASK)
    expect(messages()).toEqual({ first: firstError, second: [], line: '' })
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
      for (const label of [YES, KEEP, SAVE_ALEX]) await press(label)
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
      expect(buttons()).toEqual([SAVE_ALEX, 'Cancel changes for Alex Example', YES, KEEP])
      for (const item of wrapper.findAll('button')) {
        expect(item.attributes('aria-disabled')).toBe('true')
        expect(item.classes()).toContain('aria-disabled:opacity-50')
        expect(item.attributes()).not.toHaveProperty('disabled')
      }
      const calls = fetch.mock.calls.length
      for (const item of wrapper.findAll('button')) await item.trigger('click')
      await submit('first')
      expect(fetch.mock.calls).toHaveLength(calls)
      expect(messages()).toEqual({ first: [STILL_WORKING], second: [REMOVING], line: '' })
      expect(focused()).toBe(yes)
      running.resolve(json(both, running === removal ? 500 : 200))
      await flushPromises()
    }
    expect(messages()).toEqual(only('second', STILL_THERE))
    for (const item of wrapper.findAll('button')) expect(item.attributes()).not.toHaveProperty('aria-disabled')
  })

  it('nothing in view mode opens while something else runs', async () => {
    await openForms(both, ['first'])
    const answer = later()
    answers.first = () => answer.promise
    await submit('first')
    for (const label of [ASK, 'Edit details for Sam Sample']) {
      expect(button(label).attributes('aria-disabled')).toBe('true')
      expect(button(label).classes()).toContain('aria-disabled:opacity-50')
      expect(button(label).attributes()).not.toHaveProperty('disabled')
      await press(label)
      expect(shown('second')).toEqual(SAM_SHOWN)
      expect(question()).toBeUndefined()
      expect(status('second')).toBe(STILL_WORKING)
    }
    answer.resolve(json(both))
    await flushPromises()
    expect(shown('second')).toEqual(SAM_SHOWN)
    expect(question()).toBeUndefined()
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

    const before = wrapper.html()
    const calls = fetch.mock.calls.length
    removal.resolve(json(alex))
    loading.resolve(json(alex))
    await flushPromises()
    expect(wrapper.html()).toBe(before)
    expect(fetch.mock.calls).toHaveLength(calls)
    expect(vi.getTimerCount()).toBe(0)
    await press(KEEP)
    expect(question()).toBeUndefined()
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
    await openTyped()
    answers.change = answer
    if (load) answers.load = load
    button(SAVE_SAM).element.focus()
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
    const save = button(SAVE_SAM).element
    save.focus()
    await submit('second')
    expect(messages()).toEqual(only('second', NOT_SAVED))
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(focused()).toBe(save)
    await submit('second')
    expect(sent().at(-1)).toMatchObject({ kind: 'change', id: sam.id })
  })

  it('a 404 with the code for the first adult says nothing about the second', async () => {
    await openTyped()
    await type('first', { Day: '4', Month: '06', Year: '1985' })
    answers.first = notFound
    answers.load = fails
    await submit('first')
    expect(messages()).toEqual(only('first', "The owner's details weren't saved this time."))
    expect(button(SAVE_SAM)).toBeDefined()
  })

  it.each([['nobody', null, ''], ['Jordan', jordan, ALREADY]])(
    'F15: an add whose answer no longer has them, with %s there, says they were removed', async (_, second, line) => {
      await open(alex)
      await press(OPEN_ADD)
      await type('second', FOR_SECOND)
      answers.add = () => json({ ...alex, second_adult: second })
      field('second', 'Name').element.focus()
      await submit('second')
      expect(messages()).toEqual({ ...only('second', ADDED_HAS_GONE), line })
      expect(sent('load')).toHaveLength(1)
      expect(focused()).toBe(alertIn('second'))
      const [{ body: { id } }] = sent('add')
      await expectAddForm()
      expect(sent('add')[1].body.id).not.toBe(id)
    },
  )

  it('F15: after a 409 for an add, nobody there means it does not say there is already one', async () => {
    await open(alex)
    await press(OPEN_ADD)
    await type('second', FOR_SECOND)
    answers.add = () => json({ detail: 'second_adult_exists' }, 409)
    await submit('second')
    expect(messages()).toEqual(only('second', "The adult you're adding wasn't saved this time."))
    expect(typed('second')).toEqual(FOR_SECOND)
    expect(button(CANCEL_ADD)).toBeDefined()
  })

  it('canceling the add form shows whoever is there now, even the same adult added back', async () => {
    for (const [there, details] of [[jordan, JORDAN_SHOWN], [sam, SAM_SHOWN]]) {
      await openTyped()
      await type('first', { Day: '4', Month: '06', Year: '1985' })
      answers.change = notFound
      answers.load = () => json(alex)
      await submit('second')
      answers.first = () => json({ ...alex, second_adult: there })
      await submit('first')
      expect(messages()).toEqual({ first: [FIRST_SAVED], second: [HAS_GONE], line: ALREADY })
      expect(typed('second')).toEqual(FOR_SECOND)
      await press(CANCEL_ADD)
      expect(shown('second')).toEqual(details)
      expect(messages()).toEqual(QUIET)
      wrapper.unmount()
    }
    await open()
  })

  it('N4: does not lose the focus when the message that has it is cleared', async () => {
    await openTyped()
    answers.change = notFound
    answers.load = () => json(alex)
    field('second', 'Name').element.focus()
    await submit('second')
    expect(focused()).toBe(alertIn('second'))
    const answer = later()
    answers.add = () => answer.promise
    await submit('second')
    expect(focused()).toBe(part('second').get('h3').element)
    answer.resolve(json(both))
    await flushPromises()
    expect(messages().second).toHaveLength(1)
  })

  it('N4: the message does not take the focus from the first adult\'s fields', async () => {
    await openTyped()
    const answer = later()
    answers.change = () => answer.promise
    await submit('second')
    field('first', 'Year').element.focus()
    answer.resolve(json(alex))
    await flushPromises()
    expect(messages()).toEqual(only('second', HAS_GONE))
    expect(focused()).toBe(field('first', 'Year').element)
  })
})

describe('F16: saving the first adult finds that someone removed the second', () => {
  const UNKNOWN = "Something went wrong, and we can't tell if the owner's details were saved. Compare them with what's saved now before you try again."
  const finds = [
    ['nobody there', () => json(alex), undefined, FIRST_SAVED, false],
    ['Jordan there', () => json(withJordan), undefined, FIRST_SAVED, true],
    ['nobody there after an unknown result', fails, () => json(alex), UNKNOWN, false],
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

  it.each(finds)('F5: with %s, keeps an open form\'s text and focus, and says so', async (_, answer, load, message, someone) => {
    for (const place of ['Name', 'Year']) {
      await openTyped()
      const element = await saveFirst(answer, load, () => field('second', place).element)
      expect(messages()).toEqual({ first: [message], second: [HAS_GONE], line: someone ? ALREADY : '' })
      expect(focused()).toBe(element)
      expect(element.isConnected).toBe(true)
      await expectAddForm()
      wrapper.unmount()
    }
    await open()
  })

  it.each(finds)('F15 N4: with %s and no form open, says so and never leaves the focus nowhere', async (_, answer, load, message, someone) => {
    const places = [
      ['the Remove button', false, () => button(ASK).element],
      ['the Edit button', false, () => editButton('second').element],
      ['the question', true, () => question().element],
      ['Yes', true, () => button(YES).element],
      ['Cancel', true, () => button(KEEP).element],
    ]
    for (const [name, asking, place] of places) {
      if (asking) await openAsking()
      else await openForms(both, ['first'])
      if (asking) {
        // An old error about the removal goes with the question.
        answers.remove = () => json({}, 400)
        await press(YES)
      }
      const element = await saveFirst(answer, load, place)
      // Both messages show: a result for the first adult, and that the second has gone.
      const notice = someone ? `${SOMEONE_REMOVED} ${ADDED_SINCE}` : SOMEONE_REMOVED
      expect(messages(), name).toEqual({ first: [message], second: [notice], line: '' })
      expect(question(), name).toBeUndefined()
      const next = someone ? editButton('second') : button(OPEN_ADD)
      expect(focused(), name).toBe(element.isConnected ? element : next.element)
      if (someone) expect(shown('second'), name).toEqual(JORDAN_SHOWN)
      wrapper.unmount()
    }
    await open()
  })

  it('F15: the next action clears that message', async () => {
    await openForms(both, ['first'])
    await saveFirst(() => json(alex), undefined, () => button(SAVE_ALEX).element)
    expect(messages().second).toEqual([SOMEONE_REMOVED])
    await press(OPEN_ADD)
    expect(messages()).toEqual(QUIET)
  })

  it('F16: someone whose save had an unknown result has gone, so it no longer says to compare', async () => {
    for (const [find, first] of [[() => submit('first'), FIRST_SAVED], [() => press('Try again')]]) {
      await openForms(both)
      answers.change = fails
      if (!first) answers.load = fails
      await submit('second')
      expect(messages().second[0]).toContain("we can't tell")
      answers.first = () => json(alex)
      answers.load = () => json(alex)
      await find()
      expect(messages()).toEqual({ first: first ? [first] : [], second: [HAS_GONE], line: '' })
      expect(title('second')).toBe('Add another adult')
      wrapper.unmount()
    }
    await open()
  })

  it.each([
    ['no name', { ...sam, name: null }, 'The other adult'],
    ['the same name', { ...sam, name: alex.name }, 'The other adult, Alex Example,'],
  ])('F10: with %s, says which adult has gone', async (_, second, subject) => {
    await openForms({ ...alex, second_adult: second }, ['first'])
    answers.first = () => json(alex)
    await submit('first')
    expect(messages().second).toEqual([`${subject} has been removed from this profile.`])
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
  expect(scrolled.splice(0)).toEqual([STILL_THERE])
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

  for (const [focusOnQuestion, last] of [[false, FIRST_SAVED], [true, SOMEONE_REMOVED]]) {
    await openAsking()
    await type('first', { Day: '4', Month: '06', Year: '1985' })
    answers.first = () => json({ ...alex, name: 'Alex Example' })
    button(focusOnQuestion ? YES : SAVE_ALEX).element.focus()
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
