<script setup>
import { computed, nextTick, onMounted, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Field, FieldLabel } from '@/components/ui/field'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import SpendingPay from './SpendingPay.vue'
import SpendingLeft from './SpendingLeft.vue'
import SpendingCategory from './SpendingCategory.vue'
import { monthFor, monthName, monthsIn, yearsUpTo } from './spending.js'
import { useSpending } from './useSpending.js'

const props = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['session-error'])
const screen = useTemplateRef('screen')
const heading = useTemplateRef('heading')

const { page, running, loadFailed, monthError, newest, typing, entryFor, load, choose, action, type, save, remove } = useSpending({
  session: () => props.session,
  sessionEnded: () => emit('session-error', { status: 401 }),
  focusAfter,
})

const month = computed(() => (page.value ? monthName(page.value.month) : ''))
const shownYear = computed(() => (page.value ? Number(page.value.month.slice(0, 4)) : 0))
const shownNumber = computed(() => (page.value ? page.value.month.slice(5) : ''))
const years = computed(() => (newest.value ? yearsUpTo(newest.value) : []))
const months = computed(() => (newest.value ? monthsIn(shownYear.value, newest.value) : []))
const formOpen = computed(() => typing())

// The choices keep focus: they stay in place, and only their values change. A change that
// can't go ahead puts the old value back.
async function chooseMonth(event) {
  const picker = event.target.closest('[data-month-picker]')
  const year = Number(picker.querySelector('[data-part="year"]').value)
  const number = picker.querySelector('[data-part="month"]').value
  const shown = await choose(monthFor(year, number, newest.value))
  if (!shown && page.value) {
    picker.querySelector('[data-part="year"]').value = String(shownYear.value)
    picker.querySelector('[data-part="month"]').value = shownNumber.value
  }
}

function focusAfter(category) {
  const focused = document.activeElement
  const part = screen.value.querySelector(`[id="spending-${category.id}"]`)
  return async (place) => {
    await nextTick()
    if (!screen.value || ![focused, document.body].includes(document.activeElement)) return
    const target = place === 'field-error'
      ? part?.querySelector('[aria-invalid="true"]')
      : part?.querySelector(`[data-focus="${place}"]`)
    if (target?.isConnected) {
      target.focus()
      if (place === 'field-error') {
        target.closest('[data-slot="field"]')?.querySelector('[data-slot="field-error"]')?.scrollIntoView({ block: 'nearest' })
      }
    } else (part?.querySelector('[data-focus="heading"]') ?? heading.value).focus()
  }
}

function tryAgain() {
  if (running.value) return
  heading.value.focus()
  load()
}

function ignoreSecondClick(event) {
  if (event.detail < 2 || !event.target.closest('button')) return
  event.preventDefault()
  event.stopPropagation()
}

onMounted(load)
</script>

<template>
  <section
    ref="screen"
    class="flex min-w-0 flex-col gap-5"
    aria-labelledby="spending-title"
    @keydown.enter="$event.repeat && $event.preventDefault()"
    @click.capture="ignoreSecondClick"
  >
    <header class="flex min-w-0 flex-col gap-4">
      <div>
        <h2 id="spending-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Spending entries</h2>
        <p v-if="month" class="mt-2 font-medium">{{ month }}</p>
        <p class="mt-2 text-sm text-muted-foreground">Everyone in your household who signs in can see and change these totals.</p>
      </div>
      <details class="w-full border border-border bg-muted/40 px-4 py-3">
        <summary class="cursor-pointer font-medium">What to include</summary>
        <p class="mt-3 max-w-prose text-sm text-muted-foreground">Leave out anything already taken off your pay, savings moves and credit card payments. Take off refunds.</p>
      </details>
    </header>
    <div v-if="page && newest" data-month-picker class="flex min-w-0 flex-wrap gap-4">
      <Field class="w-fit">
        <FieldLabel for="spending-year">Year</FieldLabel>
        <NativeSelect id="spending-year" data-part="year" :model-value="String(shownYear)" :disabled="formOpen" :aria-disabled="Boolean(running) || undefined" :aria-describedby="formOpen ? 'spending-month-note' : undefined" @change="chooseMonth">
          <NativeSelectOption v-for="offered in years" :key="offered" :value="String(offered)">{{ offered }}</NativeSelectOption>
        </NativeSelect>
      </Field>
      <Field class="w-fit">
        <FieldLabel for="spending-month">Month</FieldLabel>
        <NativeSelect id="spending-month" data-part="month" :model-value="shownNumber" :disabled="formOpen" :aria-disabled="Boolean(running) || undefined" :aria-describedby="formOpen ? 'spending-month-note' : undefined" @change="chooseMonth">
          <NativeSelectOption v-for="offered in months" :key="offered.number" :value="offered.number">{{ offered.name }}</NativeSelectOption>
        </NativeSelect>
      </Field>
    </div>
    <p v-if="formOpen" id="spending-month-note" class="text-muted-foreground">Save or cancel what you're typing to change the month.</p>
    <Alert v-if="monthError" role="alert" variant="destructive">
      <AlertDescription>{{ monthError }}</AlertDescription>
    </Alert>
    <p role="status" class="text-muted-foreground" :class="{ 'sr-only': running !== 'load' }">{{ running === 'load' ? 'Loading spending…' : '' }}</p>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>We couldn't load spending.</AlertDescription>
      <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="Boolean(running) || undefined" @click="tryAgain">Try again</Button>
    </Alert>
    <SpendingLeft v-if="loadFailed && !page" :page="null" />
    <template v-if="page">
      <aside class="min-w-0 border border-border bg-card p-5" aria-label="Spending result for the selected month">
        <SpendingLeft :page="page" />
      </aside>
      <div class="grid min-w-0 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_294px]">
        <div class="grid min-w-0 gap-4 md:grid-cols-2">
          <SpendingCategory
            v-for="category in page.categories"
            :key="category.id"
            :category="category"
            :month-name="month"
            :entry="entryFor(category.id)"
            :running="Boolean(running)"
            @action="action(category, $event)"
            @type="type(category, $event)"
            @save="save(category)"
            @remove="remove(category)"
          />
        </div>
        <aside class="min-w-0 border border-border bg-card p-5" aria-label="Pay context for the selected month">
          <SpendingPay :page="page" :month-name="month" />
        </aside>
      </div>
    </template>
  </section>
</template>
