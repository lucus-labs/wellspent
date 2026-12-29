import { computed, nextTick, onBeforeUnmount, reactive, shallowRef } from 'vue'
import { describeAdult, startRemoved } from './naming.js'
import {
  addSecondAdult, loadProfile, removeSecondAdult, saveFirstAdult, saveSecondAdult, splitDate, toDetails,
} from './profile.js'

// The API sends one of these codes when it refuses a detail.
const REFUSALS = {
  birth_date_not_real: ['birthDate', 'Enter a real date. Use four digits for the year.'],
  birth_date_in_future: ['birthDate', "The birth date can't be later than today in Alberta."],
  name_too_long: ['name', 'Use 100 characters or fewer.'],
  name_not_accepted: ['name', "This name has a character Wellspent can't save. Try typing it instead of pasting it."],
}
const PARTLY_FILLED = ['birthDate', 'Enter the day, month and year, or leave all three blank.']
const STILL_WORKING = 'Wellspent is still working on something else. Try again in a moment.'
const ADDED_SINCE = 'Someone has since added another adult.'
const TYPED_SINCE = "What you've typed since then hasn't been saved."

// "error" shows at the top of the form, and "removal" in the question about removing them.
// "compare" is for when the page can't tell if a save worked. While what's saved is known,
// the form then shows it, and says to compare.
const noErrors = () => ({ error: '', name: '', birthDate: '', removal: '', compare: false })

// What's typed is kept here, so it can be compared with what was sent.
function newForm(adult) {
  const { name, birth_date: birthDate } = adult ?? {}
  return {
    id: adult ? adult.id : crypto.randomUUID(),
    adding: !adult,
    entered: { name: name ?? '', ...splitDate(birthDate) },
  }
}

// What the page says when a save didn't work, then when it can't tell. "found" is what it saw
// when it loaded the profile again. An error never has a name in it.
const SAVING = {
  first: {
    refused: "Fix the owner's detail marked below.",
    failed: "The owner's details weren't saved this time.",
    unknown: "we can't tell if the owner's details were saved.",
  },
  second: {
    refused: "Fix the other adult's detail marked below.",
    failed: "The other adult's details weren't saved this time.",
    unknown: "we can't tell if the other adult's details were saved.",
  },
  adding: {
    refused: "Fix the detail marked below for the adult you're adding.",
    failed: "The adult you're adding wasn't saved this time.",
    unknown: "we can't tell if the adult you're adding was saved.",
    found: "They weren't in the profile when we checked.",
  },
}
const REMOVING = {
  failed: "The other adult wasn't removed this time.",
  unknown: "we can't tell if the other adult was removed.",
  found: 'They were still in the profile when we checked.',
}

const wasRefused = (error) => error.status >= 400 && error.status < 500
// Another 404 can come from an API that's being updated.
const saysTheyHaveGone = (error) => error.status === 404 && error.serverMessage === 'second_adult_not_found'

function refusal(messages, [field, reason]) {
  return { error: `Nothing was saved this time. ${messages.refused}`, [field]: reason }
}

function failure({ failed, unknown, found }, error, loaded) {
  if (error.status === 403) return `${failed} Copy anything you want to keep, refresh the page and try again.`
  if (wasRefused(error)) return failed
  const cannotTell = `Something went wrong, and ${unknown}`
  return found && loaded?.answer ? `${cannotTell} ${found}` : cannotTell
}

