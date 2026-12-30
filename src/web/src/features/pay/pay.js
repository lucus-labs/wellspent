import { apiRequest } from '@/modules/auth'
import { splitDate } from '../household_profile/profile.js'

export const SCHEDULES = {
  weekly: 'Weekly',
  two_weeks: 'Every two weeks',
  twice_a_month: 'Twice a month',
  monthly: 'Monthly',
}

export const usesPayday = (schedule) => schedule === 'weekly' || schedule === 'two_weeks'
export const adultKey = (adult) => adult.id ?? 'owner'
export const adultRole = (adult) => adult.role === 'owner' ? 'first' : 'second'

export const fieldErrors = {
  salary_missing: ['salary', 'Enter a salary.'],
  salary_invalid: ['salary', 'Enter a salary from $0.01 to $9,999,999.99, with no more than two decimal places.'],
  salary_zero: ['salary', 'For zero salary, choose “No salary this year”.'],
  schedule_missing: ['schedule', 'Choose how often the salary is paid.'],
  schedule_invalid: ['schedule', 'Choose one of the listed pay schedules.'],
  payday_missing: ['payday', 'Enter a day, month and year for the payday.'],
  payday_invalid: ['payday', 'Enter a real payday.'],
  payday_outside_year: ['payday', 'Enter a payday in the selected year.'],
  day_missing: ['days', 'Enter each day of the month.'],
  day_invalid: ['days', 'Enter a whole day from 1 to 31.'],
  days_clash: ['days', 'Choose two days that won’t fall on the same date in a short month.'],
}

export function payDraft(pay) {
  return {
    choice: pay?.no_salary ? 'none' : 'salary',
    salary: pay?.salary ?? '',
    schedule: pay?.schedule ?? '',
    date: splitDate(pay?.payday),
    days: [String(pay?.days?.[0] ?? ''), String(pay?.days?.[1] ?? '')],
  }
}

export function payBody(draft) {
  if (draft.choice === 'none') {
    return { no_salary: true, salary: null, schedule: null, payday: null, days: [] }
  }
  const { salary, schedule, date } = draft
  let payday = null
  let days = []
  if (usesPayday(schedule)) {
    const [day, month, year] = [date.day.trim(), date.month, date.year.trim()]
    if (day && month && year) payday = `${year}-${month}-${day.padStart(2, '0')}`
  } else if (schedule === 'twice_a_month' || schedule === 'monthly') {
    // The server accepts only integer JSON days; a non-integer field can't be sent as typed.
    const entered = draft.days.slice(0, schedule === 'monthly' ? 1 : 2).map((day) => day.trim())
    if (entered.some((day) => day && !wholeDay.test(day))) return null
    days = entered.filter(Boolean).map(Number)
  }
  return { no_salary: false, salary, schedule: schedule || null, payday, days }
}

const wholeDay = /^[0-9]{1,2}(?![\s\S])/

export function refusedField(draft, code) {
  const [group, reason] = fieldErrors[code]
  if (group !== 'days' || code === 'days_clash') return [group, reason]
  const days = draft.days.slice(0, draft.schedule === 'monthly' ? 1 : 2).map((day) => day.trim())
  const index = code === 'day_missing'
    ? days.findIndex((day) => !day)
    : days.findIndex((day) => day && (!wholeDay.test(day) || !isDay(Number(day))))
  return [index < 0 ? group : `month-day-${index}`, reason]
}

const isYear = (value) => Number.isInteger(value) && value >= 1000 && value <= 9999
const isDate = (value) => typeof value === 'string' && value.length === 10 && /^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/.test(value)
const isId = (value) => typeof value === 'string' && value.length === 36 && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)
const isMoney = (value) => typeof value === 'string' && /^[0-9]{1,10}\.[0-9]{2}(?![\s\S])/.test(value)
const isDay = (value) => Number.isInteger(value) && value >= 1 && value <= 31

function readablePay(pay) {
  if (pay === null) return true
  if (pay?.no_salary === true) return true
  if (pay?.no_salary !== false || !isMoney(pay.salary) || !Object.hasOwn(SCHEDULES, pay.schedule) || !Array.isArray(pay.days)) return false
  if (usesPayday(pay.schedule)) return isDate(pay.payday) && pay.days.length === 0
  return pay.payday === null && pay.days.length === (pay.schedule === 'monthly' ? 1 : 2) && pay.days.every(isDay)
}

function readableEstimate(estimate, year) {
  return Number.isInteger(estimate?.count) && estimate.count >= 1 && estimate.count <= 53
    && Array.isArray(estimate.pays) && estimate.pays.length === estimate.count
    && estimate.pays.every((pay, index, pays) => isDate(pay?.payday) && pay.payday.startsWith(`${year}-`)
      && (!index || pays[index - 1].payday < pay.payday) && typeof pay.arrived === 'boolean' && isMoney(pay.full))
    && Array.isArray(estimate.months) && estimate.months.length === 12
    && estimate.months.every((month, index) => month?.month === index + 1 && isMoney(month.full))
    && isMoney(estimate.year_total?.full)
}

function readableAdult(adult, index, { has_rules: hasRules, year }) {
  return adult?.role === (index === 0 ? 'owner' : 'other_adult')
    && (index === 0 ? adult.id === null : isId(adult.id))
    && (adult.name === null || typeof adult.name === 'string')
    && [null, 'unknown', 'out_of_range'].includes(adult.age_note)
    && readablePay(adult.pay)
    && (hasRules && adult.pay?.no_salary === false && adult.age_note !== 'out_of_range'
      ? readableEstimate(adult.estimate, year) : adult.estimate === null)
}

function readablePage(page, year) {
  if (!isYear(page?.year) || (year !== null && page.year !== year)
    || !Array.isArray(page.years) || !page.years.includes(page.year) || !page.years.every(isYear)
    || new Set(page.years).size !== page.years.length || typeof page.has_rules !== 'boolean'
    || !Array.isArray(page.adults) || page.adults.length < 1 || page.adults.length > 2
    || !page.adults.every((adult, index) => readableAdult(adult, index, page))) {
    throw new Error('Unexpected pay answer')
  }
  return page
}

// The request may finish after the deadline; its answer can't replace a newer one.
export async function requestPay(year, { adult, method = 'GET', body, csrfToken } = {}) {
  let path = year === null ? 'api/pay' : `api/pay/${year}`
  if (adult) path += adult.role === 'owner' ? '/owner' : `/other-adult/${encodeURIComponent(adult.id)}`
  let timer
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error('No pay answer in time')), 20_000)
  })
  try {
    return readablePage(await Promise.race([apiRequest(path, { method, body, csrfToken }), deadline]), year)
  } finally {
    clearTimeout(timer)
  }
}

// Format the API's cents as text; the browser never converts an amount to a number.
export function money(amount) {
  const [dollars, cents] = amount.split('.')
  return `$${dollars.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${cents}`
}
