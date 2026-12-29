<script setup>
import { nextTick, onMounted, shallowRef, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import HouseholdProfileForm from './HouseholdProfileForm.vue'
import { loadProfile } from './profile.js'
import SavedProfile from './SavedProfile.vue'

defineProps({
  session: { type: Object, required: true },
})
const emit = defineEmits(['session-error'])

const profile = shallowRef(null)
const loadFailed = shallowRef(false)
const status = shallowRef('')
const heading = useTemplateRef('heading')
const statusArea = useTemplateRef('statusArea')

async function load() {
  loadFailed.value = false
  status.value = 'Loading…'
  try {
    profile.value = await loadProfile()
  } catch (error) {
    loadFailed.value = true
    emit('session-error', error)
  } finally {
    status.value = ''
  }
}

function tryAgain() {
  // The button is about to go, so keep the keyboard's place on the page.
  heading.value.focus()
  load()
}

async function showSaved(saved) {
  profile.value = saved
  status.value = 'Saved.'
  // Someone who saves from a field near the top may not have the status area on screen.
  await nextTick()
  statusArea.value?.scrollIntoView({ block: 'nearest' })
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
    </div>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>We couldn't load the saved profile.</AlertDescription>
      <Button class="mt-2 justify-self-start" variant="outline" type="button" @click="tryAgain">Try again</Button>
    </Alert>
    <template v-if="profile">
      <SavedProfile :profile="profile" />
      <HouseholdProfileForm
        :profile="profile"
        :csrf-token="session.csrf_token"
        @save-started="status = ''"
        @saved="showSaved"
        @session-error="emit('session-error', $event)"
      />
    </template>
    <!-- Always here, because a screen reader may miss a status area that's just been added. -->
    <p ref="statusArea" class="scroll-my-4" role="status">{{ status }}</p>
  </section>
</template>
