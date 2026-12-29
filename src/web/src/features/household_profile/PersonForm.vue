<script setup>
import { computed, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet,
} from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { isBlank, withoutControls } from './naming.js'
import NamedText from './NamedText.vue'
import { MONTHS, formatDate } from './profile.js'

const props = defineProps({
  // 'first' or 'second'. It keeps the ids of the two forms apart.
  adult: { type: String, required: true },
  // What to call them where only a screen reader says it, from describeAdult.
  label: { type: String, required: true },
  titleId: { type: String, required: true },
  // The birth date has three fields, because a browser's date field forgets a date that
  // isn't real.
  entered: { type: Object, required: true },
  errors: { type: Object, required: true },
  // What's saved now, if the page can't tell whether a save worked, or else null.
  compareWith: { type: Object, default: null },
  running: Boolean,
  adding: Boolean,
  someoneElseAdded: Boolean,
})
const emit = defineEmits(['enter', 'save', 'cancel'])

const form = useTemplateRef('form')
const formAlert = useTemplateRef('formAlert')
const nameField = useTemplateRef('nameField')

const nameDescribedBy = computed(() => describedBy('name', props.errors.name))
const birthDateDescribedBy = computed(() => describedBy('birth-date', props.errors.birthDate))
// It looks and acts disabled without losing the keyboard's place, as disabled would.
const dimmed = computed(() => (props.running ? 'true' : undefined))
const actions = computed(() => (props.adding
  ? { save: 'Add', saveName: 'Add another adult', cancelName: 'Cancel adding another adult' }
  : { save: 'Save', saveName: withoutControls(`Save details for ${props.label}`), cancelName: withoutControls(`Cancel changes for ${props.label}`) }))

function idFor(name) {
  return `${props.adult}-adult-${name}`
}

function describedBy(name, error) {
  return error ? `${idFor(name)}-error ${idFor(name)}-reason` : idFor(`${name}-reason`)
}

// Someone who saves from the end of the form may not have the top of it on screen. The focus
// goes to a refused detail, or to the message if it's asked to, but only if it may move.
function showError({ mayFocus, focusMessage }) {
  const refused = form.value.querySelector('[aria-invalid="true"]')
  if (!refused) {
    const message = formAlert.value?.$el
    if (mayFocus && focusMessage) message?.focus({ preventScroll: true })
    message?.scrollIntoView({ block: 'nearest' })
    return
  }
  if (mayFocus) refused.focus()
  // The focus brings the field on screen, but not always the reason under it.
  form.value.querySelector(`#${idFor('name-error')}, #${idFor('birth-date-error')}`).scrollIntoView({ block: 'nearest' })
}

defineExpose({ showError, focusName: () => nameField.value.$el.focus() })
</script>

<template>
  <!-- The fields have no name attribute, so the browser can't put them in the address. -->
  <form ref="form" :aria-labelledby="titleId" autocomplete="off" novalidate @submit.prevent="emit('save')">
    <div :class="{ 'mb-5': errors.error || someoneElseAdded }">
      <Alert v-if="errors.error" ref="formAlert" tabindex="-1" variant="destructive" class="scroll-my-4 outline-none">
        <AlertDescription>{{ errors.error }}{{ compareWith ? " Compare them with what's saved now before you try again." : '' }}</AlertDescription>
      </Alert>
      <!-- Outside the alert, because an error never repeats a name. -->
      <div v-if="compareWith" role="group" :aria-labelledby="idFor('saved-now')" class="mt-3 rounded-lg bg-muted/50 px-3 py-2.5">
        <p :id="idFor('saved-now')" class="font-medium">Saved now</p>
        <dl class="mt-1.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
          <dt class="text-muted-foreground">Name</dt>
          <dd class="break-words"><template v-if="isBlank(compareWith.name)">Not saved yet</template><bdi v-else>{{ withoutControls(compareWith.name) }}</bdi></dd>
          <dt class="text-muted-foreground">Birth date</dt>
          <dd>{{ compareWith.birth_date === null ? 'Not saved yet' : formatDate(compareWith.birth_date) }}</dd>
        </dl>
      </div>
      <!-- Always here, because a screen reader may miss a status area that's just been added. -->
      <p v-if="adult === 'second'" role="status" :class="{ 'mt-3': errors.error && someoneElseAdded }">
        <template v-if="someoneElseAdded">There's already another adult in this profile. Copy anything you want to keep, then cancel to see their details.</template>
      </p>
    </div>
    <FieldGroup>
      <Field :data-invalid="Boolean(errors.name)">
        <FieldLabel :for="idFor('name')"><span>Name<span class="sr-only"> for <NamedText :text="label" /></span></span></FieldLabel>
        <Input :id="idFor('name')" ref="nameField" :model-value="entered.name" autocomplete="off" :aria-invalid="Boolean(errors.name)" :aria-describedby="nameDescribedBy" @update:model-value="emit('enter', { name: $event })" />
        <FieldError v-if="errors.name" :id="idFor('name-error')" class="scroll-my-4">{{ errors.name }}</FieldError>
        <FieldDescription :id="idFor('name-reason')">We ask for this to show who the plan is for.</FieldDescription>
      </Field>
      <FieldSet>
        <FieldLegend variant="label">Birth date<span class="sr-only"> for <NamedText :text="label" /></span></FieldLegend>
        <div class="grid grid-cols-[3.5rem_minmax(0,1fr)_4.5rem] gap-2 sm:grid-cols-[4rem_minmax(0,1fr)_5rem] sm:gap-3">
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('day')">Day</FieldLabel>
            <Input :id="idFor('day')" :model-value="entered.day" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" @update:model-value="emit('enter', { day: $event })" />
          </Field>
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('month')">Month</FieldLabel>
            <NativeSelect :id="idFor('month')" :model-value="entered.month" class="w-full" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" @update:model-value="emit('enter', { month: $event })">
              <NativeSelectOption value="">Choose</NativeSelectOption>
              <NativeSelectOption v-for="(month, index) in MONTHS" :key="month" :value="String(index + 1).padStart(2, '0')">{{ month }}</NativeSelectOption>
            </NativeSelect>
          </Field>
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('year')">Year</FieldLabel>
            <Input :id="idFor('year')" :model-value="entered.year" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" @update:model-value="emit('enter', { year: $event })" />
          </Field>
        </div>
        <FieldError v-if="errors.birthDate" :id="idFor('birth-date-error')" class="scroll-my-4">{{ errors.birthDate }}</FieldError>
        <FieldDescription :id="idFor('birth-date-reason')">We ask for this only to work out the person's age.</FieldDescription>
      </FieldSet>
      <div class="flex flex-wrap gap-2">
        <Button class="aria-disabled:opacity-50" type="submit" :aria-label="actions.saveName" :aria-disabled="dimmed">{{ actions.save }}</Button>
        <Button class="aria-disabled:opacity-50" variant="outline" type="button" :aria-label="actions.cancelName" :aria-disabled="dimmed" @click="emit('cancel')">Cancel</Button>
      </div>
    </FieldGroup>
  </form>
</template>
