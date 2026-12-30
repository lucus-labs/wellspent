<script setup>
import { computed, nextTick, onMounted, useTemplateRef } from 'vue'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import SpendingCategory from './SpendingCategory.vue'
import { monthName } from './spending.js'
import { useSpending } from './useSpending.js'

const props = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['session-error'])
const screen = useTemplateRef('screen')
const heading = useTemplateRef('heading')

const { page, running, loadFailed, entryFor, load, action, type, save } = useSpending({
  session: () => props.session,
  sessionEnded: () => emit('session-error', { status: 401 }),
  focusAfter,
})

const month = computed(() => (page.value ? monthName(page.value.month) : ''))

function focusAfter(category) {
  const focused = document.activeElement
  const part = screen.value.querySelector(`[id="spending-${category.id}"]`)
  return async (place) => {
    await nextTick()
    if (!screen.value || ![focused, document.body].includes(document.activeElement)) return
    const target = place === 'field-error'
      ? part?.querySelector('[aria-invalid="true"]')
      : part?.querySelector(`[data-focus="${place}"]`)
    if (target?.isConnected) target.focus()
    else (part?.querySelector('[data-focus="heading"]') ?? heading.value).focus()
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
    class="mt-8 flex min-w-0 max-w-2xl flex-col gap-5"
    aria-labelledby="spending-title"
    @keydown.enter="$event.repeat && $event.preventDefault()"
    @click.capture="ignoreSecondClick"
  >
    <header class="flex flex-col gap-2">
      <h2 id="spending-title" ref="heading" tabindex="-1" class="text-xl font-semibold outline-none">Spending</h2>
      <p v-if="month" class="font-medium">{{ month }}</p>
      <p>Everyone in your household who signs in can see and change these totals.</p>
      <p>Leave out anything already taken off your pay, savings moves and credit card payments. Take off refunds.</p>
    </header>
    <p role="status" class="text-muted-foreground" :class="{ 'sr-only': running !== 'load' }">{{ running === 'load' ? 'Loading spending…' : '' }}</p>
    <Alert v-if="loadFailed" variant="destructive">
      <AlertDescription>We couldn't load spending.</AlertDescription>
      <Button class="mt-2 justify-self-start aria-disabled:opacity-50" variant="outline" type="button" :aria-disabled="Boolean(running) || undefined" @click="tryAgain">Try again</Button>
    </Alert>
    <template v-if="page">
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
      />
    </template>
  </section>
</template>
