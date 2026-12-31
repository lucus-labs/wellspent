<script setup>
import { computed } from 'vue'
import { money } from './spending.js'

const props = defineProps({ page: { type: Object, required: true } })

// Why there is no amount yet, in plain words. Never shown together with an amount.
const reasons = computed(() => {
  const { page } = props
  const found = []
  if (!page.month_over) found.push("this month isn't over")
  if (page.adults.some((adult) => ['not_entered', 'out_of_range'].includes(adult.state))) found.push("an adult's pay is missing")
  if (page.categories.some((category) => category.total === null)) found.push('a category has nothing entered')
  return found
})

const result = computed(() => {
  const { page } = props
  if (page.pay_error) return "Pay and spending can't be loaded."
  if (page.left === null) return `We can't work out what's left yet. ${reasons.value.map((reason, at) => (at ? reason : reason[0].toUpperCase() + reason.slice(1))).join(', and ')}.`
  if (page.left.over) return `You spent ${money(page.left.amount)} more than your pay before anything comes off`
  return `What's left: ${money(page.left.amount)}`
})
</script>

<template>
  <section class="flex min-w-0 flex-col gap-2" aria-labelledby="spending-left-title">
    <h3 id="spending-left-title" class="font-semibold">What's left</h3>
    <p role="status" data-left class="[overflow-wrap:anywhere] font-medium tabular-nums">{{ result }}</p>
    <p class="text-muted-foreground">Only pay from a salary counts as income for now, so what's left can be too low.</p>
    <p class="text-muted-foreground">Pay is an estimate for a full year, so what's left can be too high if other amounts come off or if a job started or ended partway through the year.</p>
  </section>
</template>
