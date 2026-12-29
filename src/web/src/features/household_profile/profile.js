import { apiRequest, getJson } from '@/modules/auth'

const PATH = 'api/household-profile'
const SECOND_ADULT = `${PATH}/second-adult`
const DETAILS = ['name', 'birth_date', 'age']
const LONGEST_WAIT = 20_000

export const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

function hasFields(value, fields) {
  return Boolean(value) && fields.every((field) => Object.hasOwn(value, field))
}

function readable(profile) {
  // The second adult is null when there isn't one. Leaving it out isn't the same.
  const second = profile?.second_adult
  if (hasFields(profile, DETAILS) && (second === null || hasFields(second, ['id', ...DETAILS]))) return profile
  throw new Error('Unexpected answer')
}

// Gives up after 20 seconds, because apiRequest has no limit. An answer that comes later is ignored.
async function ask(request) {
  let timer
  const noAnswer = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error('No answer in time')), LONGEST_WAIT)
  })
  try {
    return readable(await Promise.race([request, noAnswer]))
  } finally {
    clearTimeout(timer)
  }
}

export function loadProfile() {
  return ask(getJson(PATH))
}

export function saveFirstAdult(details, csrfToken) {
  return ask(apiRequest(PATH, { method: 'PUT', body: details, csrfToken }))
}

export function addSecondAdult(id, details, csrfToken) {
  return ask(apiRequest(SECOND_ADULT, { method: 'POST', body: { id, ...details }, csrfToken }))
}

export function saveSecondAdult(id, details, csrfToken) {
  return ask(apiRequest(pathFor(id), { method: 'PUT', body: details, csrfToken }))
}

export async function removeSecondAdult(id, csrfToken) {
  const profile = await ask(apiRequest(pathFor(id), { method: 'DELETE', csrfToken }))
  // The removal can't have worked if they're still there.
  if (profile.second_adult?.id === id) throw new Error('Unexpected answer')
  return profile
}

function pathFor(id) {
  return `${SECOND_ADULT}/${encodeURIComponent(id)}`
}

export async function claimFirstOpen(csrfToken) {
  const answer = await apiRequest(`${PATH}/first-open`, { method: 'POST', csrfToken })
  return answer?.open === true
}

// Dates stay as text, because a browser's Date can move a birth date by a day.
export function splitDate(date) {
  const [year = '', month = '', day = ''] = date?.split('-') ?? []
  return { year, month, day: day.replace(/^0/, '') }
}

// Returns the details to send, or null if the birth date is only partly filled in.
export function toDetails(entered) {
  const day = entered.day.trim()
  const year = entered.year.trim()
  const filledIn = [day, entered.month, year].filter(Boolean).length
  if (filledIn === 1 || filledIn === 2) return null
  return {
    name: entered.name,
    birth_date: filledIn ? `${year}-${entered.month}-${day.padStart(2, '0')}` : null,
  }
}

export function formatDate(date) {
  const { year, month, day } = splitDate(date)
  return `${MONTHS[Number(month) - 1]} ${day}, ${year}`
}
