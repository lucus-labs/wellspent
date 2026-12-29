<script setup>
import { computed, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'

const props = defineProps({
  asking: Boolean,
  // The saved name, not the one being typed. It's null if there isn't one.
  name: { type: [String, null], required: true },
  error: { type: String, required: true },
  running: Boolean,
})
const emit = defineEmits(['ask', 'cancel', 'remove'])

const askButton = useTemplateRef('askButton')
const question = useTemplateRef('question')
const alert = useTemplateRef('alert')
const dimmed = computed(() => (props.running ? 'true' : undefined))

// Focuses the question if it's open, or else the button that opens it.
function focus() {
  const place = props.asking ? question.value : askButton.value.$el
  place.focus()
}

function showError() {
  alert.value?.$el.scrollIntoView({ block: 'nearest' })
}

defineExpose({ focus, showError })
</script>

<template>
  <Button v-if="!asking" ref="askButton" class="aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="emit('ask')">Remove second adult</Button>
  <div
    v-else
    ref="question"
    role="group"
    aria-labelledby="second-adult-removal-question"
    aria-describedby="second-adult-removal-warning"
    tabindex="-1"
    class="mt-2 flex w-full min-w-0 flex-col gap-3 outline-none"
  >
    <Alert v-if="error" ref="alert" variant="destructive" class="scroll-my-4">
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>
    <p id="second-adult-removal-question" class="min-w-0 font-medium break-words">Remove the second adult, {{ name === null ? 'who has no saved name' : name }}?</p>
    <p id="second-adult-removal-warning">Their name and birth date will be deleted, with anything you've typed for them. This can't be undone.</p>
    <div class="flex flex-wrap gap-2">
      <!-- The variant's red text and focus ring are too faint to see easily. -->
      <Button class="text-foreground focus-visible:border-ring focus-visible:ring-ring/50 dark:focus-visible:ring-ring/50 aria-disabled:opacity-50" variant="destructive" type="button" :aria-disabled="dimmed" @click="emit('remove')">Yes, remove second adult</Button>
      <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="emit('cancel')">Cancel, keep second adult</Button>
    </div>
  </div>
</template>
