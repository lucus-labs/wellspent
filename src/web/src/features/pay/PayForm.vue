<script setup>
import { computed } from 'vue'
import { Button } from '@/components/ui/button'
import { Field, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import NamedText from '../household_profile/NamedText.vue'
import { withoutControls } from '../household_profile/naming.js'
import { MONTHS } from '../household_profile/profile.js'
import { SCHEDULES, usesPayday } from './pay.js'

const props = defineProps({
  prefix: { type: String, required: true },
  who: { type: Object, required: true },
  year: { type: Number, required: true },
  field: { type: String, required: true },
  reason: { type: String, default: '' },
  dimmed: Boolean,
  unavailable: Boolean,
})
const draft = defineModel({ type: Object, required: true })
const emit = defineEmits(['save', 'cancel'])

const id = (field) => `${props.prefix}-${field}`
const label = (words) => withoutControls(`${props.who.start}'s ${words} for ${props.year}`)
const payName = computed(() => `${props.who.start}'s pay for ${props.year}`)
const blocked = computed(() => props.dimmed || props.unavailable)
const dayFields = computed(() => draft.value.schedule === 'twice_a_month'
  ? ['First day of the month', 'Second day of the month'] : ['Day of the month'])

const invalid = (name) => props.field === name
const fieldInvalid = (name, group) => invalid(name) || invalid(group)
const fieldAttrs = (name, group = name) => ({
  id: id(name),
  'aria-invalid': fieldInvalid(name, group),
  'aria-describedby': fieldInvalid(name, group) ? id(`${group}-error`) : undefined,
})

function update(field, value) {
  draft.value = { ...draft.value, [field]: value }
}
</script>

<template>
  <!-- Unnamed controls stay out of the address even if the browser submits a form itself.
       The radio inputs share a name for native keyboard behavior, but have no financial values. -->
  <form :aria-labelledby="id('form-title')" autocomplete="off" novalidate @submit.prevent="emit('save')">
    <FieldGroup>
      <h4 :id="id('form-title')" class="min-w-0 font-semibold [overflow-wrap:anywhere]"><NamedText :text="payName" /></h4>
      <FieldSet>
        <FieldLegend variant="label">What are you entering?<span class="sr-only"> <NamedText :text="payName" /></span></FieldLegend>
        <div class="flex flex-wrap gap-x-5 gap-y-1">
          <label class="flex items-center gap-2">
            <input type="radio" :name="id('choice')" :checked="draft.choice === 'salary'" :aria-label="label('salary option')" data-focus="first-field" class="size-4 shrink-0 accent-primary" @change="update('choice', 'salary')" />
            Salary
          </label>
          <label class="flex items-center gap-2">
            <input type="radio" :name="id('choice')" :checked="draft.choice === 'none'" :aria-label="label('No salary this year option')" class="size-4 shrink-0 accent-primary" @change="update('choice', 'none')" />
            No salary this year
          </label>
        </div>
      </FieldSet>
      <template v-if="draft.choice === 'salary'">
        <Field :data-invalid="invalid('salary')">
          <FieldLabel :for="id('salary')">Yearly salary</FieldLabel>
          <Input v-bind="fieldAttrs('salary')" :model-value="draft.salary" type="text" inputmode="decimal" autocomplete="off" :aria-label="label('yearly salary')" @update:model-value="update('salary', $event)" />
          <FieldError v-if="invalid('salary')" :id="id('salary-error')">{{ reason }}</FieldError>
        </Field>
        <Field :data-invalid="invalid('schedule')">
          <FieldLabel :for="id('schedule')">How often</FieldLabel>
          <NativeSelect v-bind="fieldAttrs('schedule')" :model-value="draft.schedule" class="w-full" :aria-label="label('pay schedule: How often')" @update:model-value="update('schedule', $event)">
            <NativeSelectOption value="">Choose</NativeSelectOption>
            <NativeSelectOption v-for="(title, value) in SCHEDULES" :key="value" :value="value">{{ title }}</NativeSelectOption>
          </NativeSelect>
          <FieldError v-if="invalid('schedule')" :id="id('schedule-error')">{{ reason }}</FieldError>
        </Field>
        <FieldSet v-if="usesPayday(draft.schedule)">
          <FieldLegend variant="label">One payday<span class="sr-only"> for <NamedText :text="payName" /></span></FieldLegend>
          <div class="grid grid-cols-[3rem_minmax(0,1fr)_4.5rem] gap-2 sm:grid-cols-[4rem_minmax(0,1fr)_5rem] sm:gap-3">
            <Field v-for="part in ['day', 'month', 'year']" :key="part" :data-invalid="invalid('payday')">
              <FieldLabel :for="id(part)" class="capitalize">{{ part }}</FieldLabel>
              <NativeSelect v-if="part === 'month'" v-bind="fieldAttrs(part, 'payday')" :model-value="draft.date.month" class="w-full min-w-0" :aria-label="label('payday month')" @update:model-value="update('date', { ...draft.date, month: $event })">
                <NativeSelectOption value="">Choose</NativeSelectOption>
                <NativeSelectOption v-for="(month, index) in MONTHS" :key="month" :value="String(index + 1).padStart(2, '0')">{{ month }}</NativeSelectOption>
              </NativeSelect>
              <Input v-else v-bind="fieldAttrs(part, 'payday')" :model-value="draft.date[part]" inputmode="numeric" autocomplete="off" :aria-label="label(`payday ${part}`)" @update:model-value="update('date', { ...draft.date, [part]: $event })" />
            </Field>
          </div>
          <FieldError v-if="invalid('payday')" :id="id('payday-error')">{{ reason }}</FieldError>
        </FieldSet>
        <FieldSet v-else-if="draft.schedule === 'monthly' || draft.schedule === 'twice_a_month'">
          <FieldLegend variant="label">Paydays<span class="sr-only"> for <NamedText :text="payName" /></span></FieldLegend>
          <div class="grid grid-cols-2 gap-3">
            <Field v-for="(title, index) in dayFields" :key="index" :data-invalid="fieldInvalid(`month-day-${index}`, 'days')">
              <FieldLabel :for="id(`month-day-${index}`)">{{ title }}</FieldLabel>
              <Input v-bind="fieldAttrs(`month-day-${index}`, 'days')" :model-value="draft.days[index]" inputmode="numeric" autocomplete="off" :aria-label="label(title.toLowerCase())" @update:model-value="update('days', draft.days.map((day, at) => at === index ? $event : day))" />
            </Field>
          </div>
          <FieldError v-if="invalid('days') || field.startsWith('month-day-')" :id="id('days-error')">{{ reason }}</FieldError>
        </FieldSet>
      </template>
      <div class="flex flex-wrap gap-2">
        <Button class="aria-disabled:opacity-50" type="submit" :aria-label="withoutControls(`Save ${payName}`)" :aria-disabled="blocked || undefined">Save</Button>
        <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-label="withoutControls(`Cancel editing ${payName}`)" :aria-disabled="dimmed || undefined" @click="emit('cancel')">Cancel</Button>
      </div>
    </FieldGroup>
  </form>
</template>
