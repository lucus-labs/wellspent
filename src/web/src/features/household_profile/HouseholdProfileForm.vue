<script setup>
import { computed, reactive, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet,
} from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { MONTHS, splitDate } from './profile.js'

const props = defineProps({
  // 'first' or 'second'. It keeps the ids and labels of the two forms apart.
  adult: { type: String, required: true },
  details: { type: Object, required: true },
  errors: { type: Object, required: true },
  running: Boolean,
  adding: Boolean,
  someoneElseAdded: Boolean,
})
const emit = defineEmits(['save', 'cancel'])

// Filled in once. Saving never replaces what's typed here, so nothing typed is lost.
// The birth date has three fields, because a browser's date field forgets a date
// that isn't real.
const entered = reactive({ name: props.details.name ?? '', ...splitDate(props.details.birth_date) })
const form = useTemplateRef('form')
const formAlert = useTemplateRef('formAlert')

const who = computed(() => (props.adult === 'first' ? 'First adult' : 'Second adult'))
const nameDescribedBy = computed(() => describedBy('name', props.errors.name))
const birthDateDescribedBy = computed(() => describedBy('birth-date', props.errors.birthDate))
// It looks and acts disabled without losing the keyboard's place, as disabled would.
const dimmed = computed(() => (props.running ? 'true' : undefined))

function idFor(name) {
  return `${props.adult}-adult-${name}`
}

function describedBy(name, error) {
  return error ? `${idFor(name)}-error ${idFor(name)}-reason` : idFor(`${name}-reason`)
}

// Someone who saves from the end of the form may not have the top of it on screen.
function showError({ focus = false } = {}) {
  const refused = form.value.querySelector('[aria-invalid="true"]')
  if (!refused) {
    const message = formAlert.value?.$el
    if (focus) message?.focus({ preventScroll: true })
    message?.scrollIntoView({ block: 'nearest' })
    return
  }
  refused.focus()
  // The focus brings the field on screen, but not always the reason under it.
  form.value.querySelector(`#${idFor('name-error')}, #${idFor('birth-date-error')}`).scrollIntoView({ block: 'nearest' })
}

defineExpose({ showError })
</script>

<template>
  <!-- The fields have no name attribute, so the browser can't put them in the address. -->
  <form ref="form" :aria-labelledby="idFor('title')" autocomplete="off" novalidate @submit.prevent="emit('save', { ...entered })">
    <div :class="{ 'mb-5': errors.error || someoneElseAdded }">
      <Alert v-if="errors.error" ref="formAlert" tabindex="-1" variant="destructive" class="scroll-my-4 outline-none">
        <AlertDescription>{{ errors.error }}</AlertDescription>
      </Alert>
      <!-- Always here, because a screen reader may miss a status area that's just been added. -->
      <p v-if="adult === 'second'" role="status" :class="{ 'mt-3': errors.error && someoneElseAdded }">
        <template v-if="someoneElseAdded">There's already a second adult in What's saved. Copy anything you want to keep, then cancel to see and change their details.</template>
      </p>
    </div>
    <FieldGroup>
      <Field :data-invalid="Boolean(errors.name)">
        <FieldLabel :for="idFor('name')">{{ who }}'s name</FieldLabel>
        <Input :id="idFor('name')" v-model="entered.name" autocomplete="off" :aria-invalid="Boolean(errors.name)" :aria-describedby="nameDescribedBy" />
        <FieldError v-if="errors.name" :id="idFor('name-error')" class="scroll-my-4">{{ errors.name }}</FieldError>
        <FieldDescription :id="idFor('name-reason')">We ask for this to show who the plan is for.</FieldDescription>
      </Field>
      <FieldSet>
        <FieldLegend variant="label">{{ who }}'s birth date</FieldLegend>
        <div class="grid grid-cols-[4rem_minmax(0,1fr)_5rem] gap-3">
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('day')">Day</FieldLabel>
            <Input :id="idFor('day')" v-model="entered.day" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" />
          </Field>
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('month')">Month</FieldLabel>
            <NativeSelect :id="idFor('month')" v-model="entered.month" class="w-full" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy">
              <NativeSelectOption value="">Choose</NativeSelectOption>
              <NativeSelectOption v-for="(month, index) in MONTHS" :key="month" :value="String(index + 1).padStart(2, '0')">{{ month }}</NativeSelectOption>
            </NativeSelect>
          </Field>
          <Field :data-invalid="Boolean(errors.birthDate)">
            <FieldLabel :for="idFor('year')">Year</FieldLabel>
            <Input :id="idFor('year')" v-model="entered.year" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" />
          </Field>
        </div>
        <FieldError v-if="errors.birthDate" :id="idFor('birth-date-error')" class="scroll-my-4">{{ errors.birthDate }}</FieldError>
        <FieldDescription :id="idFor('birth-date-reason')">We ask for this only to work out the person's age.</FieldDescription>
      </FieldSet>
      <div class="flex flex-wrap gap-2">
        <Button class="aria-disabled:opacity-50" type="submit" :aria-disabled="dimmed">{{ adding ? 'Add' : 'Save' }} {{ adult }} adult</Button>
        <Button v-if="adding" class="aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="dimmed" @click="emit('cancel')">Cancel adding second adult</Button>
        <slot />
      </div>
    </FieldGroup>
  </form>
</template>
