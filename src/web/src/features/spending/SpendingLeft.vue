<script setup>
import { computed } from 'vue'
import NamedText from '../household_profile/NamedText.vue'
import { describeAdult } from '../household_profile/naming.js'
import { money, monthName } from './spending.js'

const props = defineProps({ page: { type: Object, default: null } })

// Why there is no amount at all, one sentence each. The API gives roles; the names come from the pay list.
const reasons = computed(() => {
  const { page } = props
  if (!page || page.pay_error || page.left !== null) return []
  const [owner, other] = page.adults
  const profile = { name: owner?.name ?? '', second_adult: other ? { name: other.name ?? '' } : null }
  const year = page.month.slice(0, 4)
  return page.not_shown.map(({ reason, role }) => {
    if (reason === 'no_spending') return `No spending is entered for ${monthName(page.month)} yet.`
    if (reason === 'no_rules') return `${year} has no pay rules.`
    const who = describeAdult(role === 'owner' ? 'first' : 'second', profile).start
    return reason === 'not_entered'
      ? `${who}: pay isn't entered for ${year}.`
      : `${who}: pay can't be estimated because of age.`
  })
})

const result = computed(() => {
  const { page } = props
  if (!page || page.pay_error) return "Pay and spending can't be loaded."
  if (page.left === null) return reasons.value.length ? "What's left isn't shown." : "We can't work out what's left yet."
  if (page.left.over) return `You spent ${money(page.left.amount)} more than your pay before anything comes off`
  return `What's left: ${money(page.left.amount)}`
})
</script>

<template>
  <section class="flex min-w-0 flex-col gap-2" aria-labelledby="spending-left-title">
    <h3 id="spending-left-title" class="font-semibold">What's left</h3>
    <div role="status" data-left class="[overflow-wrap:anywhere] font-medium tabular-nums">
      <p>{{ result }}</p>
      <ul v-if="reasons.length" class="mt-1 flex min-w-0 list-disc flex-col gap-1 pl-5 font-normal">
        <li v-for="(reason, at) in reasons" :key="at"><NamedText :text="reason" /></li>
      </ul>
    </div>
    <p class="text-muted-foreground">Only pay from a salary counts as income for now, so what's left can be too low.</p>
    <p class="text-muted-foreground">Pay is an estimate for a full year, so what's left can be too high if other amounts come off or if a job started or ended partway through the year.</p>
  </section>
</template>
