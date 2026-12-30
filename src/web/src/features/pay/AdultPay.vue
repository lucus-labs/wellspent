<script setup>
import { computed } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import NamedText from '../household_profile/NamedText.vue'
import { withoutControls } from '../household_profile/naming.js'
import { formatDate } from '../household_profile/profile.js'
import PayCalendar from './PayCalendar.vue'
import PayForm from './PayForm.vue'
import { money, SCHEDULES } from './pay.js'

const props = defineProps({
  adult: { type: Object, required: true },
  who: { type: Object, required: true },
  year: { type: Number, required: true },
  entry: { type: Object, required: true },
  running: Boolean,
  available: Boolean,
})
const emit = defineEmits(['action', 'change', 'type'])
const prefix = computed(() => `pay-${props.adult.role}`)
const payName = computed(() => `${props.who.start}'s pay for ${props.year}`)
const label = (words) => withoutControls(`${words} ${payName.value}`)
const dimmed = computed(() => props.running || undefined)
</script>

<template>
  <Card :id="prefix" role="group" :aria-labelledby="`${prefix}-title`" class="min-w-0">
    <CardHeader>
      <CardTitle class="min-w-0">
        <h3 :id="`${prefix}-title`" tabindex="-1" data-focus="heading" class="min-w-0 font-semibold outline-none [overflow-wrap:anywhere]">
          <NamedText :text="who.start" />
        </h3>
      </CardTitle>
    </CardHeader>
    <CardContent class="flex min-w-0 flex-col gap-4">
      <template v-if="available">
        <p v-if="!adult.pay">Not entered</p>
        <p v-else-if="adult.pay.no_salary">No salary this year</p>
        <p v-else-if="adult.age_note === 'out_of_range'" class="[overflow-wrap:anywhere]">
          <NamedText :text="`Wellspent can't estimate ${who.label}'s pay for ${year} because of their age. What you entered is saved.`" />
        </p>
        <dl v-else class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
          <dt class="text-muted-foreground">Yearly salary</dt><dd class="whitespace-nowrap tabular-nums">{{ money(adult.pay.salary) }}</dd>
          <dt class="text-muted-foreground">How often</dt><dd>{{ SCHEDULES[adult.pay.schedule] }}</dd>
          <dt class="text-muted-foreground">{{ adult.pay.payday ? 'Payday entered' : 'Days of the month' }}</dt>
          <dd>{{ adult.pay.payday ? formatDate(adult.pay.payday) : adult.pay.days.join(' and ') }}</dd>
        </dl>
        <p v-if="adult.age_note === 'unknown'" class="text-sm text-muted-foreground [overflow-wrap:anywhere]">
          <NamedText :text="`No birth date is saved for ${who.label}, so this assumes they're 18 to 69.`" />
        </p>
      </template>
      <div v-if="available && !entry.draft && !entry.asking" class="flex flex-wrap gap-2">
        <Button class="aria-disabled:opacity-50" variant="outline" type="button" data-focus="change" :aria-label="label(adult.pay ? 'Change' : 'Enter')" :aria-disabled="dimmed" @click="emit('action', 'edit')">
          {{ adult.pay ? 'Change' : 'Enter pay' }}
        </Button>
        <Button v-if="adult.pay" class="text-muted-foreground aria-disabled:opacity-50" variant="ghost" type="button" data-focus="delete" :aria-label="label('Delete')" :aria-disabled="dimmed" @click="emit('action', 'ask')">
          Delete
        </Button>
      </div>
      <Alert v-if="entry.error" tabindex="-1" data-focus="error" class="scroll-my-4" variant="destructive">
        <AlertDescription>{{ entry.error }}</AlertDescription>
      </Alert>
      <PayForm
        v-if="entry.draft"
        :prefix="prefix"
        :who="who"
        :year="year"
        :model-value="entry.draft"
        :field="entry.field"
        :reason="entry.reason"
        :dimmed="running"
        :unavailable="!available"
        @update:model-value="emit('type', $event)"
        @save="emit('change', 'PUT')"
        @cancel="emit('action', 'cancel')"
      />
      <div v-if="entry.asking" class="flex flex-col gap-3 rounded-lg border bg-muted/50 p-3" role="group" :aria-labelledby="`${prefix}-delete-title`">
        <p :id="`${prefix}-delete-title`" tabindex="-1" data-focus="question" class="[overflow-wrap:anywhere]">
          <NamedText :text="`Delete ${who.label}'s pay for ${year}? This can't be undone.`" />
        </p>
        <div class="flex flex-wrap gap-2">
          <Button class="aria-disabled:opacity-50" variant="destructive" type="button" :aria-label="withoutControls(`Yes, delete ${who.label}'s pay for ${year}`)" :aria-disabled="running || !available || undefined" @click="emit('change', 'DELETE')">
            Yes, delete
          </Button>
          <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-label="withoutControls(`Cancel, keep ${who.label}'s pay for ${year}`)" :aria-disabled="dimmed" @click="emit('action', 'keep')">
            Cancel, keep
          </Button>
        </div>
      </div>
      <p role="status" class="scroll-my-4 [overflow-wrap:anywhere]" :class="{ 'sr-only': !entry.status }"><NamedText :text="entry.status" /></p>
      <PayCalendar v-if="available && adult.estimate" :estimate="adult.estimate" :year="year" />
    </CardContent>
  </Card>
</template>
