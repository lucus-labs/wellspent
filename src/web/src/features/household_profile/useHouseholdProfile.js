import { computed, nextTick, onBeforeUnmount, reactive, shallowRef } from 'vue'
import {
  addSecondAdult, loadProfile, removeSecondAdult, saveFirstAdult, saveSecondAdult, toDetails,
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

const SOMEONE_REMOVED_THEM = "The second adult you had open has been removed. The details below won't be saved unless you add them."

// "error" shows at the top of the form, and "removal" in the question about removing them.
const noErrors = () => ({ error: '', name: '', birthDate: '', removal: '' })
// The key stays the same when the id changes, so what's typed stays too.
const newForm = (form) => ({ key: Symbol('form'), ...form })
const emptyForm = () => newForm({ id: crypto.randomUUID(), adding: true, details: { name: null, birth_date: null } })
const formFor = (adult) => adult && newForm({ id: adult.id, adding: false, savedName: adult.name, details: adult })

// What the page says when a change didn't work, then when it can't tell.
const savingFailed = (adult) => [`The ${adult} adult's details weren't saved this time.`, `the ${adult} adult's details were saved`]
const REMOVING_FAILED = ["The second adult wasn't removed this time.", 'the second adult was removed']

function refusal(adult, [field, reason]) {
  return {
    error: `Nothing was saved this time. Fix the ${adult} adult's detail marked below.`,
    [field]: reason,
  }
}

const wasRefused = (error) => error.status >= 400 && error.status < 500
// Another 404 can come from an API that's being updated.
const saysTheyHaveGone = (error) => error.status === 404 && error.serverMessage === 'second_adult_not_found'

function failure([notDone, done], error, loaded) {
  if (error.status === 403) return `${notDone} Copy anything you want to keep, refresh the page and try again.`
  if (wasRefused(error)) return notDone
  const cannotTell = `Something went wrong, and we can't tell if ${done}.`
  return loaded?.answer ? `${cannotTell} Check What's saved before you try again.` : cannotTell
}

// Loads and changes both adults, one request at a time, so an older answer can't replace a
// newer one. An adult is 'first' or 'second'. It calls showMessage with one of them when
// there's something new to read in their part of the page, and with 'heading' or 'message'
// if the focus moves there.
export function useHouseholdProfile({ csrfToken, sessionEnded, showMessage }) {
  // The latest answer, or null when what's saved isn't known.
  const profile = shallowRef(null)
  const loadFailed = shallowRef(false)
  // 'profile' while loading it, or the adult being changed.
  const running = shallowRef('')
  // What each form starts with. Answers never replace it, so nothing typed is lost.
  const firstForm = shallowRef(null)
  const secondForm = shallowRef(null)
  const askingToRemove = shallowRef(false)
  const results = reactive({
    first: { status: '', ...noErrors() },
    second: { status: '', ...noErrors() },
  })
  const someoneElseAdded = computed(
    () => !running.value && Boolean(secondForm.value?.adding && profile.value?.second_adult),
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

  function finish(adult, result, focusOn) {
    running.value = ''
    clearStatuses()
    Object.assign(results[adult], result)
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
  function turnIntoAddForm() {
    secondForm.value = { ...secondForm.value, id: crypto.randomUUID(), adding: true }
    askingToRemove.value = false
    Object.assign(results.second, { ...noErrors(), error: SOMEONE_REMOVED_THEM })
  }

  // Returns true if the adult that the second form is for has gone.
  function show(answer) {
    profile.value = answer
    loadFailed.value = false
    firstForm.value ??= answer
    const form = secondForm.value
    const adult = answer.second_adult
    if (!form) {
      secondForm.value = formFor(adult)
    } else if (form.id === adult?.id) {
      secondForm.value = { ...form, adding: false, savedName: adult.name }
    } else if (!form.adding) {
      turnIntoAddForm()
      return true
    }
    return false
  }

  function showLoaded({ answer }) {
    if (answer) return show(answer)
    profile.value = null
    loadFailed.value = true
    return false
  }

  async function load() {
    if (!start()) return
    running.value = 'profile'
    loadFailed.value = false
    const loaded = await outcome(loadProfile())
    if (!loaded) return
    const gone = showLoaded(loaded)
    running.value = ''
    clearStatuses()
    if (gone) showMessage('second')
  }

  function send(adult, details) {
    if (adult === 'first') return saveFirstAdult(details, csrfToken())
    const { id, adding } = secondForm.value
    return (adding ? addSecondAdult : saveSecondAdult)(id, details, csrfToken())
  }

  async function save(adult, entered) {
    if (!start(adult)) return
    running.value = adult
    const adding = adult === 'second' && secondForm.value.adding
    const details = toDetails(entered)
    // Old messages leave the page first, so a screen reader reads out a repeated one.
    await nextTick()
    if (over) return
    if (!details) {
      finish(adult, refusal(adult, PARTLY_FILLED))
      return
    }

    results[adult].status = `${adding ? 'Adding' : 'Saving'} the ${adult} adult…`
    const changed = await sendChange(send(adult, details))
    if (!changed) return
    const { answer, error, loaded } = changed
    if (error?.status === 422 && Object.hasOwn(REFUSALS, error.serverMessage)) {
      finish(adult, refusal(adult, REFUSALS[error.serverMessage]))
      return
    }

    let gone = false
    if (answer) {
      // They were added, so if the answer doesn't have them, they've gone since.
      if (adding) secondForm.value = { ...secondForm.value, adding: false }
      gone = show(answer)
    } else if (loaded) {
      gone = showLoaded(loaded)
      if (!loaded.answer && adult === 'second' && !adding && saysTheyHaveGone(error)) {
        turnIntoAddForm()
        gone = true
      }
    }
    if (gone && adult === 'second') {
      // The focus leaves the form, so holding Enter can't add them again.
      finish('second', {}, 'message')
    } else if (answer) {
      finish(adult, { status: adding ? 'The second adult was added.' : `The ${adult} adult's details were saved.` })
    } else {
      finish(adult, { error: failure(savingFailed(adult), error, loaded) })
    }
  }

  async function remove() {
    if (!start('second')) return
    running.value = 'second'
    const { id } = secondForm.value
    await nextTick()
    if (over) return

    results.second.status = 'Removing the second adult…'
    const changed = await sendChange(removeSecondAdult(id, csrfToken()))
    if (!changed) return
    const { answer, error, loaded } = changed
    const latest = answer ?? loaded?.answer
    if (!latest || latest.second_adult?.id === id) {
      if (loaded) showLoaded(loaded)
      finish('second', { removal: failure(REMOVING_FAILED, error, loaded) })
      return
    }
    askingToRemove.value = false
    secondForm.value = null
    show(latest)
    finish('second', {
      status: latest.second_adult
        ? 'The second adult you chose was removed. Someone has since added a second adult.'
        : 'The second adult was removed.',
    }, 'heading')
  }

  // These return true if they opened or closed the form, or the question.
  function startAdding() {
    if (!start('second')) return false
    secondForm.value = emptyForm()
    return true
  }

  function cancelAdding() {
    if (!start('second')) return false
    secondForm.value = formFor(profile.value?.second_adult ?? null)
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
    profile, loadFailed, running, firstForm, secondForm, askingToRemove, results, someoneElseAdded,
    load, save, startAdding, cancelAdding, askToRemove, cancelRemoving, remove,
  }
}
