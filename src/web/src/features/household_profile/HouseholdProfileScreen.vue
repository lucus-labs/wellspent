<script setup>
import { computed, nextTick, onMounted, useTemplateRef, watch } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import HouseholdProfileForm from './HouseholdProfileForm.vue'
import RemoveSecondAdult from './RemoveSecondAdult.vue'
import SavedProfile from './SavedProfile.vue'
import { useHouseholdProfile } from './useHouseholdProfile.js'

const props = defineProps({
  session: { type: Object, required: true },
})
const emit = defineEmits(['session-error'])

const {
  profile, loadFailed, running, firstForm, secondForm, askingToRemove, results, someoneElseAdded,
  load, save, startAdding, cancelAdding, askToRemove, cancelRemoving, remove,
} = useHouseholdProfile({
  csrfToken: () => props.session.csrf_token,
  sessionEnded: (error) => emit('session-error', error),
  showMessage,
})

const heading = useTemplateRef('heading')
const secondPart = useTemplateRef('secondPart')
const secondHeading = useTemplateRef('secondHeading')
const forms = { first: useTemplateRef('firstAdultForm'), second: useTemplateRef('secondAdultForm') }
const removal = useTemplateRef('removal')
const statusAreas = { first: useTemplateRef('firstStatus'), second: useTemplateRef('secondStatus') }
const dimmed = computed(() => (running.value ? 'true' : undefined))

// Someone who saves from a field near the top may not have the message on screen.
// The focus moves only if it's told where: to the second adult's 'heading' or 'message'.
async function showMessage(adult, focusOn) {
  await nextTick()
  if (focusOn === 'heading') secondHeading.value?.focus()
  if (results[adult].status) statusAreas[adult].value?.scrollIntoView({ block: 'nearest' })
  else if (results[adult].removal) removal.value?.showError()
  else forms[adult].value?.showError({ focus: focusOn === 'message' })
}

// An answer can take away what has the focus, such as Cancel once the second adult is added.
// So can clearing a message. This runs before the page changes, so it can see where the
// focus was.
watch([profile, secondForm, () => results.second.error], async () => {
  const focused = document.activeElement
  const inSecondPart = secondPart.value?.contains(focused)
  await nextTick()
  // Something else may have moved the focus already.
  if (focused.isConnected || document.activeElement !== document.body) return
  // An add form with an error here is for an adult who has just gone.
  if (inSecondPart && secondForm.value?.adding && results.second.error) {
    forms.second.value?.showError({ focus: true })
    return
  }
  const nearest = inSecondPart ? secondHeading : heading
  nearest.value?.focus({ preventScroll: true })
})

function tryAgain() {
  if (running.value) return
  // The button is about to go, so keep the keyboard's place on the page.
  heading.value.focus()
  load()
}

async function openOrClose(change, place = secondHeading) {
  if (!change()) return
  await nextTick()
  place.value?.focus()
}

const openOrCloseQuestion = (change) => openOrClose(change, removal)

onMounted(load)
</script>

<template>
  <section class="mt-8 flex max-w-2xl flex-col gap-5" aria-labelledby="household-profile-title">
    <div class="flex flex-col gap-2">
      <h2 id="household-profile-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Household profile</h2>
      <p>Anyone with an account in your household can see and change this profile.</p>
      <p>Wellspent is only for households in Alberta for now.</p>
      <p>A complete profile isn't a retirement projection or a finished plan.</p>
      <!-- Always here, because a screen reader may miss a status area that's just been added. -->
      <p role="status">{{ running === 'profile' ? 'Loading…' : '' }}</p>
    </div>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>We couldn't load the saved profile.</AlertDescription>
      <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="tryAgain">Try again</Button>
    </Alert>
    <SavedProfile v-if="profile" :profile="profile" />
    <template v-if="firstForm">
      <Card>
        <CardHeader>
          <CardTitle><h3 id="first-adult-title">First adult</h3></CardTitle>
        </CardHeader>
        <CardContent class="flex flex-col gap-4">
          <HouseholdProfileForm
            ref="firstAdultForm"
            adult="first"
            :details="firstForm"
            :errors="results.first"
            :running="Boolean(running)"
            @save="save('first', $event)"
          />
          <p ref="firstStatus" class="scroll-my-4" role="status">{{ results.first.status }}</p>
        </CardContent>
      </Card>
      <div ref="secondPart">
        <Card>
          <CardHeader>
            <CardTitle><h3 id="second-adult-title" ref="secondHeading" tabindex="-1" class="outline-none">Second adult</h3></CardTitle>
          </CardHeader>
          <CardContent class="flex flex-col gap-4">
            <p>Adding someone here doesn't give them an account to sign in with.</p>
            <HouseholdProfileForm
              v-if="secondForm"
              :key="secondForm.key"
              ref="secondAdultForm"
              adult="second"
              :details="secondForm.details"
              :errors="results.second"
              :running="Boolean(running)"
              :adding="secondForm.adding"
              :someone-else-added="someoneElseAdded"
              @save="save('second', $event)"
              @cancel="openOrClose(cancelAdding)"
            >
              <RemoveSecondAdult
                v-if="!secondForm.adding"
                ref="removal"
                :asking="askingToRemove"
                :name="secondForm.savedName"
                :error="results.second.removal"
                :running="Boolean(running)"
                @ask="openOrCloseQuestion(askToRemove)"
                @cancel="openOrCloseQuestion(cancelRemoving)"
                @remove="remove"
              />
            </HouseholdProfileForm>
            <!-- Nobody can be added while the page can't tell if someone already was. -->
            <template v-else-if="profile">
              <p>If you're planning with someone, you can add them here.</p>
              <Button class="self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="openOrClose(startAdding)">Add a second adult</Button>
            </template>
            <p ref="secondStatus" class="scroll-my-4" role="status">{{ results.second.status }}</p>
          </CardContent>
        </Card>
      </div>
    </template>
  </section>
</template>