// Loads and changes both adults, one request at a time, so an older answer can't replace a
// newer one. An adult is 'first' or 'second'. It calls showMessage with one of them when
// there's something new to read in their part of the page, and with 'part' or 'message' if
// the focus may move there.
export function useHouseholdProfile({ csrfToken, sessionEnded, showMessage }) {
  // The latest answer. It still says what to call each adult after a load fails.
  const known = shallowRef(null)
  const upToDate = shallowRef(false)
  // The same answer, or null when what's saved isn't known.
  const profile = computed(() => (upToDate.value ? known.value : null))
  const loadFailed = shallowRef(false)
  // 'profile' while loading it, or the adult being changed.
  const running = shallowRef('')
  // Null while an adult's details are only shown. Answers never replace what's typed.
  const forms = reactive({ first: null, second: null })
  const askingToRemove = shallowRef(false)
  const results = reactive({
    first: { status: '', ...noErrors() },
    second: { status: '', ...noErrors() },
  })
  const someoneElseAdded = computed(
    () => !running.value && Boolean(forms.second?.adding && profile.value?.second_adult),
  )
  // Set once the page has closed or the session has ended. Nothing is sent or shown after that.
  let over = false
  onBeforeUnmount(() => { over = true })

  function clearStatuses() {
    results.first.status = ''
    results.second.status = ''
  }

  // Says whether something can start now. If it can't, a press in the other adult's part
  // says why, and the status there already says what's happening in its own.
  function start(adult) {
    if (over) return false
    if (running.value) {
      if (adult && running.value !== adult) {
        results[adult].status = STILL_WORKING
        showMessage(adult)
      }
      return false
    }
    clearStatuses()
    if (adult) Object.assign(results[adult], noErrors())
    return true
  }

  // "notice" says that someone else removed the second adult. It shows beside any result.
  function finish(adult, result, { focusOn, notice } = {}) {
    running.value = ''
    clearStatuses()
    Object.assign(results[adult], result)
    if (notice) results.second.status = notice
    showMessage(adult, focusOn)
  }

  // Returns the answer or the error, or null if it no longer matters.
  async function outcome(request) {
    let result
    try {
      result = { answer: await request }
    } catch (error) {
      result = { error }
    }
    if (over) return null
    if (result.error?.status !== 401) return result
    over = true
    clearStatuses()
    sessionEnded(result.error)
    return null
  }

  // Sends a change, and returns its answer, or its error with the profile loaded after it.
  // Returns null if it no longer matters.
  async function sendChange(request) {
    const changed = await outcome(request)
    if (!changed?.error) return changed
    const { error } = changed
    if (wasRefused(error) && error.status !== 404 && error.status !== 409) return changed
    // The profile may not be what the page shows. Loading it is part of the same change, so
    // the buttons stay dimmed until that ends too.
    const loaded = await outcome(loadProfile())
    return loaded && { error, loaded }
  }

  // The form keeps what's typed, but with a new id, so it can't bring that adult back.
  function turnIntoAddForm(doing) {
    Object.assign(forms.second, { id: crypto.randomUUID(), adding: true })
    const error = `The other adult you were ${doing} has been removed. The details below won't be saved unless you add them.`
    Object.assign(results.second, { ...noErrors(), error })
  }

  // They were added after all, so the form changes them now. An error from before still says
  // what happened, but not that they're being added, or weren't there.
  function turnIntoEditForm() {
    forms.second.adding = false
    const { adding, second } = SAVING
    let { error } = results.second
    for (const kind of ['refused', 'failed', 'unknown']) error = error.replace(adding[kind], second[kind])
    results.second.error = error.replace(` ${adding.found}`, '')
  }

  // Shows an answer. If the second adult has gone, and you didn't remove them, it returns
  // "gone" if their form was open, or else a "notice" to show.
  function show(answer, doing = 'changing') {
    const before = known.value
    known.value = answer
    upToDate.value = true
    loadFailed.value = false
    const form = forms.second
    const now = answer.second_adult
    if (form) {
      if (form.id === now?.id) {
        if (form.adding) turnIntoEditForm()
      } else if (!form.adding) {
        turnIntoAddForm(doing)
        return { gone: true }
      }
      return {}
    }
    if (!before?.second_adult || before.second_adult.id === now?.id) return {}
    askingToRemove.value = false
    Object.assign(results.second, noErrors())
    const removed = `${startRemoved(before)} has been removed from this profile.`
    return { notice: now ? `${removed} ${ADDED_SINCE}` : removed }
  }

  function showLoaded({ answer }) {
    if (answer) return show(answer)
    upToDate.value = false
    loadFailed.value = true
    return {}
  }

  // For when the page already knows they've gone, so show() has nothing to say about it.
  function forgetSecondAdult() {
    known.value = { ...known.value, second_adult: null }
  }

  async function load() {
    if (!start()) return
    running.value = 'profile'
    loadFailed.value = false
    const loaded = await outcome(loadProfile())
    if (!loaded) return
    const { gone, notice } = showLoaded(loaded)
    running.value = ''
    clearStatuses()
    if (notice) results.second.status = notice
    if (gone || notice) showMessage('second')
  }

  function send(adult, details) {
    if (adult === 'first') return saveFirstAdult(details, csrfToken())
    const { id, adding } = forms.second
    return (adding ? addSecondAdult : saveSecondAdult)(id, details, csrfToken())
  }

  async function save(adult) {
    if (!start(adult)) return
    running.value = adult
    const form = forms[adult]
    const { adding } = form
    // This can change once the answer comes.
    const messages = () => SAVING[form.adding ? 'adding' : adult]
    const sent = { ...form.entered }
    const details = toDetails(sent)
    // Old messages leave the page first, so a screen reader reads out a repeated one.
    await nextTick()
    if (over) return
    if (!details) {
      finish(adult, refusal(messages(), PARTLY_FILLED))
      return
    }

    results[adult].status = adding ? 'Adding another adult…' : `Saving details for ${describeAdult(adult, known.value).label}…`
    const changed = await sendChange(send(adult, details))
    if (!changed) return
    const { answer, error, loaded } = changed
    if (error?.status === 422 && Object.hasOwn(REFUSALS, error.serverMessage)) {
      finish(adult, refusal(messages(), REFUSALS[error.serverMessage]))
      return
    }

    let gone = false
    let notice
    if (answer) {
      // They were added, so if the answer doesn't have them, they've gone since.
      form.adding = false
      ;({ gone, notice } = show(answer, adding ? 'adding' : 'changing'))
    } else if (loaded) {
      ;({ gone, notice } = showLoaded(loaded))
      if (!loaded.answer && adult === 'second' && !adding && saysTheyHaveGone(error)) {
        forgetSecondAdult()
        turnIntoAddForm('changing')
        gone = true
      }
    }
    if (gone && adult === 'second') {
      finish('second', {}, { focusOn: 'message' })
    } else if (answer) {
      const { label, start: subject } = describeAdult(adult, answer)
      const done = adding ? `${subject} was added.` : `The details for ${label} were saved.`
      // Fields still work while a save runs, so closing the form could lose something.
      const typedSince = Object.keys(sent).some((field) => form.entered[field] !== sent[field])
      if (!typedSince) forms[adult] = null
      finish(adult, { status: typedSince ? `${done} ${TYPED_SINCE}` : done }, { focusOn: typedSince ? undefined : 'part', notice })
    } else {
      finish(adult, { error: failure(messages(), error, loaded), compare: !wasRefused(error) }, { notice })
    }
  }

  async function remove() {
    if (!start('second')) return
    running.value = 'second'
    const { id } = known.value.second_adult
    // As in the question, even if someone changed it since.
    const { withRole } = describeAdult('second', known.value)
    const subject = startRemoved(known.value)
    await nextTick()
    if (over) return

    results.second.status = `Removing ${withRole}…`
    const changed = await sendChange(removeSecondAdult(id, csrfToken()))
    if (!changed) return
    const { answer, error, loaded } = changed
    const latest = answer ?? loaded?.answer
    if (!latest || latest.second_adult?.id === id) {
      if (loaded) showLoaded(loaded)
      finish('second', { removal: failure(REMOVING, error, loaded) })
      return
    }
    askingToRemove.value = false
    forgetSecondAdult()
    show(latest)
    const removed = `${subject} was removed.`
    finish('second', { status: latest.second_adult ? `${removed} ${ADDED_SINCE}` : removed }, { focusOn: 'part' })
  }

  // The form's fields call this with what changed.
  function enter(adult, change) {
    Object.assign(forms[adult].entered, change)
  }

  // These return true if they opened or closed a form, or the question.
  function edit(adult) {
    if (!start(adult)) return false
    forms[adult] = newForm(adult === 'first' ? profile.value : profile.value.second_adult)
    return true
  }

  function startAdding() {
    if (!start('second')) return false
    forms.second = newForm(null)
    return true
  }

  function cancel(adult) {
    if (!start(adult)) return false
    forms[adult] = null
    return true
  }

  function askToRemove() {
    if (!start('second')) return false
    askingToRemove.value = true
    return true
  }

  function cancelRemoving() {
    if (!start('second')) return false
    askingToRemove.value = false
    return true
  }

  return {
    known, profile, loadFailed, running, forms, askingToRemove, results, someoneElseAdded,
    load, enter, edit, startAdding, cancel, save, askToRemove, cancelRemoving, remove,
  }
}
