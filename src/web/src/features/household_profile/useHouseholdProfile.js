import { computed, nextTick, onBeforeUnmount, reactive, shallowRef } from 'vue'
import {
  addSecondAdult, loadProfile, saveFirstAdult, saveSecondAdult, toDetails,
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

const noErrors = () => ({ error: '', name: '', birthDate: '' })
const emptyForm = () => ({ id: crypto.randomUUID(), adding: true, details: { name: null, birth_date: null } })
const formFor = (adult) => adult && { id: adult.id, adding: false, details: adult }

function refusal(adult, [field, reason]) {
  return {
    error: `Nothing was saved this time. Fix the ${adult} adult's detail marked below.`,
    [field]: reason,
  }
}

const wasRefused = (error) => error.status >= 400 && error.status < 500

function failure(adult, error, loaded) {
  const notSaved = `The ${adult} adult's details weren't saved this time.`
  if (error.status === 403) return `${notSaved} Copy anything you want to keep, refresh the page and try again.`
  if (wasRefused(error)) return notSaved
  const cannotTell = `Something went wrong, and we can't tell if the ${adult} adult's details were saved.`
  return loaded ? `${cannotTell} Check What's saved before you try again.` : cannotTell
}

// Loads and saves both adults, one request at a time, so an older answer can't replace a
// newer one. An adult is 'first' or 'second'. It calls showMessage with one of them when
// there's something new to read in their part of the page.
export function useHouseholdProfile({ csrfToken, sessionEnded, showMessage }) {
  // The latest answer, or null when what's saved isn't known.
  const profile = shallowRef(null)
  const loadFailed = shallowRef(false)
  // 'profile' while loading it, or the adult being saved.
  const running = shallowRef('')
  // What each form starts with. Answers never replace it, so nothing typed is lost.
  const firstForm = shallowRef(null)
  const secondForm = shallowRef(null)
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

  function finish(adult, result) {
    running.value = ''
    clearStatuses()
    Object.assign(results[adult], result)
    showMessage(adult)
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

  function show(answer) {
    profile.value = answer
    loadFailed.value = false
    firstForm.value ??= answer
    const adult = answer.second_adult
    if (!secondForm.value) {
      secondForm.value = formFor(adult)
    } else if (secondForm.value.adding && secondForm.value.id === adult?.id) {
      secondForm.value = { ...secondForm.value, adding: false }
    }
  }

  function showLoaded({ answer }) {
    if (answer) {
      show(answer)
    } else {
      profile.value = null
      loadFailed.value = true
    }
  }

  async function load() {
    if (!start()) return
    running.value = 'profile'
    loadFailed.value = false
    const loaded = await outcome(loadProfile())
    if (!loaded) return
    showLoaded(loaded)
    running.value = ''
    clearStatuses()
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
    const saved = await outcome(send(adult, details))
    if (!saved) return
    const { answer, error } = saved
    if (answer) {
      show(answer)
      finish(adult, { status: adding ? 'The second adult was added.' : `The ${adult} adult's details were saved.` })
      return
    }
    if (error.status === 422 && Object.hasOwn(REFUSALS, error.serverMessage)) {
      finish(adult, refusal(adult, REFUSALS[error.serverMessage]))
      return
    }

    // The profile may not be what the page shows. Loading it is part of the same change, so
    // the buttons stay dimmed until that ends too.
    let loaded = null
    if (!wasRefused(error) || error.status === 404 || error.status === 409) {
      loaded = await outcome(loadProfile())
      if (!loaded) return
      showLoaded(loaded)
    }
    finish(adult, { error: failure(adult, error, Boolean(loaded?.answer)) })
  }

  // These two return true if they opened or closed the form.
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

  return {
    profile, loadFailed, running, firstForm, secondForm, results, someoneElseAdded,
    load, save, startAdding, cancelAdding,
  }
}
