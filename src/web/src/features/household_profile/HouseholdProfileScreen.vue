<script setup>
import { computed, nextTick, onMounted, useTemplateRef, watch } from 'vue'
import { PencilIcon } from '@lucide/vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { describeAdult, missingDetails, withoutControls } from './naming.js'
import NamedText from './NamedText.vue'
import PersonCard from './PersonCard.vue'
import { useHouseholdProfile } from './useHouseholdProfile.js'

const props = defineProps({
  session: { type: Object, required: true },
})
const emit = defineEmits(['session-error'])

const {
  known, profile, loadFailed, running, forms, askingToRemove, results, someoneElseAdded,
  load, enter, edit, startAdding, cancel, save, askToRemove, cancelRemoving, remove,
} = useHouseholdProfile({
  csrfToken: () => props.session.csrf_token,
  sessionEnded: (error) => emit('session-error', error),
  showMessage,
})

const heading = useTemplateRef('heading')
const addButton = useTemplateRef('addButton')
const editButtons = {
  first: useTemplateRef('editFirstButton'),
  second: useTemplateRef('editSecondButton'),
}
const parts = { first: useTemplateRef('firstPart'), second: useTemplateRef('secondPart') }
const cards = { first: useTemplateRef('firstCard'), second: useTemplateRef('secondCard') }
const statusAreas = { first: useTemplateRef('firstStatus'), second: useTemplateRef('secondStatus') }

const missing = computed(() => (profile.value ? missingDetails(profile.value) : []))
const dimmed = computed(() => (running.value ? 'true' : undefined))
// Without the profile, only what was already open stays on the page.
const showsFirst = computed(() => Boolean(profile.value || forms.first))
const showsSecond = computed(() => Boolean(profile.value?.second_adult || forms.second || askingToRemove.value))

function focusNearest(adult) {
  const place = editButtons[adult].value?.$el
    ?? (adult === 'second' ? addButton.value?.$el : null)
    ?? cards[adult].value
    ?? heading.value
  place?.focus()
}

function actionForFocus(element) {
  return Object.keys(editButtons).find((adult) => editButtons[adult].value?.$el === element)
}

// Someone who saves from a field near the top may not have the message on screen. The focus
// moves to a refused detail, or to where "focusOn" says: the 'message', or the 'part' of the
// page it's about. It never leaves something else that someone has moved to.
async function showMessage(adult, focusOn) {
  const focused = document.activeElement
  const part = parts[adult].value
  // Safari doesn't focus a button that's clicked, so the focus can be on something around it.
  const mayFocus = part.contains(focused) || focused.contains(part) || actionForFocus(focused) === adult
  await nextTick()
  if (focusOn === 'part' && mayFocus) focusNearest(adult)
  if (results[adult].status) statusAreas[adult].value?.scrollIntoView({ block: 'nearest' })
  else cards[adult].value?.showError({ mayFocus, focusMessage: focusOn === 'message' })
}

// An answer can take away what has the focus, such as a question about someone who has gone.
// So can clearing a message. This runs before the page changes, so it can see where the
// focus was.
watch([
  profile, askingToRemove, () => forms.first, () => forms.second,
  () => results.first.error, () => results.second.error,
], async () => {
  const focused = document.activeElement
  const adult = Object.keys(parts).find((name) => parts[name].value?.contains(focused)) ?? actionForFocus(focused)
  await nextTick()
  // Something else may have moved the focus already.
  if (focused.isConnected || document.activeElement !== document.body) return
  if (!adult) {
    heading.value?.focus({ preventScroll: true })
    return
  }
  focusNearest(adult)
  if (results[adult].status) statusAreas[adult].value.scrollIntoView({ block: 'nearest' })
})

function tryAgain() {
  if (running.value) return
  // The button is about to go, so keep the keyboard's place on the page.
  heading.value.focus()
  load()
}

// Opens or closes a form, or the question, and takes the focus with it.
async function change(adult, done, place) {
  if (!done) return
  await nextTick()
  if (!place && profile.value && !forms[adult] && !askingToRemove.value && editButtons[adult].value) {
    editButtons[adult].value.$el.focus()
    return
  }
  if (cards[adult].value) cards[adult].value.focus(place)
  else focusNearest(adult)
}

// Holding Enter would press whatever gets the focus next, such as Edit, then Save, then Edit.
function ignoreHeldEnter(event) {
  if (event.repeat) event.preventDefault()
}

// The page moves after the first click of a double-click, so the second could press something
// else. This stops it, whatever ends up there.
function ignoreSecondClick(event) {
  if (event.detail < 2 || !event.target.closest('button')) return
  event.preventDefault()
  event.stopPropagation()
}

onMounted(load)
</script>

