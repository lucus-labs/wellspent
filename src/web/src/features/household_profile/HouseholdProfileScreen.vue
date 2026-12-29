<script setup>
import { computed, nextTick, onMounted, useTemplateRef, watch } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import HouseholdProfileForm from './HouseholdProfileForm.vue'
import SavedProfile from './SavedProfile.vue'
import { useHouseholdProfile } from './useHouseholdProfile.js'

const props = defineProps({
  session: { type: Object, required: true },
})
const emit = defineEmits(['session-error'])

const {
  profile, loadFailed, running, firstForm, secondForm, results, someoneElseAdded,
  load, save, startAdding, cancelAdding,
} = useHouseholdProfile({
  csrfToken: () => props.session.csrf_token,
  sessionEnded: (error) => emit('session-error', error),
  showMessage,
})

const heading = useTemplateRef('heading')
const secondPart = useTemplateRef('secondPart')
const secondHeading = useTemplateRef('secondHeading')
const forms = { first: useTemplateRef('firstAdultForm'), second: useTemplateRef('secondAdultForm') }
const statusAreas = { first: useTemplateRef('firstStatus'), second: useTemplateRef('secondStatus') }
const dimmed = computed(() => (running.value ? 'true' : undefined))

// Someone who saves from a field near the top may not have the message on screen.
async function showMessage(adult) {
  await nextTick()
  if (results[adult].status) statusAreas[adult].value?.scrollIntoView({ block: 'nearest' })
  else forms[adult].value?.showError()
}

// An answer can take away the button that has the focus, such as Cancel once the second
// adult is added. This runs before the page changes, so it can see where the focus was.
watch([profile, secondForm], async () => {
  const focused = document.activeElement
  const inSecondPart = secondPart.value?.contains(focused)
  await nextTick()
  if (focused.isConnected) return
  const nearest = inSecondPart ? secondHeading : heading
  nearest.value?.focus({ preventScroll: true })
})

function tryAgain() {
  if (running.value) return
  // The button is about to go, so keep the keyboard's place on the page.
  heading.value.focus()
  load()
}

async function openOrClose(change) {
  if (!change()) return
  await nextTick()
  secondHeading.value?.focus()
}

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
              :key="secondForm.id"
              ref="secondAdultForm"
              adult="second"
              :details="secondForm.details"
              :errors="results.second"
              :running="Boolean(running)"
              :adding="secondForm.adding"
              :someone-else-added="someoneElseAdded"
              @save="save('second', $event)"
              @cancel="openOrClose(cancelAdding)"
            />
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
