import { apiRequest } from '@/modules/auth'

export const fieldErrors = {
  amount_missing: ['amount', 'Enter an amount.'],
  amount_invalid: ['amount', 'Enter an amount from $0 to $999,999.99, with no minus sign and no more than two decimal places.'],
  description_too_long: ['description', 'Use 200 characters or fewer for the description.'],
  description_not_accepted: ['description', 'Take out line breaks and other control characters from the description.'],
}

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

// "2027-07" is "July 2027".
export function monthName(month) {
  const [year, number] = month.split('-')
  return `${MONTHS[Number(number) - 1]} ${year}`
}

export const FIRST_YEAR = 2000

// The months offered in a year, from January 2000 up to and including the newest month.
export function yearsUpTo(newest) {
  const last = Number(newest.slice(0, 4))
  return Array.from({ length: last - FIRST_YEAR + 1 }, (_, index) => last - index)
}

export function monthsIn(year, newest) {
  const [last, lastMonth] = newest.split('-').map(Number)
  return MONTHS.slice(0, year === last ? lastMonth : 12).map((name, index) => ({
    number: String(index + 1).padStart(2, '0'),
    name,
  }))
}

// Keep the chosen month number when the year changes, but never go past the newest month.
export function monthFor(year, number, newest) {
  const [last, lastMonth] = newest.split('-').map(Number)
  const capped = year === last ? Math.min(Number(number), lastMonth) : Number(number)
  return `${year}-${String(capped).padStart(2, '0')}`
}

// Format the API's cents as text; the browser never converts an amount to a number.
export function money(amount) {
  const [dollars, cents] = amount.split('.')
  return `$${dollars.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${cents}`
}

const isId = (value) => typeof value === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)
const isMoney = (value) => typeof value === 'string' && /^[0-9]{1,6}\.[0-9]{2}(?![\s\S])/.test(value)

function readableTotal(total) {
  return total === null || (
    isMoney(total?.amount) && (total.description === null || typeof total.description === 'string')
  )
}

function readableMonth(page) {
  if (typeof page?.month !== 'string' || !/^[0-9]{4}-(0[1-9]|1[0-2])$/.test(page.month)
    || !Array.isArray(page.categories) || page.categories.length < 1
    || !page.categories.every((category) => isId(category?.id) && typeof category.name === 'string' && readableTotal(category.total))
    || new Set(page.categories.map((category) => category.id)).size !== page.categories.length) {
    throw new Error('Unexpected spending answer')
  }
  return page
}

// A request may finish after the deadline; its answer can't replace a newer one.
async function ask(path, options) {
  let timer
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error('No spending answer in time')), 20_000)
  })
  try {
    return readableMonth(await Promise.race([apiRequest(path, options), deadline]))
  } finally {
    clearTimeout(timer)
  }
}

// Opening adds the starting categories the first time, and always answers this month.
export const openSpending = (csrfToken) => ask('api/spending/open', { method: 'POST', csrfToken })

// An earlier month is only read. Nothing is saved by looking at it.
export const readMonth = (month) => ask(`api/spending/${month}`, { method: 'GET' })

export const saveTotal = (month, id, body, csrfToken) => (
  ask(`api/spending/${month}/totals/${encodeURIComponent(id)}`, { method: 'PUT', body, csrfToken })
)

// Deleting a total that is already gone answers the same way, so it is not an error.
export const deleteTotal = (month, id, csrfToken) => (
  ask(`api/spending/${month}/totals/${encodeURIComponent(id)}`, { method: 'DELETE', csrfToken })
)
