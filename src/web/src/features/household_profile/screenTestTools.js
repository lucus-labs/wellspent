import { flushPromises, mount } from '@vue/test-utils'
import { expect, vi } from 'vitest'
import HouseholdProfileScreen from './HouseholdProfileScreen.vue'

// Shared by this folder's screen tests. Answers come from a stand-in for the server, so the
// real request code runs too.
export const nothing = { name: null, birth_date: null, age: null, second_adult: null }
export const alex = { name: 'Alex Example', birth_date: '1985-06-04', age: 42, second_adult: null }
export const sam = { id: '0b9f1c52-6d3e-4a87-9c14-2f5e8d7a6b30', name: 'Sam Sample', birth_date: '1992-11-03', age: 34 }
export const jordan = { id: '7c2d4e18-95ab-4f60-8e31-d6b0a9c3f572', name: 'Jordan Sample', birth_date: '1990-04-20', age: 37 }
export const both = { ...alex, second_adult: sam }
export const LABELS = ['Name', 'Day', 'Month', 'Year']
export const ADULTS = ['first', 'second']

const PATH = '/api/household-profile'

// What the server answers to each request: 'load', 'first', 'add', 'change' or 'remove'. Each
// one gets the body and the id in the address.
export let answers
export let wrapper
// The second adult the server has, unless a test answers for it.
let second

export function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

export function refusal(code) {
  return () => json({ detail: code }, 422)
}

export function later() {
  let resolve
  const promise = new Promise((done) => { resolve = done })
  return { promise, resolve }
}

function kindOf(method, path) {
  if (path === PATH) return { GET: 'load', PUT: 'first' }[method]
  if (path === `${PATH}/second-adult`) return { POST: 'add' }[method]
  return path.startsWith(`${PATH}/second-adult/`) ? { PUT: 'change', DELETE: 'remove' }[method] : undefined
}

export function startServer() {
  second = null
  // The server answers a change with the whole profile.
  const withSecond = (adult) => {
    second = adult
    return json({ ...alex, second_adult: second })
  }
  answers = {
    first: (body) => json({ ...alex, ...body, second_adult: second }),
    add: (body) => withSecond({ ...body, age: 34 }),
    change: (body, id) => withSecond({ id, ...body, age: 34 }),
    remove: () => withSecond(null),
  }
  vi.stubGlobal('fetch', vi.fn(async (url, { method, body }) => {
    const path = new URL(url).pathname
    const kind = kindOf(method, path)
    expect(kind, `${method} ${path}`).toBeDefined()
    return answers[kind](body && JSON.parse(body), path.split('/').at(-1))
  }))
}

export function stopServer() {
  checkWording()
  wrapper.unmount()
  vi.unstubAllGlobals()
}

export async function open(profile = nothing, username = 'member') {
  answers.load = typeof profile === 'function' ? profile : () => json(profile)
  second = profile.second_adult ?? null
  wrapper = mount(HouseholdProfileScreen, {
    props: { session: { user: { username }, csrf_token: 'csrf-token' } },
    attachTo: document.body,
  })
  await settle()
}

// Opens the page, then the form of each adult who's there.
export async function openForms(profile = both, adults = profile.second_adult ? ADULTS : ['first']) {
  await open(profile)
  for (const adult of adults) await edit(adult)
}

// Waits, then checks the page. This runs after every step of every test, so it covers every
// state that the tests reach.
export async function settle() {
  await flushPromises()
  checkWording()
}

function checkWording() {
  // Text, labels and descriptions. The ids have "first-adult" in them, which nobody sees.
  expect(wrapper.html()).not.toMatch(/(first|second) adult/i)
  expect(wrapper.html()).not.toContain("What's saved")
  // A name can't change the order of the text around it, in the text or in a label.
  expect(wrapper.html()).not.toMatch(/[\u202a-\u202e\u2066-\u2069]/)
  // An error never has a saved or typed name in it (N3).
  for (const alert of wrapper.findAll('[role="alert"]')) {
    expect(alert.text()).not.toMatch(/\b(Alex|Sam|Samantha|Jordan|Robin|Example|Sample|Typed)\b/)
  }
}