<template>
  <section
    class="flex min-w-0 flex-col gap-5"
    aria-labelledby="household-profile-title"
    @keydown.enter="ignoreHeldEnter"
    @click.capture="ignoreSecondClick"
  >
    <div class="grid min-w-0 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_294px]">
      <section class="min-w-0 border border-border bg-card" aria-label="Current household record">
        <div class="flex flex-col gap-3 border-b border-border p-5 sm:flex-row sm:items-center sm:justify-between">
          <div class="min-w-0">
            <h2 id="household-profile-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Household details</h2>
            <p class="mt-1 text-sm text-muted-foreground">Current household record</p>
          </div>
          <Badge
            v-if="profile"
            variant="outline"
            :class="missing.length ? 'w-fit border-warning/30 bg-warning/10 text-warning' : 'w-fit border-success/30 bg-success/10 text-success'"
          >{{ missing.length ? 'DETAILS NEEDED' : 'PROFILE COMPLETE' }}</Badge>
        </div>
        <div v-if="profile" class="flex min-w-0 flex-col gap-1 border-b border-border px-5 py-4">
          <p class="font-medium">{{ missing.length ? 'This profile is incomplete.' : 'This profile is complete.' }}</p>
          <p v-for="sentence in missing" :key="sentence" class="break-words text-sm text-muted-foreground"><NamedText :text="sentence" /></p>
        </div>
        <div class="flex min-w-0 flex-col gap-4 p-5">
          <p role="status" class="text-sm text-muted-foreground">{{ running === 'profile' ? 'Loading…' : '' }}</p>
          <Alert v-if="loadFailed" variant="destructive">
            <AlertDescription>We couldn't load the saved profile.</AlertDescription>
            <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="tryAgain">Try again</Button>
          </Alert>
          <!-- Each status area stays mounted so assistive technology can announce updates. -->
          <div v-if="known" class="grid min-w-0 gap-4 xl:grid-cols-2">
            <div ref="firstPart" class="min-w-0" data-adult-part="first">
              <PersonCard
                v-if="showsFirst"
                ref="firstCard"
                adult="first"
                :who="describeAdult('first', known)"
                :details="profile"
                :form="forms.first"
                :results="results.first"
                :running="Boolean(running)"
                @enter="enter('first', $event)"
                @save="save('first')"
                @cancel="change('first', cancel('first'))"
              />
              <p ref="firstStatus" class="scroll-my-4 break-words" :class="{ 'mt-3': results.first.status }" role="status"><NamedText :text="results.first.status" /></p>
            </div>
            <div ref="secondPart" class="min-w-0" :class="{ 'xl:col-span-2': !showsSecond }" data-adult-part="second">
              <PersonCard
                v-if="showsSecond"
                ref="secondCard"
                adult="second"
                :who="describeAdult('second', known)"
                :details="profile?.second_adult"
                :form="forms.second"
                :results="results.second"
                :running="Boolean(running)"
                :asking="askingToRemove"
                :someone-else-added="someoneElseAdded"
                @enter="enter('second', $event)"
                @save="save('second')"
                @cancel="change('second', cancel('second'))"
                @ask="change('second', askToRemove())"
                @keep="change('second', cancelRemoving(), 'remove')"
                @remove="remove"
              />
              <p ref="secondStatus" class="scroll-my-4 break-words" :class="{ 'mt-3': results.second.status }" role="status"><NamedText :text="results.second.status" /></p>
            </div>
          </div>
        </div>
        <div v-if="profile" class="flex min-w-0 flex-col gap-3 border-t border-border px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <p v-if="!showsSecond" class="min-w-0 max-w-prose flex-1 text-sm text-muted-foreground">If you're planning with someone, you can add them here. Adding someone here doesn't give them an account to sign in with.</p>
          <div data-profile-actions role="group" aria-label="Household record actions" class="flex shrink-0 flex-wrap gap-3">
            <div v-if="showsFirst && !forms.first" role="group" aria-label="Owner" class="inline-flex items-center gap-2">
              <span class="text-sm text-muted-foreground">Owner</span>
              <Button
                ref="editFirstButton"
                data-adult-action="edit-first"
                class="aria-disabled:opacity-50"
                variant="outline"
                type="button"
                :aria-label="withoutControls(`Edit details for ${describeAdult('first', known).label}`)"
                :aria-disabled="dimmed"
                @click="change('first', edit('first'), 'name')"
              ><PencilIcon data-icon="inline-start" aria-hidden="true" />Edit</Button>
            </div>
            <div v-if="showsSecond && !forms.second && !askingToRemove" role="group" aria-label="Other adult" class="inline-flex items-center gap-2">
              <span class="text-sm text-muted-foreground">Other adult</span>
              <Button
                ref="editSecondButton"
                data-adult-action="edit-second"
                class="aria-disabled:opacity-50"
                variant="outline"
                type="button"
                :aria-label="withoutControls(`Edit details for ${describeAdult('second', known).label}`)"
                :aria-disabled="dimmed"
                @click="change('second', edit('second'), 'name')"
              ><PencilIcon data-icon="inline-start" aria-hidden="true" />Edit</Button>
            </div>
            <Button
              v-if="!showsSecond"
              ref="addButton"
              class="aria-disabled:opacity-50"
              variant="outline"
              type="button"
              :aria-disabled="dimmed"
              @click="change('second', startAdding())"
            >Add another adult</Button>
          </div>
        </div>
      </section>
      <aside class="flex min-w-0 flex-col gap-4 border border-border bg-card p-5" aria-labelledby="profile-scope-title">
        <div>
          <p class="text-2xl font-bold tracking-tight">Alberta only</p>
        </div>
        <div class="h-px bg-border" aria-hidden="true"></div>
        <div class="flex flex-col gap-3">
          <h2 id="profile-scope-title" class="text-base font-semibold">What this means</h2>
          <p class="text-sm leading-relaxed text-muted-foreground">The current profile workflow supports Alberta households with one or two adults.</p>
          <p class="text-sm leading-relaxed text-muted-foreground">A complete profile isn't a retirement projection or a finished plan.</p>
          <p class="text-sm leading-relaxed text-muted-foreground">Anyone with an account in your household can see and change this profile. The Owner badge doesn't change that.</p>
        </div>
      </aside>
    </div>
  </section>
</template>
