<script setup>
import { computed } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldError, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import NamedText from '../household_profile/NamedText.vue'
import { withoutControls } from '../household_profile/naming.js'
import { money } from './spending.js'

const props = defineProps({
  category: { type: Object, required: true },
  monthName: { type: String, required: true },
  entry: { type: Object, required: true },
  running: Boolean,
})
const emit = defineEmits(['action', 'type', 'save', 'remove'])

const prefix = computed(() => `spending-${props.category.id}`)
// Marks the name for NamedText, which keeps it apart from the words around it.
const named = computed(() => `\u2068${withoutControls(props.category.name)}\u2069`)
const about = computed(() => `${named.value}, ${props.monthName}`)
const plain = (words) => withoutControls(words)
const asking = computed(() => props.entry.confirming && Boolean(props.category.total))
const dimmed = computed(() => props.running || undefined)
const invalid = (field) => props.entry.field === field
const attrs = (field) => ({
  id: `${prefix.value}-${field}`,
  'aria-invalid': invalid(field),
  'aria-describedby': invalid(field) ? `${prefix.value}-${field}-error` : undefined,
})
const update = (field, value) => emit('type', { ...props.entry.draft, [field]: value })
</script>

<template>
  <Card :id="prefix" role="group" :aria-labelledby="`${prefix}-title`" class="min-w-0">
    <CardHeader>
      <CardTitle class="min-w-0">
        <h3 :id="`${prefix}-title`" tabindex="-1" data-focus="heading" class="min-w-0 font-semibold outline-none [overflow-wrap:anywhere]">
          <NamedText :text="named" />
        </h3>
      </CardTitle>
    </CardHeader>
    <CardContent class="flex min-w-0 flex-col gap-4">
      <p v-if="!category.total">Nothing entered</p>
      <dl v-else class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
        <dt class="text-muted-foreground">Total</dt>
        <dd class="whitespace-nowrap tabular-nums">{{ money(category.total.amount) }}</dd>
        <dt class="text-muted-foreground">Entered</dt>
        <dd>Manual</dd>
        <template v-if="category.total.description">
          <dt class="text-muted-foreground">Description</dt>
          <dd class="[overflow-wrap:anywhere]">{{ category.total.description }}</dd>
        </template>
      </dl>
      <div v-if="!entry.draft && !asking" class="flex flex-wrap gap-2">
        <Button class="aria-disabled:opacity-50" variant="outline" type="button" data-focus="change" :aria-label="plain(`${category.total ? 'Change' : 'Enter'} ${about}`)" :aria-disabled="dimmed" @click="emit('action', 'edit')">
          {{ category.total ? 'Change' : 'Enter amount' }}
        </Button>
        <Button v-if="category.total" class="aria-disabled:opacity-50" variant="outline" type="button" data-focus="delete" :aria-label="plain(`Delete ${about}`)" :aria-disabled="dimmed" @click="emit('action', 'ask-delete')">
          Delete
        </Button>
      </div>
      <div v-if="asking" role="group" :aria-labelledby="`${prefix}-confirm-title`" class="flex min-w-0 flex-col gap-2">
        <p :id="`${prefix}-confirm-title`" class="min-w-0 font-semibold [overflow-wrap:anywhere]">Delete the total for <NamedText :text="about" />? This can't be undone.</p>
        <div class="flex flex-wrap gap-2">
          <Button class="aria-disabled:opacity-50" variant="destructive" type="button" :aria-label="plain(`Confirm delete ${about}`)" :aria-disabled="dimmed" @click="emit('remove')">Delete</Button>
          <Button class="aria-disabled:opacity-50" variant="outline" type="button" data-focus="confirm-cancel" :aria-label="plain(`Cancel deleting ${about}`)" :aria-disabled="dimmed" @click="emit('action', 'cancel-delete')">Cancel</Button>
        </div>
      </div>
      <Alert v-if="entry.error" tabindex="-1" data-focus="error" class="scroll-my-4" variant="destructive">
        <AlertDescription>{{ entry.error }}</AlertDescription>
      </Alert>
      <!-- The fields have no names the browser could remember or send by itself. -->
      <form v-if="entry.draft" :aria-labelledby="`${prefix}-form-title`" autocomplete="off" novalidate @submit.prevent="emit('save')">
        <FieldGroup>
          <h4 :id="`${prefix}-form-title`" class="min-w-0 font-semibold [overflow-wrap:anywhere]"><NamedText :text="about" /></h4>
          <Field :data-invalid="invalid('amount')">
            <FieldLabel :for="`${prefix}-amount`">Amount<span class="sr-only"> for <NamedText :text="about" /></span></FieldLabel>
            <Input v-bind="attrs('amount')" :model-value="entry.draft.amount" type="text" inputmode="decimal" autocomplete="off" data-focus="first-field" @update:model-value="update('amount', $event)" />
            <FieldError v-if="invalid('amount')" :id="`${prefix}-amount-error`">{{ entry.reason }}</FieldError>
          </Field>
          <Field :data-invalid="invalid('description')">
            <FieldLabel :for="`${prefix}-description`">Description (optional)<span class="sr-only"> for <NamedText :text="about" /></span></FieldLabel>
            <Input v-bind="attrs('description')" :model-value="entry.draft.description" type="text" autocomplete="off" @update:model-value="update('description', $event)" />
            <FieldError v-if="invalid('description')" :id="`${prefix}-description-error`">{{ entry.reason }}</FieldError>
          </Field>
          <div class="flex flex-wrap gap-2">
            <Button class="aria-disabled:opacity-50" type="submit" :aria-label="plain(`Save ${about}`)" :aria-disabled="dimmed">Save</Button>
            <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-label="plain(`Cancel editing ${about}`)" :aria-disabled="dimmed" @click="emit('action', 'cancel')">Cancel</Button>
          </div>
        </FieldGroup>
      </form>
      <p role="status" class="scroll-my-4" :class="{ 'sr-only': !entry.status }">{{ entry.status }}</p>
    </CardContent>
  </Card>
</template>
