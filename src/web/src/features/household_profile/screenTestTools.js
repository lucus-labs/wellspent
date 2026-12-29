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
  wrapper.unmount()
  vi.unstubAllGlobals()
}

export async function open(profile = nothing) {
  answers.load = typeof profile === 'function' ? profile : () => json(profile)
  second = profile.second_adult ?? null
  wrapper = mount(HouseholdProfileScreen, {
    props: { session: { user: { username: 'member' }, csrf_token: 'csrf-token' } },
    attachTo: document.body,
  })
  await flushPromises()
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

export function part(adult) {
  const title = `${adult === 'first' ? 'First' : 'Second'} adult`
  return wrapper.findAll('[data-slot="card"]').find((card) => card.find('h3').text() === title)
}

// Finds a field the way a person does, by its visible label and its group.
export function field(adult, label) {
  const who = `${adult === 'first' ? 'First' : 'Second'} adult's`
  const inName = label === 'Name'
  const group = inName
    ? wrapper
    : wrapper.findAll('fieldset').find((item) => item.get('legend').text() === `${who} birth date`)
  const found = group.findAll('label').find((item) => item.text() === (inName ? `${who} name` : label))
  expect(found, `${who} ${label}`).toBeDefined()
  return wrapper.get(`#${found.attributes('for')}`)
}

export function button(text) {
  return wrapper.findAll('button').find((item) => item.text() === text)
}

export async function press(text) {
  await button(text).trigger('click')
  await flushPromises()
}

export async function type(adult, entered) {
  for (const [label, value] of Object.entries(entered)) await field(adult, label).setValue(value)
}

export function typed(adult) {
  return Object.fromEntries(LABELS.map((label) => [label, field(adult, label).element.value]))
}

export async function submit(adult) {
  await part(adult).get('form').trigger('submit')
  await flushPromises()
}

const texts = (found) => found.map((item) => item.text())

export function status(adult) {
  return texts(part(adult).findAll('[role="status"]')).at(-1)
}

// Every message in both adults' parts. "line" is the status area at the top of the second form.
export function messages() {
  const form = part('second').find('form')
  return {
    first: [...texts(part('first').findAll('[role="alert"]')), status('first')].filter(Boolean),
    second: [...texts(part('second').findAll('[role="alert"]')), status('second')].filter(Boolean),
    line: form.exists() ? form.get('[role="status"]').text() : '',
  }
}

export function describedBy(adult, label) {
  return field(adult, label).attributes('aria-describedby').split(' ')
    .map((id) => document.getElementById(id).textContent.trim())
}

export function savedCard() {
  return wrapper.findAll('[data-slot="card"]').find((card) => card.find('h3').text() === "What's saved")
}

// What's saved: its sentences, then each adult's details.
export function saved() {
  const card = savedCard()
  return {
    sentences: texts(card.findAll('p')),
    adults: Object.fromEntries(card.findAll('h4').map((heading, index) => {
      const list = card.findAll('dl')[index]
      const values = texts(list.findAll('dd'))
      return [heading.text(), Object.fromEntries(texts(list.findAll('dt')).map((term, at) => [term, values[at]]))]
    })),
  }
}
