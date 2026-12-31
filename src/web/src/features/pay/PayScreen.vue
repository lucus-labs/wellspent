<script setup>
import { nextTick, onMounted, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Field, FieldLabel } from '@/components/ui/field'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import NamedText from '../household_profile/NamedText.vue'
import AdultPay from './AdultPay.vue'
import { adultKey } from './pay.js'
import { usePay } from './usePay.js'

const props = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['session-error'])
const screen = useTemplateRef('screen')
const heading = useTemplateRef('heading')
const message = useTemplateRef('message')

const { page, year, years, running, loadFailed, notice, status, adults, load, action, change } = usePay({
  session: () => props.session,
  sessionEnded: () => emit('session-error', { status: 401 }),
  focusAfter,
})

function focusAfter(adult) {
  const focused = document.activeElement
  const part = screen.value.querySelector(`#pay-${adult.role}`)
  const mayFocus = part?.contains(focused) || focused?.contains(part)

  return async (place) => {
    await nextTick()
    if (!screen.value || ![focused, document.body].includes(document.activeElement)) return
    if (!mayFocus) {
      if (screen.value.contains(focused) || focused?.isConnected) return
      heading.value.focus()
      return
    }
    if (place === 'notice') {
      message.value?.$el.focus()
      return
    }
    const target = place === 'field-error'
      ? part?.querySelector('[aria-invalid="true"]')
      : part?.querySelector(`[data-focus="${place}"]`)
    const fallback = part?.querySelector('[data-focus="heading"]')
    if (target?.isConnected) target.focus()
    else (fallback?.isConnected ? fallback : heading.value).focus()
  }
}

function chooseYear(event) {
  if (running.value) {
    event.target.value = String(year.value)
    return
  }
  load(Number(event.target.value))
}

function tryAgain() {
  if (running.value) return
  const nextPlace = screen.value.querySelector('#pay-year') ?? heading.value
  nextPlace.focus()
  load()
}

function ignoreSecondClick(event) {
  if (event.detail < 2 || !event.target.closest('button')) return
  event.preventDefault()
  event.stopPropagation()
}

onMounted(() => load())
</script>

<template>
  <section
    ref="screen"
    class="flex min-w-0 flex-col gap-5"
    aria-labelledby="pay-title"
    @keydown.enter="$event.repeat && $event.preventDefault()"
    @click.capture="ignoreSecondClick"
  >
    <header class="flex min-w-0 flex-col gap-4">
      <div class="flex min-w-0 flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div class="min-w-0">
          <h2 id="pay-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Pay entries</h2>
          <p class="mt-2 text-sm text-muted-foreground">Anyone in your household who signs in can see and change the last saved pay. The last save or delete wins and can replace an earlier change without notice.</p>
        </div>
        <Field v-if="years.length" class="w-full sm:w-40">
          <FieldLabel for="pay-year">Year</FieldLabel>
          <NativeSelect id="pay-year" :model-value="String(year)" :aria-disabled="Boolean(running) || undefined" @change="chooseYear">
            <NativeSelectOption v-for="offered in years" :key="offered" :value="String(offered)">{{ offered }}</NativeSelectOption>
          </NativeSelect>
        </Field>
      </div>
      <details class="w-full border border-border bg-muted/40 px-4 py-3">
        <summary class="cursor-pointer font-medium">How pay entries are treated</summary>
        <div class="mt-3 flex max-w-prose flex-col gap-2 text-sm text-muted-foreground">
          <p>Paydays on weekends and holidays aren’t moved, so the money may arrive on another day, even in another month.</p>
          <p>If a job starts or ends partway through the year, this still shows a full year of pays, including some that never arrive.</p>
        </div>
      </details>
    </header>
    <p role="status" class="text-muted-foreground" :class="{ 'sr-only': running !== 'load' }">{{ running === 'load' ? 'Loading pay…' : '' }}</p>
    <p role="status" class="[overflow-wrap:anywhere]" :class="{ 'sr-only': !status }"><NamedText :text="status" /></p>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>{{ year ? `We couldn't load pay for ${year}.` : "We couldn't load pay." }}</AlertDescription>
      <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="Boolean(running) || undefined" @click="tryAgain">Try again</Button>
    </Alert>
    <Alert v-if="notice" ref="message" tabindex="-1" variant="destructive">
      <AlertDescription>{{ notice }}</AlertDescription>
    </Alert>
    <p v-if="page && !page.has_rules">Wellspent can't work out pay for {{ year }} yet.</p>
    <div class="grid min-w-0 gap-4 xl:grid-cols-2">
      <AdultPay
        v-for="{ adult, who, entry } in adults"
        :key="`${year}:${adultKey(adult)}`"
        :adult="adult"
        :who="who"
        :year="year"
        :entry="entry"
        :available="Boolean(page)"
        :running="Boolean(running)"
        @action="action(adult, $event)"
        @change="change(adult, who, $event)"
        @type="entry.draft = $event"
      />
    </div>
  </section>
</template>
