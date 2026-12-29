<script setup>
import { computed } from 'vue'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatDate } from './profile.js'

const props = defineProps({
  profile: { type: Object, required: true },
})

const adults = computed(() => {
  const second = props.profile.second_adult
  return [
    { id: 'first', title: 'First adult', ...detailsOf(props.profile) },
    ...(second ? [{ id: 'second', title: 'Second adult', ...detailsOf(second) }] : []),
  ]
})
const incomplete = computed(() => adults.value.filter(({ missing }) => missing.length))

function detailsOf({ name, birth_date: birthDate, age }) {
  return {
    name,
    birthDate,
    age,
    missing: [
      ...(name === null ? ['a name'] : []),
      ...(birthDate === null ? ['a birth date'] : []),
    ],
  }
}
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle><h3>What's saved</h3></CardTitle>
    </CardHeader>
    <CardContent class="flex flex-col gap-4">
      <p v-if="!incomplete.length">This profile is complete.</p>
      <div v-else class="flex flex-col gap-1">
        <p>This profile is incomplete.</p>
        <p v-for="adult in incomplete" :key="adult.id">The {{ adult.id }} adult is missing {{ adult.missing.join(' and ') }}.</p>
      </div>
      <div v-for="adult in adults" :key="adult.id" class="flex flex-col gap-2">
        <h4 class="font-medium">{{ adult.title }}</h4>
        <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-6 gap-y-2">
          <template v-if="adult.name !== null">
            <dt class="text-muted-foreground">Name</dt>
            <dd class="break-words">{{ adult.name }}</dd>
          </template>
          <template v-if="adult.birthDate !== null">
            <dt class="text-muted-foreground">Birth date</dt>
            <dd>{{ formatDate(adult.birthDate) }}</dd>
          </template>
          <dt class="text-muted-foreground">Age</dt>
          <dd>{{ adult.age === null ? 'Unknown' : adult.age }}</dd>
        </dl>
      </div>
    </CardContent>
  </Card>
</template>
