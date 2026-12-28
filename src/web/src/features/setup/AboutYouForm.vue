<script setup>
import { computed, nextTick, reactive, shallowRef, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { apiRequest, errorMessage } from '@/modules/auth'

const { session, setup } = defineProps({
  session: { type: Object, required: true },
  setup: { type: Object, required: true },
})
const emit = defineEmits(['saved', 'cancel', 'session-error'])

const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

// Three separate fields, because a browser's date field forgets a date that isn't real.
const [savedYear = '', savedMonth = '', savedDay = ''] = setup.birth_date?.split('-') ?? []
const entered = reactive({
  name: setup.name ?? '',
  day: savedDay.replace(/^0/, ''),
  month: savedMonth,
  year: savedYear,
})
const errors = reactive({ name: '', birthDate: '', form: '' })
const busy = shallowRef(false)
const form = useTemplateRef('form')
const firstTime = computed(() => setup.step === 'about_you')

function clearErrors() {
  Object.assign(errors, { name: '', birthDate: '', form: '' })
}

async function send(path, method, body) {
  if (busy.value) return
  busy.value = true
  try {
    emit('saved', await apiRequest(path, { method, body, csrfToken: session.csrf_token }))
  } catch (error) {
    emit('session-error', error)
    // The name is checked here first, so an answer the server refuses is the birth date.
    if (error.status === 422) errors.birthDate = errorMessage(error)
    else errors.form = errorMessage(error)
  } finally {
    busy.value = false
  }
}

async function save() {
  if (busy.value) return
  clearErrors()
  const day = entered.day.trim()
  const year = entered.year.trim()
  if (!entered.name.trim()) errors.name = 'Enter your name.'
  if (!day || !entered.month || !year) errors.birthDate = 'Enter the day, month and year.'
  if (!errors.name && !errors.birthDate) {
    await send('api/setup/about-you', 'PUT', {
      name: entered.name,
      birth_date: `${year}-${entered.month}-${day.padStart(2, '0')}`,
    })
  }
  await nextTick()
  form.value?.querySelector('[aria-invalid="true"]')?.focus()
}

async function skip() {
  clearErrors()
  await send('api/setup/about-you/skip', 'POST')
}

function cancel() {
  if (!busy.value) emit('cancel')
}
</script>

<template>
  <Card>
    <CardHeader>
      <CardTitle><h2 id="about-you-title" tabindex="-1" class="outline-none">About you</h2></CardTitle>
      <CardDescription>
        <p>Wellspent covers Alberta only for now.</p>
        <p>Everyone in your household who signs in can see and change this.</p>
      </CardDescription>
    </CardHeader>
    <CardContent>
      <Alert v-if="errors.form" variant="destructive" class="mb-5">
        <AlertDescription>{{ errors.form }}</AlertDescription>
      </Alert>
      <form ref="form" aria-labelledby="about-you-title" novalidate @submit.prevent="save">
        <FieldGroup>
          <Field :data-invalid="Boolean(errors.name)">
            <FieldLabel for="setup-name">Your name</FieldLabel>
            <Input id="setup-name" v-model="entered.name" name="name" autocomplete="name" maxlength="100" required :aria-invalid="Boolean(errors.name)" :aria-describedby="errors.name ? 'setup-name-error' : undefined" />
            <FieldError v-if="errors.name" id="setup-name-error">{{ errors.name }}</FieldError>
          </Field>
          <FieldSet>
            <FieldLegend variant="label">Birth date</FieldLegend>
            <div class="grid grid-cols-[4rem_1fr_5rem] gap-3">
              <Field>
                <FieldLabel for="setup-day">Day</FieldLabel>
                <Input id="setup-day" v-model="entered.day" name="day" inputmode="numeric" autocomplete="bday-day" maxlength="2" required :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="errors.birthDate ? 'setup-birth-date-error' : undefined" />
              </Field>
              <Field>
                <FieldLabel for="setup-month">Month</FieldLabel>
                <NativeSelect id="setup-month" v-model="entered.month" class="w-full" name="month" autocomplete="bday-month" required :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="errors.birthDate ? 'setup-birth-date-error' : undefined">
                  <NativeSelectOption value="">Choose</NativeSelectOption>
                  <NativeSelectOption v-for="(month, index) in MONTHS" :key="month" :value="String(index + 1).padStart(2, '0')">{{ month }}</NativeSelectOption>
                </NativeSelect>
              </Field>
              <Field>
                <FieldLabel for="setup-year">Year</FieldLabel>
                <Input id="setup-year" v-model="entered.year" name="year" inputmode="numeric" autocomplete="bday-year" maxlength="4" required :aria-invalid="Boolean(errors.birthDate)" :aria-describedby="errors.birthDate ? 'setup-birth-date-error' : undefined" />
              </Field>
            </div>
            <FieldError v-if="errors.birthDate" id="setup-birth-date-error">{{ errors.birthDate }}</FieldError>
          </FieldSet>
          <div class="flex flex-wrap gap-2">
            <template v-if="firstTime">
              <Button type="submit" :aria-disabled="busy">{{ busy ? 'Saving…' : 'Continue' }}</Button>
              <Button variant="ghost" type="button" :aria-disabled="busy" @click="skip">Skip for now</Button>
            </template>
            <template v-else>
              <Button type="submit" :aria-disabled="busy">{{ busy ? 'Saving…' : 'Save' }}</Button>
              <Button variant="ghost" type="button" :aria-disabled="busy" @click="cancel">Cancel</Button>
            </template>
          </div>
        </FieldGroup>
      </form>
    </CardContent>
  </Card>
</template>
