import { onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { withoutControls } from '../household_profile/naming.js'
import { deleteTotal, fieldErrors, monthName, openSpending, readMonth, saveTotal } from './spending.js'

export function useSpending({ session, sessionEnded, focusAfter }) {
  const page = shallowRef(null)
  const running = ref('')
  const loadFailed = ref(false)
  const monthError = ref('')
  // The newest month, from the opening answer; an earlier month's answer can't change it.
  const newest = ref('')
  // What someone typed stays here until it is saved or canceled.
  const entries = reactive(new Map())
  let current

  const blank = () => ({ draft: null, confirming: false, error: '', field: '', reason: '', status: '' })
  const entryFor = (id) => {
    if (!entries.has(id)) entries.set(id, blank())
    return entries.get(id)
  }

  function reset() {
    current = undefined
    page.value = null
    entries.clear()
    running.value = ''
    loadFailed.value = false
    monthError.value = ''
    newest.value = ''
  }

  // A confirmation lasts only while its category still has a total, so a new answer
  // that removes the total can't leave it open, or bring it back later.
  watch(page, (answer) => {
    for (const category of answer?.categories ?? []) {
      const entry = entries.get(category.id)
      if (entry?.confirming && !category.total) entry.confirming = false
    }
  }, { flush: 'sync' })

  onScopeDispose(reset)
  watch(session, (next, previous) => {
    if (next === previous) return
    reset()
    if (next) load()
  }, { flush: 'sync' })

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

  async function load() {
    const task = start('load')
    if (!task) return
    loadFailed.value = false
    monthError.value = ''
    try {
      const answer = await openSpending(task.session.csrf_token)
      if (isCurrent(task)) {
        page.value = answer
        newest.value = answer.month
      }
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) expired(error)
      else {
        page.value = null
        loadFailed.value = true
      }
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  function action(category, kind) {
    if (running.value || !page.value) return
    const entry = entryFor(category.id)
    const moveFocus = focusAfter(category)
    entry.error = entry.field = entry.reason = entry.status = ''
    if (kind === 'edit') {
      entry.draft = {
        amount: category.total?.amount ?? '',
        description: category.total?.description ?? '',
      }
    }
    if (kind === 'cancel') entry.draft = null
    if (kind === 'ask-delete' && category.total && !entry.draft) entry.confirming = true
    if (kind === 'cancel-delete') entry.confirming = false
    const place = { edit: 'first-field', 'ask-delete': 'confirm-cancel', 'cancel-delete': 'delete' }[kind]
    moveFocus(place ?? 'change')
  }

  function type(category, draft) {
    entryFor(category.id).draft = draft
  }

  async function refresh(task) {
    try {
      const answer = await openSpending(task.session.csrf_token)
      if (isCurrent(task)) {
        page.value = answer
        newest.value = answer.month
      }
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) expired(error)
      else {
        page.value = null
        loadFailed.value = true
      }
    }
  }

  // True while a form is open, so the month can't change under what someone is typing.
  const typing = () => [...entries.values()].some((entry) => entry.draft)

  // Resolves to true when the chosen month is now shown, false when the old one stays.
  async function choose(month) {
    if (running.value || !page.value || typing() || month === page.value.month) return false
    const task = start('month')
    if (!task) return false
    monthError.value = ''
    try {
      const answer = await readMonth(month)
      if (!isCurrent(task)) return false
      page.value = answer
      entries.clear()
      return true
    } catch (error) {
      if (!isCurrent(task)) return false
      if (error.status === 401) expired(error)
      else monthError.value = "We couldn't open that month. The month shown hasn't changed."
      return false
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  async function save(category) {
    const entry = entryFor(category.id)
    if (running.value || !page.value || !entry.draft) return
    const moveFocus = focusAfter(category)
    entry.error = entry.field = entry.reason = entry.status = ''
    const submitted = { amount: entry.draft.amount, description: entry.draft.description }
    const typed = JSON.stringify(submitted)
    const task = start('save')
    if (!task) return
    const month = page.value.month
    try {
      const answer = await saveTotal(month, category.id, submitted, task.session.csrf_token)
      if (!isCurrent(task)) return
      page.value = answer
      if (typed === JSON.stringify(entry.draft)) entry.draft = null
      entry.status = 'Saved.'
      moveFocus('change')
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) {
        expired(error)
        return
      }
      const code = error.serverMessage
      if (error.status === 422 && Object.hasOwn(fieldErrors, code)) {
        const [field, reason] = fieldErrors[code]
        entry.field = field
        entry.reason = reason
        entry.error = 'Nothing was saved. Fix the field marked below.'
        moveFocus('field-error')
        return
      }
      // Messages never repeat a name, amount or description.
      if (error.status === 404) {
        await refresh(task)
        if (!isCurrent(task)) return
        entry.error = "Nothing was saved, because the month or category changed. What you typed is still here."
      } else {
        entry.error = "This total wasn't saved this time. What you typed is still here."
      }
      moveFocus('error')
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  async function remove(category) {
    const entry = entryFor(category.id)
    if (running.value || !page.value || !entry.confirming) return
    const moveFocus = focusAfter(category)
    entry.error = entry.field = entry.reason = entry.status = ''
    const task = start('delete')
    if (!task) return
    try {
      const answer = await deleteTotal(page.value.month, category.id, task.session.csrf_token)
      if (!isCurrent(task)) return
      page.value = answer
      entry.confirming = false
      entry.status = `Deleted the total for ${withoutControls(category.name)}, ${monthName(answer.month)}.`
      moveFocus('change')
    } catch (error) {
      if (!isCurrent(task)) return
      if (error.status === 401) {
        expired(error)
        return
      }
      entry.confirming = false
      // Messages never repeat a name or amount.
      if (error.status === 404) {
        await refresh(task)
        if (!isCurrent(task)) return
        entry.error = 'Nothing was deleted, because the month or category changed.'
      } else {
        entry.error = "This total wasn't deleted this time. It is still saved."
      }
      moveFocus('error')
    } finally {
      if (isCurrent(task)) running.value = ''
    }
  }

  return { page, running, loadFailed, monthError, newest, typing, entryFor, load, choose, action, type, save, remove }
}
