<script setup>
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'

const { setup } = defineProps({
  setup: { type: Object, required: true },
  busy: Boolean,
})
const emit = defineEmits(['change', 'finish'])

const longDate = new Intl.DateTimeFormat('en-CA', { dateStyle: 'long', timeZone: 'UTC' })
const finished = computed(() => setup.step === 'done')
const details = computed(() => [
  { label: 'Name', value: setup.name },
  { label: 'Birth date', value: setup.birth_date && longDate.format(new Date(setup.birth_date)) },
  { label: 'Age', value: setup.age },
])
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle><h2 tabindex="-1" class="outline-none">Your summary</h2></CardTitle>
      <CardDescription>{{ finished ? 'Setup is finished. You can change your details any time.' : 'Check your details, then finish. You can change them later.' }}</CardDescription>
    </CardHeader>
    <CardContent>
      <dl class="divide-y">
        <div v-for="detail in details" :key="detail.label" class="grid gap-1 py-3 sm:grid-cols-[8rem_1fr]">
          <dt class="text-muted-foreground">{{ detail.label }}</dt>
          <dd class="font-medium wrap-anywhere">{{ detail.value ?? 'Not added' }}</dd>
        </div>
      </dl>
    </CardContent>
    <CardFooter class="gap-2">
      <Button v-if="!finished" type="button" :aria-disabled="busy" @click="emit('finish')">{{ busy ? 'Finishing…' : 'Finish' }}</Button>
      <Button variant="outline" type="button" :aria-disabled="busy" @click="emit('change')">Change</Button>
    </CardFooter>
  </Card>
</template>
