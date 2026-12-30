import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { describeAdult, ROLES } from '../household_profile/naming.js'
import { adultKey, adultRole, fieldErrors, payBody, payDraft, refusedField, requestPay } from './pay.js'

export function usePay({ session, sessionEnded, focusAfter }) {
  const page = shallowRef(null)
  const known = shallowRef(null)
  const year = ref(null)
  const years = ref([])
  const running = ref('')
  const loadFailed = ref(false)
  const notice = ref('')
  const status = ref('')
  const entries = reactive(new Map())
  let current

  const key = (adult) => `${year.value}:${adultKey(adult)}`
  const entryFor = (adult) => entries.get(key(adult))
  const context = computed(() => page.value ?? (known.value?.year === year.value ? known.value : null))
  const adults = computed(() => {
    const [owner, other] = context.value?.adults ?? []
    if (!context.value?.has_rules) return []
    const profile = { name: owner.name, second_adult: other }
    return context.value.adults
      .filter((adult) => page.value || entryFor(adult)?.draft || entryFor(adult)?.asking)
      .map((adult) => ({ adult, who: describeAdult(adultRole(adult), profile), entry: entryFor(adult) }))
  })

  function reset() {
    current = undefined
    page.value = known.value = year.value = null
    years.value = []
    entries.clear()
    running.value = notice.value = status.value = ''
    loadFailed.value = false
  }

  onScopeDispose(reset)
  watch(session, (next, previous) => {
    if (next === previous) return
    reset()
    if (next) load()
  }, { flush: 'sync' })

  function accept(answer) {
    year.value = answer.year
    years.value = answer.years
    page.value = known.value = answer
    loadFailed.value = false
    const found = new Set(answer.adults.map(key))
    for (const id of entries.keys()) {
      if (id.startsWith(`${answer.year}:`) && (!answer.has_rules || !found.has(id))) entries.delete(id)
    }
    if (answer.has_rules) {
      for (const id of found) {
        if (!entries.has(id)) entries.set(id, { draft: null, asking: false, status: '', error: '', field: '', reason: '' })
      }
    }
  }

  function start(kind) {
    if (running.value || !session()) return null
    current = { session: session() }
    running.value = kind
    return current
  }

  const isCurrent = (task) => current === task && session() === task.session

  function expired(error) {
    reset()
    sessionEnded(error)
  }

  async function load(chosen = year.value) {
    if (chosen !== null && !years.value.includes(chosen)) return
    const task = start('load')
    if (!task) return
    try {
      year.value = chosen
      page.value = null
      notice.value = status.value = ''
      loadFailed.value = false
      const answer = await requestPay(chosen)
      if (isCurrent(task)) accept(answer)
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) expired(error)
      else loadFailed.value = true
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  function clearResult(entry) {
    entry.error = entry.status = entry.field = entry.reason = ''
  }

  function action(adult, kind) {
    if (running.value || (!page.value && (kind === 'edit' || kind === 'ask'))) return
    const entry = entryFor(adult)
    if (!entry) return
    const moveFocus = focusAfter(adult)
    clearResult(entry)
    if (kind === 'edit') entry.draft = payDraft(adult.pay)
    if (kind === 'cancel') entry.draft = null
    if (kind === 'ask') entry.asking = true
    if (kind === 'keep') entry.asking = false
    moveFocus({ edit: 'first-field', cancel: 'change', ask: 'question', keep: 'delete' }[kind])
  }

  async function refresh(task, chosen) {
    try {
      const answer = await requestPay(chosen)
      if (isCurrent(task)) accept(answer)
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) expired(error)
      else {
        page.value = null
        loadFailed.value = true
      }
    }
  }

  function refused(entry, [field, reason], moveFocus) {
    entry.field = field
    entry.reason = reason
    entry.error = 'Nothing was saved. Fix the field marked below.'
    moveFocus('field-error')
  }

  async function change(adult, who, method) {
    const entry = entryFor(adult)
    const saving = method === 'PUT'
    if (running.value || !page.value?.has_rules || !entry || !(saving ? entry.draft : entry.asking)) return
    const moveFocus = focusAfter(adult)
    clearResult(entry)
    const submitted = saving ? entry.draft : null
    const body = submitted ? payBody(submitted) : undefined
    if (body === null) {
      refused(entry, refusedField(submitted, 'day_invalid'), moveFocus)
      return
    }
    const typed = JSON.stringify(submitted)
    const task = start('change')
    if (!task) return
    notice.value = status.value = ''
    const chosen = year.value
    const role = ROLES[adultRole(adult)]
    const safeRole = role.charAt(0).toUpperCase() + role.slice(1)
    const past = saving ? 'saved' : 'deleted'
    try {
      const answer = await requestPay(chosen, { adult, method, body, csrfToken: task.session.csrf_token })
      if (!isCurrent(task)) return
      const updated = answer.adults.find((person) => adultKey(person) === adultKey(adult))
      accept(answer)
      const untouched = !saving || typed === JSON.stringify(entry.draft)
      if (untouched) entry.draft = null
      entry.asking = false
      const result = `${who.start}'s pay for ${chosen} was ${past}.`
      if (updated) entry.status = result
      else status.value = result
      if (untouched) moveFocus(saving ? 'change' : 'heading')
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) {
        expired(error)
        return
      }
      const code = error.serverMessage
      if (saving && error.status === 422 && Object.hasOwn(fieldErrors, code)) {
        if (typed === JSON.stringify(entry.draft)) {
          refused(entry, refusedField(submitted, code), moveFocus)
        } else {
          entry.error = 'Nothing was saved. Check your changes and try again.'
          moveFocus('error')
        }
        return
      }
      const unknown = !(error.status >= 400 && error.status < 500)
      if (error.status === 404 || unknown) await refresh(task, chosen)
      if (!isCurrent(task)) return
      if (error.status === 404 && code === 'other_adult_removed' && adult.role === 'other_adult') {
        entries.delete(key(adult))
        if (page.value?.adults.some((person) => adultKey(person) === adultKey(adult))) {
          page.value = { ...page.value, adults: page.value.adults.filter((person) => adultKey(person) !== adultKey(adult)) }
          known.value = page.value
        }
        notice.value = `The other adult was removed from the household profile, so their pay wasn't ${past}.`
        moveFocus('notice')
      } else {
        const message = error.status === 404 && code === 'year_not_offered'
          ? `Wellspent can't work out pay for ${chosen} yet, so nothing was ${past}.`
          : `${safeRole}'s pay for ${chosen} wasn't ${past} this time.${unknown ? " Check what's saved before you try again." : ''}`
        if (entryFor(adult)) {
          entry.error = message
          moveFocus('error')
        } else {
          notice.value = message
          moveFocus('notice')
        }
      }
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  return { page, year, years, running, loadFailed, notice, status, adults, load, action, change }
}
