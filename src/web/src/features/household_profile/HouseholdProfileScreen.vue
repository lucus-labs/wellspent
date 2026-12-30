<script setup>
import { computed, nextTick, onMounted, useTemplateRef, watch } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { describeAdult, missingDetails } from './naming.js'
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
const parts = { first: useTemplateRef('firstPart'), second: useTemplateRef('secondPart') }
const cards = { first: useTemplateRef('firstCard'), second: useTemplateRef('secondCard') }
const statusAreas = { first: useTemplateRef('firstStatus'), second: useTemplateRef('secondStatus') }

const missing = computed(() => (profile.value ? missingDetails(profile.value) : []))
const dimmed = computed(() => (running.value ? 'true' : undefined))
// Without the profile, only what was already open stays on the page.
const showsFirst = computed(() => Boolean(profile.value || forms.first))
const showsSecond = computed(() => Boolean(profile.value?.second_adult || forms.second || askingToRemove.value))

function focusNearest(adult) {
  const place = cards[adult].value ?? (adult === 'second' ? addButton.value?.$el : null) ?? heading.value
  place?.focus()
}

// Someone who saves from a field near the top may not have the message on screen. The focus
// moves to a refused detail, or to where "focusOn" says: the 'message', or the 'part' of the
// page it's about. It never leaves something else that someone has moved to.
async function showMessage(adult, focusOn) {
  const focused = document.activeElement
  const part = parts[adult].value
  // Safari doesn't focus a button that's clicked, so the focus can be on something around it.
  const mayFocus = part.contains(focused) || focused.contains(part)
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
  const adult = Object.keys(parts).find((name) => parts[name].value?.contains(focused))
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
    class="mt-8 flex max-w-2xl flex-col gap-5"
    aria-labelledby="household-profile-title"
    @keydown.enter="ignoreHeldEnter"
    @click.capture="ignoreSecondClick"
  >
    <div class="flex flex-col gap-2">
      <h2 id="household-profile-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Household profile</h2>
      <p>Anyone with an account in your household can see and change this profile. The Owner badge doesn't change that.</p>
      <p>Wellspent is only for households in Alberta for now.</p>
      <p>A complete profile isn't a retirement projection or a finished plan.</p>
      <!-- Always here, because a screen reader may miss a status area that's just been added. -->
      <p role="status">{{ running === 'profile' ? 'Loading…' : '' }}</p>
    </div>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>We couldn't load the saved profile.</AlertDescription>
      <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="tryAgain">Try again</Button>
    </Alert>
    <div v-if="profile" class="flex min-w-0 flex-col gap-1">
      <p class="font-medium">{{ missing.length ? 'This profile is incomplete.' : 'This profile is complete.' }}</p>
      <p v-for="sentence in missing" :key="sentence" class="break-words"><NamedText :text="sentence" /></p>
    </div>
    <!-- Each status area is always here, for the same reason, whatever opens or closes above it.
         The negative margin takes back the gap around a part with nothing to show. -->
    <template v-if="known">
      <div ref="firstPart" :class="{ '-mt-5': !showsFirst && !results.first.status }">
        <PersonCard
          v-if="showsFirst"
          ref="firstCard"
          adult="first"
          :who="describeAdult('first', known)"
          :details="profile"
          :form="forms.first"
          :results="results.first"
          :running="Boolean(running)"
          @edit="change('first', edit('first'), 'name')"
          @enter="enter('first', $event)"
          @save="save('first')"
          @cancel="change('first', cancel('first'))"
        />
        <p ref="firstStatus" class="scroll-my-4 break-words" :class="{ 'mt-3': results.first.status }" role="status"><NamedText :text="results.first.status" /></p>
      </div>
      <div ref="secondPart" :class="{ '-mt-5': !showsSecond && !profile && !results.second.status }">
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
          @edit="change('second', edit('second'), 'name')"
          @enter="enter('second', $event)"
          @save="save('second')"
          @cancel="change('second', cancel('second'))"
          @ask="change('second', askToRemove())"
          @keep="change('second', cancelRemoving(), 'remove')"
          @remove="remove"
        />
        <!-- Nobody can be added while the page can't tell if someone already was. -->
        <div v-else-if="profile" class="flex flex-col items-start gap-3">
          <p>If you're planning with someone, you can add them here. Adding someone here doesn't give them an account to sign in with.</p>
          <Button ref="addButton" class="aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="change('second', startAdding())">Add another adult</Button>
        </div>
        <p ref="secondStatus" class="scroll-my-4 break-words" :class="{ 'mt-3': results.second.status }" role="status"><NamedText :text="results.second.status" /></p>
      </div>
    </template>
  </section>
</template>
