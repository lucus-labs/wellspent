<script setup>
import { formatDate } from './profile.js'

defineProps({
  // What's saved for one adult.
  details: { type: Object, required: true },
})
</script>

<template>
  <dl class="flex flex-wrap gap-x-8 gap-y-3">
    <div>
      <dt class="text-muted-foreground">Birth date</dt>
      <dd class="mt-0.5">{{ details.birth_date === null ? 'Not saved yet' : formatDate(details.birth_date) }}</dd>
    </div>
    <div>
      <dt class="text-muted-foreground">Age</dt>
      <dd class="mt-0.5">{{ details.age === null ? 'Unknown' : details.age }}</dd>
    </div>
  </dl>
</template>
