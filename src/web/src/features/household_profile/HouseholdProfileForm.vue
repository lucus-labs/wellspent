<script setup>
import { computed, nextTick, reactive, shallowRef, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet,
} from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { MONTHS, saveProfile, splitDate } from './profile.js'

const props = defineProps({
  profile: { type: Object, required: true },
  csrfToken: { type: String, required: true },
})
const emit = defineEmits(['save-started', 'saved', 'session-error'])

// The API sends one of these codes when it refuses a detail.
const REFUSALS = {
  birth_date_not_real: ['birthDate', 'Enter a real date. Use four digits for the year.'],
  birth_date_in_future: ['birthDate', "The birth date can't be later than today in Alberta."],
  name_too_long: ['name', 'Use 100 characters or fewer.'],
  name_not_accepted: ['name', "This name has a character Wellspent can't save. Try typing it instead of pasting it."],
}

// Filled in once. Saving never replaces what's typed here, so nothing typed is lost.
// The birth date has three fields, because a browser's date field forgets a date
// that isn't real.
const entered = reactive({ name: props.profile.name ?? '', ...splitDate(props.profile.birth_date) })
const errors = reactive({ form: '', name: '', birthDate: '' })
const saving = shallowRef(false)
const form = useTemplateRef('form')
const formAlert = useTemplateRef('formAlert')

const nameDescribedBy = computed(() => describedBy('profile-name', errors.name))
const birthDateDescribedBy = computed(() => describedBy('profile-birth-date', errors.birthDate))

function describedBy(id, error) {
  return error ? `${id}-error ${id}-reason` : `${id}-reason`
}

async function refuse(field, reason) {
  errors.form = 'Nothing was saved. Fix the detail marked below.'
  errors[field] = reason
  await nextTick()
  form.value?.querySelector('[aria-invalid="true"]')?.focus()
  // The focus brings the field on screen, but not always the reason under it.
  form.value?.querySelector('#profile-name-error, #profile-birth-date-error')?.scrollIntoView({ block: 'nearest' })
}

async function showFailure(error) {
  emit('session-error', error)
  if (error.status === 401) return
  if (error.status === 422 && Object.hasOwn(REFUSALS, error.serverMessage)) {
    await refuse(...REFUSALS[error.serverMessage])
    return
  }
  if (error.status === 403) {
    errors.form = "Your changes weren't saved. Copy anything you want to keep, refresh the page and try again."
  } else if (error.status >= 400 && error.status < 500) {
    errors.form = "Your changes weren't saved. Try again."
  } else {
    errors.form = "Something went wrong while saving, and we can't tell if your changes were saved. Try again."
  }
  // Someone who saves from the end of the form may not have the top of it on screen.
  await nextTick()
  formAlert.value?.$el.scrollIntoView({ block: 'nearest' })
}

async function save() {
  if (saving.value) return
  saving.value = true
  Object.assign(errors, { form: '', name: '', birthDate: '' })
  emit('save-started')
  const day = entered.day.trim()
  const year = entered.year.trim()
  const filledIn = [day, entered.month, year].filter(Boolean).length
  const details = {
    name: entered.name,
    birth_date: filledIn ? `${year}-${entered.month}-${day.padStart(2, '0')}` : null,
  }
  try {
    // Old messages leave the page first, so a screen reader reads out a repeated one.
    await nextTick()
    if (filledIn === 1 || filledIn === 2) {
      await refuse('birthDate', 'Enter the day, month and year, or leave all three blank.')
    } else {
      emit('saved', await saveProfile(details, props.csrfToken))
    }
  } catch (error) {
    await showFailure(error)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle><h3 id="profile-form-title">Change the profile</h3></CardTitle>
    </CardHeader>
    <CardContent>
      <Alert v-if="errors.form" ref="formAlert" variant="destructive" class="mb-5 scroll-my-4">
        <AlertDescription>{{ errors.form }}</AlertDescription>
      </Alert>
      <!-- The fields have no name attribute, so the browser can't put them in the address. -->
      <form ref="form" aria-labelledby="profile-form-title" autocomplete="off" novalidate @submit.prevent="save">
        <FieldGroup>
          <Field :data-invalid="Boolean(errors.name)">
            <FieldLabel for="profile-name">Name</FieldLabel>
            <Input id="profile-name" v-model="entered.name" autocomplete="off" :aria-invalid="Boolean(errors.name)" :aria-describedby="nameDescribedBy" />
            <FieldError v-if="errors.name" id="profile-name-error" class="scroll-my-4">{{ errors.name }}</FieldError>
            <FieldDescription id="profile-name-reason">We ask for this to show who the plan is for.</FieldDescription>
          </Field>
          <FieldSet>
            <FieldLegend variant="label">Birth date</FieldLegend>
            <div class="grid grid-cols-[4rem_minmax(0,1fr)_5rem] gap-3">
              <Field :data-invalid="Boolean(errors.birthDate)">
                <FieldLabel for="profile-day">Day</FieldLabel>
                <Input id="profile-day" v-model="entered.day" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" />
              </Field>
              <Field :data-invalid="Boolean(errors.birthDate)">
                <FieldLabel for="profile-month">Month</FieldLabel>
                <NativeSelect id="profile-month" v-model="entered.month" class="w-full" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy">
                  <NativeSelectOption value="">Choose</NativeSelectOption>
                  <NativeSelectOption v-for="(month, index) in MONTHS" :key="month" :value="String(index + 1).padStart(2, '0')">{{ month }}</NativeSelectOption>
                </NativeSelect>
              </Field>
              <Field :data-invalid="Boolean(errors.birthDate)">
                <FieldLabel for="profile-year">Year</FieldLabel>
                <Input id="profile-year" v-model="entered.year" inputmode="numeric" autocomplete="off" :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="birthDateDescribedBy" />
              </Field>
            </div>
            <FieldError v-if="errors.birthDate" id="profile-birth-date-error" class="scroll-my-4">{{ errors.birthDate }}</FieldError>
            <FieldDescription id="profile-birth-date-reason">We ask for this only to work out the person's age.</FieldDescription>
          </FieldSet>
          <Button class="self-start" type="submit">{{ saving ? 'Saving…' : 'Save' }}</Button>
        </FieldGroup>
      </form>
    </CardContent>
  </Card>
</template>