// The requests sent, without loads unless they're asked for.
export function sent(kind) {
  return fetch.mock.calls
    .map(([url, options]) => {
      const path = new URL(url).pathname
      return {
        kind: kindOf(options.method, path),
        id: path.split('/').at(-1),
        body: options.body && JSON.parse(options.body),
        headers: options.headers,
      }
    })
    .filter((request) => (kind ? request.kind === kind : request.kind !== 'load'))
}

// Each adult's part of the page: their card, or the offer to add them, then their status area.
export function part(adult) {
  const parts = wrapper.findAll('section > div').filter((item) => item.element.lastElementChild?.matches('[role="status"]'))
  // The page's heading is in the first of these.
  return parts[ADULTS.indexOf(adult) + 1]
}

// What people see, without the words that are only for a screen reader.
export function seen(item) {
  const copy = item.element.cloneNode(true)
  for (const hidden of copy.querySelectorAll('.sr-only')) hidden.remove()
  return copy.textContent.trim()
}

// Finds a field the way a person does, by its visible label in that adult's part.
export function field(adult, label) {
  const found = part(adult).findAll('label').find((item) => seen(item) === label)
  expect(found, `${adult} ${label}`).toBeDefined()
  return wrapper.get(`#${found.attributes('for')}`)
}

export const nameOf = (item) => item.attributes('aria-label') ?? item.text()

// Finds a button by the name a screen reader says.
export function button(name) {
  return wrapper.findAll('button').find((item) => nameOf(item) === name)
}

export function buttons() {
  return wrapper.findAll('button').map(nameOf)
}

export async function press(name) {
  await button(name).trigger('click')
  await settle()
}

export function editButton(adult) {
  return part(adult).findAll('button').find((item) => item.text() === 'Edit')
}

export async function edit(adult) {
  await editButton(adult).trigger('click')
  await settle()
}

export async function type(adult, entered) {
  for (const [label, value] of Object.entries(entered)) await field(adult, label).setValue(value)
}

export function typed(adult) {
  return Object.fromEntries(LABELS.map((label) => [label, field(adult, label).element.value]))
}

export function hasForm(adult) {
  return part(adult).find('form').exists()
}

export async function submit(adult) {
  await part(adult).get('form').trigger('submit')
  await settle()
}

const texts = (found) => found.map((item) => item.text())

export function status(adult) {
  return texts(part(adult).findAll('[role="status"]')).at(-1)
}

// Every message in both adults' parts. "line" is the status area at the top of the second form.
export function messages() {
  checkWording()
  return {
    first: [...texts(part('first').findAll('[role="alert"]')), status('first')].filter(Boolean),
    second: [...texts(part('second').findAll('[role="alert"]')), status('second')].filter(Boolean),
    line: hasForm('second') ? part('second').get('form [role="status"]').text() : '',
  }
}

export function describedBy(adult, label) {
  return field(adult, label).attributes('aria-describedby').split(' ')
    .map((id) => document.getElementById(id).textContent.trim())
}

export function heading(adult) {
  return part(adult).find('h3')
}

// The heading's words, such as "Alex Example Owner", with spaces as a browser shows them.
export function title(adult) {
  return heading(adult).text().replace(/\s+/g, ' ')
}

function listIn(list) {
  const values = texts(list.findAll('dd'))
  return Object.fromEntries(texts(list.findAll('dt')).map((term, at) => [term, values[at]]))
}

// What an adult's card shows as saved, or undefined if it doesn't show that.
export function shown(adult) {
  if (hasForm(adult) || !part(adult).find('dl').exists()) return undefined
  return { Heading: title(adult), ...listIn(part(adult).get('dl')) }
}

// The "Saved now" list in a form, or undefined.
export function savedNow(adult) {
  const list = part(adult).find('form dl')
  if (!list.exists()) return undefined
  const group = wrapper.get(`#${adult}-adult-saved-now`)
  expect(group.text()).toBe('Saved now')
  expect(list.element.closest('[role="group"]').getAttribute('aria-labelledby')).toBe(group.attributes('id'))
  expect(list.element.closest('[role="alert"]')).toBeNull()
  return listIn(list)
}

// The sentences that say if the profile is complete, or undefined.
export function completeness() {
  const first = wrapper.findAll('section p').find((item) => item.text().startsWith('This profile is'))
  return first && [...first.element.parentElement.children].map((item) => item.textContent.trim())
}
