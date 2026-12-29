<script setup>
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatDate } from './profile.js'

const props = defineProps({
  profile: { type: Object, required: true },
})

const missing = computed(() => [
  ...(props.profile.name === null ? ['a name'] : []),
  ...(props.profile.birth_date === null ? ['a birth date'] : []),
])
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle><h3>What's saved</h3></CardTitle>
    </CardHeader>
    <CardContent class="flex flex-col gap-4">
      <p v-if="missing.length">This profile is incomplete. It's missing {{ missing.join(' and ') }}.</p>
      <p v-else>This profile is complete.</p>
      <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2">
        <template v-if="profile.name !== null">
          <dt class="text-muted-foreground">Name</dt>
          <dd class="break-words">{{ profile.name }}</dd>
        </template>
        <template v-if="profile.birth_date !== null">
          <dt class="text-muted-foreground">Birth date</dt>
          <dd>{{ formatDate(profile.birth_date) }}</dd>
        </template>
        <dt class="text-muted-foreground">Age</dt>
        <dd>{{ profile.age === null ? 'Unknown' : profile.age }}</dd>
      </dl>
    </CardContent>
  </Card>
</template>
