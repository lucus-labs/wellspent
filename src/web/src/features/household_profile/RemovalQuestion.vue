<script setup>
import { computed, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { withoutControls } from './naming.js'
import NamedText from './NamedText.vue'

const props = defineProps({
  // Who will be removed, from describeAdult.
  who: { type: Object, required: true },
  // Only true when it's known that no name is saved.
  hasNoName: Boolean,
  error: { type: String, required: true },
  running: Boolean,
})
const emit = defineEmits(['cancel', 'remove'])

const question = useTemplateRef('question')
const alert = useTemplateRef('alert')
// The question and both buttons always say which adult they're about.
const whoPlain = computed(() => withoutControls(props.who.withRole))
const dimmed = computed(() => (props.running ? 'true' : undefined))

defineExpose({
  focus: () => question.value.focus(),
  showError: () => alert.value?.$el.scrollIntoView({ block: 'nearest' }),
})
</script>

<template>
  <div
    ref="question"
    role="group"
    aria-labelledby="removal-question"
    aria-describedby="removal-warning"
    tabindex="-1"
    class="flex min-w-0 flex-col gap-4 border-t pt-4 outline-none"
  >
    <Alert v-if="error" ref="alert" variant="destructive" class="scroll-my-4">
      <AlertDescription>{{ error }}</AlertDescription>
    </Alert>
    <div class="flex min-w-0 flex-col gap-1">
      <p id="removal-question" class="min-w-0 font-medium break-words">Remove <NamedText :text="who.withRole" />{{ hasNoName ? ', who has no saved name' : '' }}?</p>
      <p id="removal-warning">Their name and birth date will be deleted. This can't be undone.</p>
    </div>
    <div class="flex flex-wrap gap-2">
      <!-- The variant's red text and focus ring are too faint to see easily. -->
      <Button class="text-foreground focus-visible:border-ring focus-visible:ring-ring/50 dark:focus-visible:ring-ring/50 aria-disabled:opacity-50" variant="destructive" type="button" :aria-label="`Yes, remove ${whoPlain}`" :aria-disabled="dimmed" @click="emit('remove')">Yes, remove</Button>
      <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-label="`Cancel, keep ${whoPlain}`" :aria-disabled="dimmed" @click="emit('cancel')">Cancel</Button>
    </div>
  </div>
</template>
