import { apiRequest, getJson } from '@/modules/auth'

const PATH = 'api/household-profile'
const FIELDS = ['name', 'birth_date', 'age']

export const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

function readable(profile) {
  if (!profile || !FIELDS.every((field) => Object.hasOwn(profile, field))) {
    throw new Error('Unexpected answer')
  }
  return profile
}

export async function loadProfile() {
  return readable(await getJson(PATH))
}

export async function saveProfile(details, csrfToken) {
  return readable(await apiRequest(PATH, { method: 'PUT', body: details, csrfToken }))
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

export function formatDate(date) {
  const { year, month, day } = splitDate(date)
  return `${MONTHS[Number(month) - 1]} ${day}, ${year}`
}
