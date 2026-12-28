<script setup>
import { computed, nextTick, onMounted, shallowRef, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { apiRequest, errorMessage, getJson } from '@/modules/auth'
import AboutYouForm from './AboutYouForm.vue'
import SetupSummary from './SetupSummary.vue'

const { session } = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['session-error'])

const setup = shallowRef(null)
const changing = shallowRef(false)
const busy = shallowRef(false)
const error = shallowRef('')
const content = useTemplateRef('content')

const showAboutYou = computed(() => changing.value || setup.value?.step === 'about_you')

async function update(request) {
  if (busy.value) return false
  busy.value = true
  error.value = ''
  try {
    setup.value = await request()
    return true
  } catch (failure) {
    emit('session-error', failure)
    error.value = errorMessage(failure)
    return false
  } finally {
    busy.value = false
  }
}

const readSetup = () => update(() => getJson('api/setup'))
onMounted(readSetup)

async function finish() {
  const finished = await update(() =>
    apiRequest('api/setup/finish', { method: 'POST', csrfToken: session.csrf_token }))
  if (finished) await focusHeading()
}

async function showSummary(saved) {
  if (saved) setup.value = saved
  changing.value = false
  await focusHeading()
}

async function change() {
  if (busy.value) return
  error.value = ''
  changing.value = true
  await focusHeading()
}

// The button just used is gone, so keyboard and screen reader users start from the new heading.
async function focusHeading() {
  await nextTick()
  content.value?.querySelector('h2')?.focus()
}
</script>

<template>
  <div ref="content" class="mt-8 max-w-xl">
    <Alert v-if="error" variant="destructive" class="mb-5">
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>
    <Button v-if="!setup && error" type="button" @click="readSetup">Try again</Button>
    <p v-else-if="!setup" class="text-muted-foreground" role="status">Loading your setup…</p>
    <AboutYouForm
      v-else-if="showAboutYou"
      :session="session"
      :setup="setup"
      @saved="showSummary"
      @cancel="showSummary()"
      @session-error="emit('session-error', $event)"
    />
    <SetupSummary v-else :setup="setup" :busy="busy" @change="change" @finish="finish" />
  </div>
</template>
